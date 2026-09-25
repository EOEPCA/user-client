"""EOEPCA client and eoapi facade."""

from __future__ import annotations

from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import httpx
import pystac_client

from eoepca_client import auth
from eoepca_client.config import PlatformConfig, resolve_platform
from eoepca_client.processing import Processing
from eoepca_client.stac_tx import NotFoundError, StacTx, http_error
from eoepca_client.workspace import Workspace


class EoApi:
    def __init__(self, client: Client) -> None:
        self._client = client

    def _headers(self) -> dict[str, str]:
        bearer = auth.get_bearer(self._client.profile)
        return {"Authorization": f"Bearer {bearer}"} if bearer else {}

    def stac(self) -> pystac_client.Client:
        profile = self._client.profile
        headers = self._headers() or None
        return pystac_client.Client.open(profile.stac_url, headers=headers)

    def list_collections(self) -> list[dict[str, Any]]:
        """List collections via HTTP (avoids pystac strict typing on /collections)."""
        url = f"{self._client.profile.stac_url.rstrip('/')}/collections"
        with httpx.Client(
            headers=self._headers(), timeout=60.0, follow_redirects=True
        ) as client:
            response = client.get(url)
        if not response.is_success:
            raise http_error(response.status_code, response.text or f"GET {url} failed")
        return list(response.json().get("collections") or [])

    @property
    def stac_transactions(self) -> StacTx:
        return StacTx(
            self._client.profile, bearer=auth.get_bearer(self._client.profile)
        )

    def download_asset(
        self, collection: str, item_id: str, asset_key: str, dest: Path
    ) -> Path:
        url = (
            f"{self._client.profile.stac_url.rstrip('/')}"
            f"/collections/{collection}/items/{item_id}"
        )
        with httpx.Client(timeout=60.0, follow_redirects=True) as client:
            response = client.get(url, headers=self._headers())
            if not response.is_success:
                raise http_error(
                    response.status_code, response.text or f"GET {url} failed"
                )
            asset = (response.json().get("assets") or {}).get(asset_key)
            if asset is None:
                raise NotFoundError(
                    f"Asset {asset_key!r} not found on item {item_id!r}"
                )
            href = str(asset["href"])
            headers = (
                self._headers() if urlparse(href).netloc == urlparse(url).netloc else {}
            )
            dest.parent.mkdir(parents=True, exist_ok=True)
            with client.stream("GET", href, headers=headers) as asset_response:
                if not asset_response.is_success:
                    raise http_error(asset_response.status_code, f"GET {href} failed")
                with dest.open("wb") as f:
                    for chunk in asset_response.iter_bytes():
                        f.write(chunk)
        return dest


class Client:
    def __init__(self, platform: str = "develop") -> None:
        self._profile = resolve_platform(platform)
        self._eoapi = EoApi(self)

    @property
    def platform(self) -> str:
        return self._profile.name

    @property
    def profile(self) -> PlatformConfig:
        return self._profile

    @property
    def eoapi(self) -> EoApi:
        return self._eoapi

    @property
    def workspace(self) -> Workspace:
        return Workspace(self._profile, bearer=auth.get_bearer(self._profile))

    @property
    def processing(self) -> Processing:
        return Processing(self._profile, bearer=auth.get_bearer(self._profile))

    def login(
        self, *, username: str | None = None, password: str | None = None
    ) -> None:
        auth.login(self._profile, username=username, password=password)

    def logout(self) -> None:
        auth.logout(self._profile.name)
