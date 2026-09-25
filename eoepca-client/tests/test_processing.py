"""Tests for the Processing (openEO) facade."""

from __future__ import annotations

import sys
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
from openeo.rest import OpenEoApiError

from eoepca_client.config import resolve_platform
from eoepca_client.processing import Processing
from eoepca_client.stac_tx import AuthError, EoepcaError, NotFoundError

PROFILE = resolve_platform("develop")


def _api_error(status: int) -> OpenEoApiError:
    return OpenEoApiError(
        http_status_code=status, code="Error", message="boom", id="req-1"
    )


def test_missing_openeo_url() -> None:
    profile = PROFILE.model_copy(update={"openeo_url": None})
    with pytest.raises(EoepcaError, match="no openeo backend configured"):
        Processing(profile, bearer="token")


@patch("openeo.connect")
def test_authenticates_with_bearer(mock_connect: MagicMock) -> None:
    Processing(PROFILE, bearer="test-bearer")
    connection = mock_connect.return_value
    connection.authenticate_oidc_access_token.assert_called_once_with("test-bearer")


@patch("openeo.connect")
def test_no_bearer_skips_auth(mock_connect: MagicMock) -> None:
    Processing(PROFILE, bearer=None)
    connection = mock_connect.return_value
    connection.authenticate_oidc_access_token.assert_not_called()


@patch("openeo.connect")
def test_list_processes(mock_connect: MagicMock) -> None:
    mock_connect.return_value.list_processes.return_value = [{"id": "ndvi"}]
    result = Processing(PROFILE, bearer=None).list_processes()
    assert result == [{"id": "ndvi"}]


@patch("openeo.connect")
def test_download(mock_connect: MagicMock, tmp_path: Path) -> None:
    dest = tmp_path / "out" / "result.png"
    graph = {"process_graph": {}}
    path = Processing(PROFILE, bearer="test-bearer").download(graph, dest)
    assert path == dest
    assert dest.parent.is_dir()
    connection = mock_connect.return_value
    connection.download.assert_called_once_with(graph, outputfile=dest, validate=False)


@patch("openeo.connect")
def test_download_requires_login(mock_connect: MagicMock, tmp_path: Path) -> None:
    with pytest.raises(AuthError, match="Not logged in"):
        Processing(PROFILE, bearer=None).download({}, tmp_path / "out.bin")
    mock_connect.return_value.download.assert_not_called()


@pytest.mark.parametrize(
    ("status", "exc_type"),
    [(401, AuthError), (404, NotFoundError)],
)
@patch("openeo.connect")
def test_download_maps_api_errors(
    mock_connect: MagicMock, tmp_path: Path, status: int, exc_type: type[Exception]
) -> None:
    mock_connect.return_value.download.side_effect = _api_error(status)
    with pytest.raises(exc_type):
        Processing(PROFILE, bearer="test-bearer").download({}, tmp_path / "out.bin")


def test_requires_extra(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setitem(sys.modules, "openeo", None)
    with pytest.raises(EoepcaError, match=r"eoepca-client\[processing\]"):
        Processing(PROFILE, bearer=None)
