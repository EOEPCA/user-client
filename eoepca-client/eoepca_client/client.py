"""EOEPCA client and eoapi facade."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from owslib.ogcapi.records import Records

import pystac_client
from eoapi_client import (
    AssetNotFoundError,
    EoApiError,
    Stac,
    UnsupportedAssetSchemeError,
)

from eoepca_client import auth
from eoepca_client.config import PlatformConfig, resolve_platform
from eoepca_client.processing import Processing
from eoepca_client.stac_tx import EoepcaError, NotFoundError, StacTx, http_error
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
        try:
            with Stac(self._client.profile.stac_url, headers=self._headers()) as stac:
                return stac.collections()
        except EoApiError as exc:
            raise http_error(exc.status_code or 500, str(exc)) from exc

    @property
    def stac_transactions(self) -> StacTx:
        return StacTx(
            self._client.profile, bearer=auth.get_bearer(self._client.profile)
        )

    def download_asset(
        self, collection: str, item_id: str, asset_key: str, dest: Path
    ) -> Path:
        try:
            with Stac(self._client.profile.stac_url, headers=self._headers()) as stac:
                return stac.download_asset(collection, item_id, asset_key, dest)
        except AssetNotFoundError as exc:
            raise NotFoundError(str(exc)) from exc
        except UnsupportedAssetSchemeError as exc:
            raise EoepcaError(str(exc)) from exc
        except EoApiError as exc:
            raise http_error(exc.status_code or 500, str(exc)) from exc


class ResourceAndDataCatalogue:
    def __init__(self, client: Client) -> None:
        self._client = client

    def _headers(self) -> dict[str, str]:
        bearer = auth.get_bearer(self._client.profile)
        return {"Authorization": f"Bearer {bearer}"} if bearer else {}

    def list_collections(self) -> list[dict[str, Any]]:
        r = Records(self._client.profile.rdc_url, headers=self._headers())
        return r.collections()['collections']

    def list_items(self, collection: str, datetime: str | None = None,
                   query: str | None = None, bbox: list[float] | None = None,
                   limit: int = 10) -> dict[str, Any]:
        kwargs = {}
        if query is not None:
            kwargs['q'] = query
        if datetime is not None:
            kwargs['datetime_'] = datetime
        if bbox:
            kwargs['bbox'] = bbox
        if limit:
            kwargs['limit'] = limit

        r = Records(self._client.profile.rdc_url, headers=self._headers())
        return r.collection_items(collection, **kwargs)


class Client:
    def __init__(self, platform: str = "develop") -> None:
        self._profile = resolve_platform(platform)
        self._eoapi = EoApi(self)
        self._rdc = ResourceAndDataCatalogue(self)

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

    @property
    def rdc(self) -> ResourceAndDataCatalogue:
        return self._rdc

    def login(
        self, *, username: str | None = None, password: str | None = None
    ) -> None:
        auth.login(self._profile, username=username, password=password)

    def logout(self) -> None:
        auth.logout(self._profile.name)
