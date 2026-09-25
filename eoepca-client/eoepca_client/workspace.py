"""Workspace-API facade: S3 credentials for the user's own bucket."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import httpx

from eoepca_client import auth
from eoepca_client.config import PlatformConfig
from eoepca_client.models import S3Credentials
from eoepca_client.stac_tx import AuthError, EoepcaError, http_error


class Workspace:
    def __init__(self, profile: PlatformConfig, *, bearer: str | None) -> None:
        self._profile = profile
        self._bearer = bearer
        self._credentials: S3Credentials | None = None

    def credentials(self) -> S3Credentials:
        if self._credentials is None:
            self._credentials = self._fetch()
        return self._credentials

    @property
    def bucket_name(self) -> str:
        return self.credentials().bucketname

    def s3_client(self) -> Any:
        try:
            import boto3
        except ImportError as exc:
            raise EoepcaError(
                "S3 support requires: pip install eoepca-client[s3]"
            ) from exc
        creds = self.credentials()
        return boto3.client(
            "s3",
            endpoint_url=creds.endpoint,
            aws_access_key_id=creds.access,
            aws_secret_access_key=creds.secret,
            region_name=creds.region,
        )

    def upload_file(self, path: Path, key: str | None = None) -> str:
        key = key or path.name
        self.s3_client().upload_file(str(path), self.bucket_name, key)
        return f"s3://{self.bucket_name}/{key}"

    def _fetch(self) -> S3Credentials:
        if not self._profile.workspace_url:
            raise EoepcaError(
                f"Platform {self._profile.name!r} has no workspace-api configured"
            )
        if not self._bearer:
            raise AuthError("Not logged in. Run: eoepca login")
        username = auth.decode_whoami(self._bearer)["preferred_username"]
        pattern = self._profile.workspace_bucket_pattern or "{username}"
        workspace_name = pattern.format(username=username)
        url = f"{self._profile.workspace_url.rstrip('/')}/workspaces/{workspace_name}"
        response = httpx.get(
            url, headers={"Authorization": f"Bearer {self._bearer}"}, timeout=30.0
        )
        if not response.is_success:
            raise http_error(response.status_code, response.text or f"GET {url} failed")
        raw = (response.json().get("storage") or {}).get("credentials")
        if not raw:
            raise EoepcaError(
                f"No S3 credentials available for workspace {workspace_name!r}"
            )
        return S3Credentials.model_validate(raw)
