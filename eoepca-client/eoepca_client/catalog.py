"""Load PlatformConfig from an RFC 9727 API catalog (linkset JSON)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, cast
from urllib.parse import urlparse

import httpx

from eoepca_client.config import PlatformConfig
from eoepca_client.stac_tx import EoepcaError, http_error

ISSUER_REL = "http://openid.net/specs/connect/1.0/issuer"
DATA_REL = "data"
WORKSPACE_REL = "https://eoepca.org/rel/workspace-api"
S3_REL = "https://eoepca.org/rel/s3"
OPENEO_REL = "https://eoepca.org/rel/openeo"
CATALOG_SUFFIX = "/.well-known/api-catalog"
RDC_REL = "http://www.opengis.net/spec/ogcapi-records-1/1.0/conf/core"


def _load_json(source: str) -> dict[str, Any]:
    path = Path(source)
    if path.is_file():
        return cast(dict[str, Any], json.loads(path.read_text(encoding="utf-8")))

    url = source
    if not url.startswith(("http://", "https://")):
        url = f"https://{source.rstrip('/')}{CATALOG_SUFFIX}"
    elif not urlparse(url).path.rstrip("/").endswith("api-catalog"):
        url = f"{url.rstrip('/')}{CATALOG_SUFFIX}"

    response = httpx.get(url, timeout=30.0, follow_redirects=True)
    if not response.is_success:
        raise http_error(response.status_code, response.text or f"GET {url} failed")
    return cast(dict[str, Any], response.json())


def _link_context(data: dict[str, Any]) -> dict[str, Any]:
    for ctx in data.get("linkset") or []:
        if str(ctx.get("anchor", "")).rstrip("/").endswith(CATALOG_SUFFIX.rstrip("/")):
            return cast(dict[str, Any], ctx)
    raise EoepcaError("API catalog has no linkset with an api-catalog anchor")


def _issuer_fields(ctx: dict[str, Any]) -> tuple[str, str, str]:
    targets = ctx.get(ISSUER_REL) or []
    if not targets:
        raise EoepcaError(f"API catalog missing OIDC issuer ({ISSUER_REL})")
    target = targets[0]
    href = str(target["href"]).rstrip("/")
    marker = "/realms/"
    if marker not in href:
        raise EoepcaError(f"OIDC issuer href is not a Keycloak realm URL: {href}")
    keycloak_url, realm_from_path = href.split(marker, 1)
    realm = str(target.get("eoepca:realm") or realm_from_path.split("/")[0])
    client_id = str(target.get("eoepca:default_client_id") or "eoapi")
    return keycloak_url, realm, client_id


def _is_stac_core(target: dict[str, Any]) -> bool:
    for uri in target.get("conformsTo") or []:
        text = str(uri)
        if "api.stacspec.org" in text and text.rstrip("/").endswith("core"):
            return True
    return False


def _stac_url(ctx: dict[str, Any]) -> str:
    candidates = [t for t in (ctx.get(DATA_REL) or []) if _is_stac_core(t)]
    if not candidates:
        raise EoepcaError("API catalog has no STAC service under the data relation")
    for target in candidates:
        if target.get("eoepca:auth") == "oidc-write":
            return str(target["href"])
    return str(candidates[0]["href"])


def _first_target(ctx: dict[str, Any], rel: str) -> dict[str, Any] | None:
    targets = ctx.get(rel) or []
    return cast(dict[str, Any], targets[0]) if targets else None


def _workspace_fields(ctx: dict[str, Any]) -> tuple[str | None, str | None]:
    """Optional: (workspace-api href, raw eoepca:naming.pattern)."""
    target = _first_target(ctx, WORKSPACE_REL)
    if target is None:
        return None, None
    naming = target.get("eoepca:naming") or {}
    return str(target["href"]), naming.get("pattern")


def _s3_fields(ctx: dict[str, Any]) -> tuple[str | None, bool | None]:
    """Optional: (S3 endpoint href, eoepca:virtual_hosting)."""
    target = _first_target(ctx, S3_REL)
    if target is None:
        return None, None
    return str(target["href"]), target.get("eoepca:virtual_hosting")


def _openeo_url(ctx: dict[str, Any]) -> str | None:
    """Optional: the titiler-openeo backend href among openeo rel targets."""
    for target in ctx.get(OPENEO_REL) or []:
        if target.get("eoepca:backend_id") == "titiler-openeo":
            return str(target["href"])
    return None


def _rdc_url(ctx: dict[str, Any]) -> str:
    candidates = [t for t in ctx.get(DATA_REL)]
    for target in candidates:
        if RDC_REL in target.get("conformsTo"):
            return str(target["href"])
    return None


def platform_from_catalog(source: str) -> PlatformConfig:
    """Build a PlatformConfig from a local catalog file, URL, or domain."""
    data = _load_json(source)
    ctx = _link_context(data)
    keycloak_url, realm, client_id = _issuer_fields(ctx)
    stac_url = _stac_url(ctx)
    workspace_url, workspace_bucket_pattern = _workspace_fields(ctx)
    s3_url, s3_virtual_hosting = _s3_fields(ctx)
    anchor = str(ctx["anchor"])
    name = urlparse(anchor).hostname or anchor
    return PlatformConfig(
        name=name,
        keycloak_url=keycloak_url,
        realm=realm,
        client_id=client_id,
        stac_url=stac_url,
        workspace_url=workspace_url,
        workspace_bucket_pattern=workspace_bucket_pattern,
        s3_url=s3_url,
        s3_virtual_hosting=s3_virtual_hosting,
        openeo_url=_openeo_url(ctx),
        rdc_url=_rdc_url(ctx)
    )
