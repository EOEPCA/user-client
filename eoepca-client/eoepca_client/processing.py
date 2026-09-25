"""openEO (titiler-openeo) facade: run processes, download results."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from eoepca_client.config import PlatformConfig
from eoepca_client.stac_tx import EoepcaError, http_error


class Processing:
    def __init__(self, profile: PlatformConfig, *, bearer: str | None) -> None:
        if not profile.openeo_url:
            raise EoepcaError(
                f"Platform {profile.name!r} has no openeo backend configured"
            )
        try:
            import openeo
        except ImportError as exc:
            raise EoepcaError(
                "openEO support requires: pip install eoepca-client[processing]"
            ) from exc
        self._connection = openeo.connect(profile.openeo_url)  # type: ignore[attr-defined]
        if bearer:
            self._connection.authenticate_oidc_access_token(bearer)

    def list_processes(self) -> list[dict[str, Any]]:
        return list(self._connection.list_processes())

    def download(self, graph: str | dict[str, Any], dest: Path) -> Path:
        from openeo.rest import OpenEoApiError

        dest.parent.mkdir(parents=True, exist_ok=True)
        try:
            self._connection.download(graph, outputfile=dest)
        except OpenEoApiError as exc:
            raise http_error(exc.http_status_code or 500, exc.message) from exc
        return dest
