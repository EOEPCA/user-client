"""Tests for the Workspace facade."""

from __future__ import annotations

import sys
import time
from pathlib import Path
from unittest.mock import MagicMock, patch

import httpx
import jwt
import pytest
import respx

from eoepca_client.config import resolve_platform
from eoepca_client.stac_tx import AuthError, EoepcaError, ForbiddenError
from eoepca_client.workspace import Workspace

PROFILE = resolve_platform("develop")
BEARER = jwt.encode(
    {
        "preferred_username": "demo-user",
        "iss": "https://iam.example.com/realms/eoepca",
        "exp": int(time.time()) + 3600,
    },
    "secret",
    algorithm="HS256",
)
WORKSPACE_URL = f"{PROFILE.workspace_url}/workspaces/ws-demo-user"
CREDENTIALS_BODY = {
    "name": "ws-demo-user",
    "status": "ready",
    "storage": {
        "credentials": {
            "bucketname": "ws-demo-user",
            "access": "AKIA...",
            "secret": "s3cr3t",
            "endpoint": "https://minio.develop.eoepca.org",
            "region": "eoepca-demo",
        }
    },
}


@respx.mock
def test_credentials_parses_and_caches() -> None:
    route = respx.get(WORKSPACE_URL).mock(
        return_value=httpx.Response(200, json=CREDENTIALS_BODY)
    )
    ws = Workspace(PROFILE, bearer=BEARER)
    creds = ws.credentials()
    assert creds.bucketname == "ws-demo-user"
    assert creds.access == "AKIA..."
    ws.credentials()
    assert route.call_count == 1


@respx.mock
def test_bucket_name() -> None:
    respx.get(WORKSPACE_URL).mock(
        return_value=httpx.Response(200, json=CREDENTIALS_BODY)
    )
    assert Workspace(PROFILE, bearer=BEARER).bucket_name == "ws-demo-user"


def test_missing_workspace_url() -> None:
    profile = PROFILE.model_copy(update={"workspace_url": None})
    with pytest.raises(EoepcaError, match="no workspace-api configured"):
        Workspace(profile, bearer=BEARER).credentials()


def test_no_bearer() -> None:
    with pytest.raises(AuthError, match="Not logged in"):
        Workspace(PROFILE, bearer=None).credentials()


@respx.mock
def test_forbidden() -> None:
    respx.get(WORKSPACE_URL).mock(return_value=httpx.Response(403, text="forbidden"))
    with pytest.raises(ForbiddenError):
        Workspace(PROFILE, bearer=BEARER).credentials()


@respx.mock
def test_missing_credentials_in_response() -> None:
    respx.get(WORKSPACE_URL).mock(
        return_value=httpx.Response(
            200, json={"name": "ws-demo-user", "storage": {"credentials": None}}
        )
    )
    with pytest.raises(EoepcaError, match="No S3 credentials available"):
        Workspace(PROFILE, bearer=BEARER).credentials()


@respx.mock
def test_s3_client_configured() -> None:
    respx.get(WORKSPACE_URL).mock(
        return_value=httpx.Response(200, json=CREDENTIALS_BODY)
    )
    client = Workspace(PROFILE, bearer=BEARER).s3_client()
    assert client.meta.endpoint_url == "https://minio.develop.eoepca.org"
    assert client.meta.region_name == "eoepca-demo"


@respx.mock
def test_s3_client_requires_extra(monkeypatch: pytest.MonkeyPatch) -> None:
    respx.get(WORKSPACE_URL).mock(
        return_value=httpx.Response(200, json=CREDENTIALS_BODY)
    )
    monkeypatch.setitem(sys.modules, "boto3", None)
    with pytest.raises(EoepcaError, match=r"eoepca-client\[s3\]"):
        Workspace(PROFILE, bearer=BEARER).s3_client()


@respx.mock
@patch("boto3.client")
def test_upload_file_default_key(mock_boto3_client: MagicMock, tmp_path: Path) -> None:
    respx.get(WORKSPACE_URL).mock(
        return_value=httpx.Response(200, json=CREDENTIALS_BODY)
    )
    local = tmp_path / "result.tif"
    local.write_bytes(b"data")
    uri = Workspace(PROFILE, bearer=BEARER).upload_file(local)
    mock_boto3_client.return_value.upload_file.assert_called_once_with(
        str(local), "ws-demo-user", "result.tif"
    )
    assert uri == "s3://ws-demo-user/result.tif"


@respx.mock
@patch("boto3.client")
def test_upload_file_explicit_key(mock_boto3_client: MagicMock, tmp_path: Path) -> None:
    respx.get(WORKSPACE_URL).mock(
        return_value=httpx.Response(200, json=CREDENTIALS_BODY)
    )
    local = tmp_path / "result.tif"
    local.write_bytes(b"data")
    uri = Workspace(PROFILE, bearer=BEARER).upload_file(local, key="prefix/out.tif")
    mock_boto3_client.return_value.upload_file.assert_called_once_with(
        str(local), "ws-demo-user", "prefix/out.tif"
    )
    assert uri == "s3://ws-demo-user/prefix/out.tif"
