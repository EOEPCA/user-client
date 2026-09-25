"""openEO (titiler-openeo) facade: run processes, download results."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from eoepca_client.config import PlatformConfig
from eoepca_client.stac_tx import AuthError, EoepcaError, http_error


class Processing:
    """openEO (titiler-openeo) facade for listing/running processes.

    Authentication happens once at construction (the underlying
    `openeo.Connection` bakes the bearer into itself; there's no refresh
    primitive) — get a fresh instance via `Client.processing` after a
    `Client.login()` rather than reusing one across a login boundary.
    """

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
        self._authenticated = bool(bearer)
        if bearer:
            self._connection.authenticate_oidc_access_token(bearer)

    def list_processes(self) -> list[dict[str, Any]]:
        return list(self._connection.list_processes())

    def download(self, graph: str | dict[str, Any], dest: Path) -> Path:
        from openeo.rest import OpenEoApiError

        if not self._authenticated:
            raise AuthError("Not logged in. Run: eoepca login")
        dest.parent.mkdir(parents=True, exist_ok=True)
        try:
            self._connection.download(graph, outputfile=dest, validate=False)
        except OpenEoApiError as exc:
            raise http_error(exc.http_status_code or 500, exc.message) from exc
        return dest
