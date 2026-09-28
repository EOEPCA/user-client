"""Workspace-API facade: S3 credentials for the user's own bucket."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from eoepca_client.config import PlatformConfig
from eoepca_client.models import S3Credentials
from eoepca_client.stac_tx import AuthError, EoepcaError, get_json


class Workspace:
    """S3 credentials for the caller's own workspace bucket.

    The bearer is snapshotted at construction, unlike `EoApi` (which
    re-resolves it per call) — get a fresh instance via `Client.workspace`
    after a `Client.login()` rather than reusing one across a login boundary.
    """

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
            from botocore.client import Config
        except ImportError as exc:
            raise EoepcaError(
                "S3 support requires: pip install eoepca-client[s3]"
            ) from exc
        creds = self.credentials()
        virtual_hosting = self._profile.s3_virtual_hosting
        addressing_style = (
            "path"
            if virtual_hosting is False
            else "virtual"
            if virtual_hosting is True
            else "auto"
        )
        return boto3.client(
            "s3",
            endpoint_url=creds.endpoint,
            aws_access_key_id=creds.access,
            aws_secret_access_key=creds.secret,
            region_name=creds.region,
            config=Config(s3={"addressing_style": addressing_style}),
        )

    def upload_file(self, path: Path, key: str | None = None) -> str:
        key = key or path.name
        self.s3_client().upload_file(str(path), self.bucket_name, key)
        return f"s3://{self.bucket_name}/{key}"

    def list_objects(self, prefix: str = "") -> list[str]:
        response = self.s3_client().list_objects_v2(
            Bucket=self.bucket_name, Prefix=prefix
        )
        return [obj["Key"] for obj in response.get("Contents", [])]

    def download_file(self, key: str, dest: Path) -> Path:
        dest.parent.mkdir(parents=True, exist_ok=True)
        self.s3_client().download_file(self.bucket_name, key, str(dest))
        return dest

    def _discover_workspace_name(self, base: str, headers: dict[str, str]) -> str:
        names = [
            item["name"] for item in get_json(f"{base}/workspaces", headers=headers)
        ]
        if not names:
            raise EoepcaError("No workspace visible to this user")
        return str(names[0])

    def _fetch(self) -> S3Credentials:
        if not self._profile.workspace_url:
            raise EoepcaError(
                f"Platform {self._profile.name!r} has no workspace-api configured"
            )
        if not self._bearer:
            raise AuthError("Not logged in. Run: eoepca login")
        base = self._profile.workspace_url.rstrip("/")
        headers = {"Authorization": f"Bearer {self._bearer}"}
        workspace_name = self._discover_workspace_name(base, headers)
        raw = (
            get_json(f"{base}/workspaces/{workspace_name}", headers=headers).get(
                "storage"
            )
            or {}
        ).get("credentials")
        if not raw:
            raise EoepcaError(
                f"No S3 credentials available for workspace {workspace_name!r}"
            )
        return S3Credentials.model_validate(raw)
