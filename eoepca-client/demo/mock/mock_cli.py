"""Run the real `eoepca` CLI with the platform replaced by canned responses.

Used by demo-mock.tape to record the demo when develop.eoepca.org is down.
Argument parsing, prompts, tables, and error formatting are the real CLI's;
only the calls that would reach the network are swapped for fixtures captured
from real runs against develop (see fixtures/).
"""

from __future__ import annotations

import base64
import json
import os
import shutil
import sys
import time
from pathlib import Path
from types import SimpleNamespace
from typing import Any

from eoepca_client import auth, cli
from eoepca_client.client import Client, EoApi
from eoepca_client.models import S3Credentials, StacItemRef
from eoepca_client.stac_tx import StacTx

FIXTURES = Path(__file__).parent / "fixtures"
STATE = Path(os.environ.get("EOEPCA_MOCK_STATE", Path(__file__).parent / ".state.json"))
ISSUER = "https://iam-auth.develop.eoepca.org/realms/eoepca"


def _fixture(name: str) -> Any:
    return json.loads((FIXTURES / name).read_text())


def _state() -> dict[str, Any]:
    return json.loads(STATE.read_text()) if STATE.is_file() else {}


def _save(state: dict[str, Any]) -> None:
    STATE.write_text(json.dumps(state))


def _latency(seconds: float) -> None:
    time.sleep(seconds)


def _b64(data: dict[str, Any]) -> str:
    return base64.urlsafe_b64encode(json.dumps(data).encode()).rstrip(b"=").decode()


# --- auth ---------------------------------------------------------------


def login(
    profile: Any,
    *,
    username: str | None = None,
    password: str | None = None,
    prompt: Any = None,
    **_: Any,
) -> Any:
    state = _state()
    if state.get("logged_in") and not (username and password):
        return None
    if not (username and password) and prompt is not None:
        username, password = prompt()
    _latency(0.8)
    _save(
        {
            **state,
            "logged_in": True,
            "username": username or "eric",
            "exp": int(time.time()) + 300,
        }
    )
    return True


def get_bearer(profile: Any) -> str | None:
    state = _state()
    if not state.get("logged_in"):
        return None
    claims = {
        "preferred_username": state["username"],
        "iss": ISSUER,
        "exp": state["exp"],
    }
    return f"{_b64({'alg': 'none'})}.{_b64(claims)}."


def logout(platform: str | None = None) -> None:
    STATE.unlink(missing_ok=True)


# --- STAC ---------------------------------------------------------------


def list_collections(self: EoApi) -> list[dict[str, Any]]:
    _latency(0.6)
    return _fixture("collections.json")


def stac(self: EoApi) -> Any:
    def search(collections: list[str], **_: Any) -> Any:
        _latency(1.0)
        if collections == ["eric.foo"]:
            features = _state().get("items", [])
        else:
            features = _fixture("items.json")
        return SimpleNamespace(
            items=lambda: [SimpleNamespace(to_dict=lambda f=f: f) for f in features]
        )

    return SimpleNamespace(search=search)


def download_asset(
    self: EoApi, collection: str, item_id: str, asset_key: str, dest: Path
) -> Path:
    _latency(1.2)
    shutil.copy(FIXTURES / "thumbnail.jpg", dest)
    return dest


def tx_init(self: StacTx, profile: Any, *, bearer: str | None = None) -> None:
    pass


def add_item(self: StacTx, collection: str, path_or_url: str) -> StacItemRef:
    _latency(0.8)
    item = json.loads(Path(path_or_url).read_text())
    state = _state()
    state["items"] = [i for i in state.get("items", []) if i["id"] != item["id"]] + [
        item
    ]
    _save(state)
    return StacItemRef.from_stac_dict(item)


def delete_item(self: StacTx, collection: str, item_id: str) -> None:
    _latency(0.6)
    state = _state()
    state["items"] = [i for i in state.get("items", []) if i["id"] != item_id]
    _save(state)


# --- workspace / S3 -----------------------------------------------------


class Workspace:
    bucket_name = "ws-eric"

    def credentials(self) -> S3Credentials:
        _latency(0.8)
        return S3Credentials(
            bucketname=self.bucket_name,
            access="x",
            secret="x",
            endpoint="https://minio.develop.eoepca.org",
            region="eoepca-demo",
        )

    def list_objects(self, prefix: str = "") -> list[str]:
        _latency(1.0)
        return [k for k in _fixture("s3-keys.json") if k.startswith(prefix)]

    def upload_file(self, path: Path, key: str | None = None) -> str:
        _latency(1.5)
        key = key or path.name
        raise RuntimeError(
            f"Failed to upload {path} to {self.bucket_name}/{key}: An error occurred "
            "(413) when calling the PutObject operation: Request Entity Too Large"
        )


# --- openEO -------------------------------------------------------------

RESULTS = {"graph.json": "iceland.png", "ndvi.json": "ndvi.png"}


class Processing:
    def list_processes(self) -> list[dict[str, Any]]:
        _latency(1.0)
        return _fixture("processes.json")

    def download(self, graph: str, dest: Path) -> Path:
        _latency(6.0)
        shutil.copy(FIXTURES / RESULTS[Path(graph).name], dest)
        return dest


def main() -> None:
    auth.login = login
    auth.get_bearer = get_bearer
    auth.logout = logout
    EoApi.list_collections = list_collections
    EoApi.stac = stac
    EoApi.download_asset = download_asset
    StacTx.__init__ = tx_init
    StacTx.add_item = add_item
    StacTx.delete_item = delete_item
    Client.workspace = property(lambda self: Workspace())
    Client.processing = property(lambda self: Processing())
    sys.argv[0] = "eoepca"
    cli.app()


if __name__ == "__main__":
    main()
