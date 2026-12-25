"""Tests for client and eoapi."""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import MagicMock, patch

import httpx
import pytest
import respx

from eoepca_client.client import Client
from eoepca_client.config import resolve_platform
from eoepca_client.models import TokenSet
from eoepca_client.stac_tx import EoepcaError, NotFoundError

STAC_URL = "https://eoapi.develop.eoepca.org/stac"
ITEM_WITH_ASSET = {
    "id": "item-1",
    "collection": "coll-1",
    "assets": {"data": {"href": f"{STAC_URL}/collections/coll-1/items/item-1/data"}},
}


def test_client_platform() -> None:
    client = Client("develop")
    assert client.platform == "develop"


def test_resolve_alias() -> None:
    assert Client("develop.eoepca.org").platform == "develop"


def test_unknown_platform() -> None:
    with pytest.raises(ValueError, match="Unknown platform"):
        Client("unknown")


@patch("eoepca_client.auth.login")
def test_client_login_delegates(mock_login: MagicMock) -> None:
    Client("develop").login(username="u", password="p")
    mock_login.assert_called_once_with(
        resolve_platform("develop"), username="u", password="p"
    )


@patch("eoepca_client.client.pystac_client.Client.open")
def test_stac_client_sends_bearer(mock_open: MagicMock, tmp_path: Path) -> None:
    token_path = tmp_path / "tokens.json"
    tokens = TokenSet(
        access_token="test-bearer",
        expires_at=9999999999,
        platform="develop",
    )
    token_path.write_text(
        json.dumps({"develop": tokens.model_dump()}), encoding="utf-8"
    )
    mock_open.return_value = MagicMock()
    with patch("eoepca_client.auth.token_path", return_value=token_path):
        Client("develop").eoapi.stac()
    assert (
        mock_open.call_args.kwargs["headers"]["Authorization"] == "Bearer test-bearer"
    )


@patch("eoepca_client.client.pystac_client.Client.open")
def test_stac_client_no_bearer(mock_open: MagicMock, tmp_path: Path) -> None:
    mock_open.return_value = MagicMock()
    missing = tmp_path / "missing.json"
    with patch("eoepca_client.auth.token_path", return_value=missing):
        Client("develop").eoapi.stac()
    assert mock_open.call_args.kwargs["headers"] is None


def test_workspace_sends_bearer(tmp_path: Path) -> None:
    token_path = tmp_path / "tokens.json"
    tokens = TokenSet(
        access_token="test-bearer",
        expires_at=9999999999,
        platform="develop",
    )
    token_path.write_text(
        json.dumps({"develop": tokens.model_dump()}), encoding="utf-8"
    )
    with patch("eoepca_client.auth.token_path", return_value=token_path):
        ws = Client("develop").workspace
    assert ws._bearer == "test-bearer"


def test_workspace_no_bearer(tmp_path: Path) -> None:
    missing = tmp_path / "missing.json"
    with patch("eoepca_client.auth.token_path", return_value=missing):
        ws = Client("develop").workspace
    assert ws._bearer is None


@patch("openeo.connect")
def test_processing_sends_bearer(mock_connect: MagicMock, tmp_path: Path) -> None:
    token_path = tmp_path / "tokens.json"
    tokens = TokenSet(
        access_token="test-bearer",
        expires_at=9999999999,
        platform="develop",
    )
    token_path.write_text(
        json.dumps({"develop": tokens.model_dump()}), encoding="utf-8"
    )
    with patch("eoepca_client.auth.token_path", return_value=token_path):
        _ = Client("develop").processing
    mock_connect.return_value.authenticate_oidc_access_token.assert_called_once_with(
        "test-bearer"
    )


@respx.mock
def test_download_asset(tmp_path: Path) -> None:
    respx.get(f"{STAC_URL}/collections/coll-1/items/item-1").mock(
        return_value=httpx.Response(200, json=ITEM_WITH_ASSET)
    )
    respx.get(f"{STAC_URL}/collections/coll-1/items/item-1/data").mock(
        return_value=httpx.Response(200, content=b"asset-bytes")
    )
    dest = tmp_path / "out" / "asset.bin"
    path = Client("develop").eoapi.download_asset("coll-1", "item-1", "data", dest)
    assert path == dest
    assert dest.read_bytes() == b"asset-bytes"


@respx.mock
def test_download_asset_unknown_key() -> None:
    respx.get(f"{STAC_URL}/collections/coll-1/items/item-1").mock(
        return_value=httpx.Response(200, json=ITEM_WITH_ASSET)
    )
    with pytest.raises(NotFoundError, match="missing"):
        Client("develop").eoapi.download_asset(
            "coll-1", "item-1", "missing", Path("out.bin")
        )


@respx.mock
def test_download_asset_item_not_found() -> None:
    respx.get(f"{STAC_URL}/collections/coll-1/items/item-1").mock(
        return_value=httpx.Response(404, text="not found")
    )
    with pytest.raises(NotFoundError):
        Client("develop").eoapi.download_asset(
            "coll-1", "item-1", "data", Path("out.bin")
        )


@respx.mock
def test_download_asset_strips_bearer_cross_host(tmp_path: Path) -> None:
    token_path = tmp_path / "tokens.json"
    tokens = TokenSet(
        access_token="test-bearer", expires_at=9999999999, platform="develop"
    )
    token_path.write_text(
        json.dumps({"develop": tokens.model_dump()}), encoding="utf-8"
    )
    item = {
        "id": "item-1",
        "collection": "coll-1",
        "assets": {"data": {"href": "https://other-host.example.com/data.bin"}},
    }
    respx.get(f"{STAC_URL}/collections/coll-1/items/item-1").mock(
        return_value=httpx.Response(200, json=item)
    )
    asset_route = respx.get("https://other-host.example.com/data.bin").mock(
        return_value=httpx.Response(200, content=b"asset-bytes")
    )
    with patch("eoepca_client.auth.token_path", return_value=token_path):
        Client("develop").eoapi.download_asset(
            "coll-1", "item-1", "data", tmp_path / "out.bin"
        )
    assert "Authorization" not in asset_route.calls.last.request.headers


@respx.mock
def test_download_asset_unsupported_scheme() -> None:
    item = {
        "id": "item-1",
        "collection": "coll-1",
        "assets": {
            "data": {"href": "file:///eodata/sentinel/example.jp2"},
        },
    }
    route = respx.get(f"{STAC_URL}/collections/coll-1/items/item-1").mock(
        return_value=httpx.Response(200, json=item)
    )
    with pytest.raises(EoepcaError, match="unsupported scheme"):
        Client("develop").eoapi.download_asset(
            "coll-1", "item-1", "data", Path("out.bin")
        )
    assert route.call_count == 1


@respx.mock
def test_download_asset_forwards_bearer_same_host(tmp_path: Path) -> None:
    token_path = tmp_path / "tokens.json"
    tokens = TokenSet(
        access_token="test-bearer", expires_at=9999999999, platform="develop"
    )
    token_path.write_text(
        json.dumps({"develop": tokens.model_dump()}), encoding="utf-8"
    )
    respx.get(f"{STAC_URL}/collections/coll-1/items/item-1").mock(
        return_value=httpx.Response(200, json=ITEM_WITH_ASSET)
    )
    asset_route = respx.get(f"{STAC_URL}/collections/coll-1/items/item-1/data").mock(
        return_value=httpx.Response(200, content=b"asset-bytes")
    )
    with patch("eoepca_client.auth.token_path", return_value=token_path):
        Client("develop").eoapi.download_asset(
            "coll-1", "item-1", "data", tmp_path / "out.bin"
        )
    assert (
        asset_route.calls.last.request.headers["Authorization"] == "Bearer test-bearer"
    )


def test_profile_uses_workspace_api_client() -> None:
    # workspace-api's token carries a superset audience that also satisfies
    # STAC and openEO — see config.py's comment on _BUILTIN["develop"].
    assert resolve_platform("develop").client_id == "workspace-api"


def test_profile_urls() -> None:
    profile = resolve_platform("develop")
    assert profile.realm == "eoepca"
    assert profile.keycloak_url == "https://iam-auth.develop.eoepca.org"
    assert profile.rdc_url == "https://resource-catalogue.develop.eoepca.org"
