"""EOEPCA CLI."""

from __future__ import annotations

import functools
import json
import sys
import time
from collections.abc import Callable
from enum import StrEnum
from importlib.metadata import version
from pathlib import Path
from typing import Annotated, Any, NoReturn, ParamSpec, TypeVar

import typer
from rich.console import Console
from rich.table import Table

from eoepca_client import auth
from eoepca_client.client import Client
from eoepca_client.models import StacItemRef
from eoepca_client.stac_tx import EoepcaError

app = typer.Typer(name="eoepca", no_args_is_help=True)
stac_cli = typer.Typer(help="STAC commands.", no_args_is_help=True)
item_cli = typer.Typer(help="STAC item transactions.")
stac_cli.add_typer(item_cli, name="item")
asset_cli = typer.Typer(help="STAC asset downloads.")
stac_cli.add_typer(asset_cli, name="asset")
app.add_typer(stac_cli, name="stac")
workspace_cli = typer.Typer(help="Workspace commands.", no_args_is_help=True)
app.add_typer(workspace_cli, name="workspace")
process_cli = typer.Typer(help="openEO processing commands.", no_args_is_help=True)
app.add_typer(process_cli, name="process")
s3_cli = typer.Typer(help="S3 object storage commands.", no_args_is_help=True)
app.add_typer(s3_cli, name="s3")
rdc_cli = typer.Typer(help="Resource and Data Catalogue commands.", no_args_is_help=True)
app.add_typer(rdc_cli, name="resource-and-data-catalogue")

console = Console()
err_console = Console(stderr=True)

P = ParamSpec("P")
R = TypeVar("R")


class OutputFormat(StrEnum):
    table = "table"
    json = "json"


PlatformOption = Annotated[str, typer.Option("-p", "--platform")]
OutputOption = Annotated[OutputFormat, typer.Option("-o", "--output")]


def _exit_error(exc: Exception) -> NoReturn:
    code = exc.exit_code if isinstance(exc, EoepcaError) else 1
    err_console.print(f"[red]Error:[/red] {exc}")
    raise typer.Exit(code=code) from exc


def _handle_errors(fn: Callable[P, R]) -> Callable[P, R]:  # noqa: UP047
    @functools.wraps(fn)
    def wrapper(*args: P.args, **kwargs: P.kwargs) -> R:
        try:
            return fn(*args, **kwargs)
        except typer.Exit:
            raise
        except Exception as exc:
            _exit_error(exc)

    return wrapper


def _print_json(data: Any) -> None:
    if hasattr(data, "model_dump"):
        data = data.model_dump()
    # Plain print, not console.print_json(): -o json is machine-readable
    # output (piped to jq, parsed by scripts) and must never carry ANSI
    # color/highlighting, regardless of terminal detection.
    print(json.dumps(data, indent=2, default=str))


def _print_table(rows: list[dict[str, str]], columns: list[tuple[str, str]]) -> None:
    table = Table(show_header=True, header_style="bold")
    for _, title in columns:
        table.add_column(title)
    for row in rows:
        table.add_row(*(row.get(key, "") for key, _ in columns))
    console.print(table)


def _bbox(value: str) -> list[float]:
    parts = [p.strip() for p in value.split(",")]
    if len(parts) != 4:
        raise typer.BadParameter("bbox must be W,S,E,N")
    try:
        return [float(p) for p in parts]
    except ValueError as exc:
        raise typer.BadParameter("bbox values must be numbers") from exc


def _expires_in(exp: int) -> str:
    delta = exp - int(time.time())
    if delta <= 0:
        return "expired"
    if delta < 60:
        return f"{delta}s"
    if delta < 3600:
        return f"{delta // 60}m"
    if delta < 86400:
        return f"{delta // 3600}h"
    return f"{delta // 86400}d"


def _version_callback(value: bool) -> None:
    if value:
        typer.echo(version("eoepca-client"))
        raise typer.Exit()


@app.callback()
def main(
    version_flag: Annotated[
        bool | None,
        typer.Option("--version", "-V", callback=_version_callback, is_eager=True),
    ] = None,
) -> None:
    """EOEPCA client — login and STAC operations against eoapi."""


@app.command()
@_handle_errors
def login(
    platform: PlatformOption = "develop",
    username: Annotated[str | None, typer.Option("-u", "--username")] = None,
    password: Annotated[str | None, typer.Option("--password")] = None,
    client_id: Annotated[
        str | None,
        typer.Option(help="Override Keycloak client ID."),
    ] = None,
    client_secret: Annotated[
        str | None,
        typer.Option(
            help="Keycloak client secret (enables device flow).",
        ),
    ] = None,
) -> None:
    def _prompt() -> tuple[str, str]:
        return typer.prompt("Username"), typer.prompt("Password", hide_input=True)

    result = auth.login(
        Client(platform).profile,
        username=username,
        password=password,
        client_id=client_id,
        client_secret=client_secret,
        prompt=_prompt if sys.stdin.isatty() else None,
    )
    if result is None:
        typer.echo("Already logged in.")
    else:
        typer.echo("Login successful.")


@app.command()
def logout(
    platform: PlatformOption = "develop",
) -> None:
    auth.logout(platform)
    typer.echo("Logged out.")


@app.command()
@_handle_errors
def whoami(
    platform: PlatformOption = "develop",
    output: OutputOption = OutputFormat.table,
) -> None:
    bearer = auth.get_bearer(Client(platform).profile)
    if bearer is None:
        typer.echo("Not logged in. Run: eoepca login", err=True)
        raise typer.Exit(code=2)
    identity = auth.decode_whoami(bearer)
    if output == OutputFormat.json:
        _print_json(identity)
    else:
        _print_table(
            [
                {
                    "username": identity["preferred_username"],
                    "issuer": identity["iss"],
                    "expires_in": _expires_in(identity["exp"]),
                }
            ],
            [
                ("username", "Username"),
                ("issuer", "Issuer"),
                ("expires_in", "Expires in"),
            ],
        )


@stac_cli.command("collections")
@_handle_errors
def stac_collections(
    platform: PlatformOption = "develop",
    output: OutputOption = OutputFormat.table,
) -> None:
    cols = Client(platform).eoapi.list_collections()
    if output == OutputFormat.json:
        _print_json(cols)
    else:
        _print_table(
            [{"id": c.get("id", ""), "title": c.get("title") or ""} for c in cols],
            [("id", "ID"), ("title", "Title")],
        )


@stac_cli.command("search")
@_handle_errors
def stac_search(
    collection: Annotated[list[str], typer.Option("-c", "--collection")],
    bbox: Annotated[str | None, typer.Option("--bbox")] = None,
    datetime: Annotated[str | None, typer.Option("--datetime")] = None,
    limit: Annotated[int, typer.Option("--limit")] = 10,
    platform: PlatformOption = "develop",
    output: OutputOption = OutputFormat.table,
) -> None:
    kwargs: dict[str, Any] = {
        "collections": collection,
        "limit": limit,
        "max_items": limit,
    }
    if bbox:
        kwargs["bbox"] = _bbox(bbox)
    if datetime:
        kwargs["datetime"] = datetime
    items = list(Client(platform).eoapi.stac().search(**kwargs).items())
    if output == OutputFormat.json:
        _print_json(
            {"type": "FeatureCollection", "features": [i.to_dict() for i in items]}
        )
    else:
        _print_table(
            [
                {
                    "id": r.id,
                    "collection": r.collection or "",
                    "datetime": r.datetime or "",
                    "bbox": ",".join(map(str, r.bbox)) if r.bbox else "",
                }
                for r in (StacItemRef.from_stac_dict(i.to_dict()) for i in items)
            ],
            [
                ("id", "ID"),
                ("collection", "Collection"),
                ("datetime", "Datetime"),
                ("bbox", "BBox"),
            ],
        )


@item_cli.command("add")
@_handle_errors
def stac_item_add(
    collection: Annotated[str, typer.Argument()],
    path_or_url: Annotated[str, typer.Argument()],
    platform: PlatformOption = "develop",
    output: OutputOption = OutputFormat.table,
) -> None:
    created = Client(platform).eoapi.stac_transactions.add_item(collection, path_or_url)
    if output == OutputFormat.json:
        _print_json(created)
    else:
        typer.echo(created.id)


@item_cli.command("rm")
@_handle_errors
def stac_item_rm(
    collection: Annotated[str, typer.Argument()],
    item_id: Annotated[str, typer.Argument()],
    platform: PlatformOption = "develop",
) -> None:
    Client(platform).eoapi.stac_transactions.delete_item(collection, item_id)


@asset_cli.command("download")
@_handle_errors
def stac_asset_download(
    collection: Annotated[str, typer.Argument()],
    item_id: Annotated[str, typer.Argument()],
    asset_key: Annotated[str, typer.Argument()],
    dest: Annotated[Path, typer.Argument()],
    platform: PlatformOption = "develop",
) -> None:
    path = Client(platform).eoapi.download_asset(collection, item_id, asset_key, dest)
    typer.echo(str(path))


@workspace_cli.command("info")
@_handle_errors
def workspace_info(
    platform: PlatformOption = "develop",
    output: OutputOption = OutputFormat.table,
) -> None:
    client = Client(platform)
    creds = client.workspace.credentials()
    naming_pattern = client.profile.workspace_bucket_pattern or ""
    if output == OutputFormat.json:
        _print_json({**creds.model_dump(), "naming_pattern": naming_pattern})
    else:
        _print_table(
            [
                {
                    "bucket": creds.bucketname,
                    "endpoint": creds.endpoint,
                    "region": creds.region,
                    "naming_pattern": naming_pattern,
                }
            ],
            [
                ("bucket", "Bucket"),
                ("endpoint", "Endpoint"),
                ("region", "Region"),
                ("naming_pattern", "Naming pattern"),
            ],
        )


@process_cli.command("list")
@_handle_errors
def process_list(
    platform: PlatformOption = "develop",
    output: OutputOption = OutputFormat.table,
) -> None:
    processes = Client(platform).processing.list_processes()
    if output == OutputFormat.json:
        _print_json(processes)
    else:
        _print_table(
            [
                {
                    "id": p.get("id", ""),
                    "description": (p.get("description") or "")[:60],
                }
                for p in processes
            ],
            [("id", "ID"), ("description", "Description")],
        )


@process_cli.command("download")
@_handle_errors
def process_download(
    graph: Annotated[
        str, typer.Argument(help="Process graph: file path, URL, or inline JSON.")
    ],
    dest: Annotated[Path, typer.Argument()],
    platform: PlatformOption = "develop",
) -> None:
    path = Client(platform).processing.download(graph, dest)
    typer.echo(str(path))


@s3_cli.command("upload")
@_handle_errors
def s3_upload(
    local_path: Annotated[Path, typer.Argument()],
    key: Annotated[str | None, typer.Argument()] = None,
    platform: PlatformOption = "develop",
    output: OutputOption = OutputFormat.table,
) -> None:
    uri = Client(platform).workspace.upload_file(local_path, key)
    if output == OutputFormat.json:
        _print_json({"uri": uri})
    else:
        typer.echo(uri)


@s3_cli.command("ls")
@_handle_errors
def s3_ls(
    prefix: Annotated[str, typer.Argument()] = "",
    platform: PlatformOption = "develop",
    output: OutputOption = OutputFormat.table,
) -> None:
    keys = Client(platform).workspace.list_objects(prefix)
    if output == OutputFormat.json:
        _print_json(keys)
    else:
        _print_table([{"key": k} for k in keys], [("key", "Key")])


@s3_cli.command("download")
@_handle_errors
def s3_download(
    key: Annotated[str, typer.Argument()],
    dest: Annotated[Path, typer.Argument()],
    platform: PlatformOption = "develop",
) -> None:
    path = Client(platform).workspace.download_file(key, dest)
    typer.echo(str(path))


@rdc_cli.command("collections")
@_handle_errors
def rdc_collections(
    platform: PlatformOption = "develop",
    output: OutputOption = OutputFormat.table,
) -> None:
    cols = Client(platform).rdc.list_collections()
    if output == OutputFormat.json:
        _print_json(cols)
    else:
        _print_table(
            [{"id": c.get("id", ""), "title": c.get("title") or ""} for c in cols],
            [("id", "ID"), ("title", "Title")]
        )


@rdc_cli.command("items")
@_handle_errors
def rdc_items(
    collection: Annotated[str, typer.Argument()],
    bbox: Annotated[str | None, typer.Option("--bbox")] = None,
    datetime: Annotated[str | None, typer.Option("--datetime")] = None,
    query: Annotated[str | None, typer.Option()] = None,
    limit: Annotated[int, typer.Option("--limit")] = 10,
    platform: PlatformOption = "develop",
    output: OutputOption = OutputFormat.table,
) -> None:

    kwargs: dict[str, Any] = {
        "collection": collection,
        "datetime": datetime,
        "query": query,
        "limit": limit
    }
    if bbox:
        kwargs["bbox"] = _bbox(bbox)

    cols = Client(platform).rdc.list_items(**kwargs)
    if output == OutputFormat.json:
        _print_json(cols)
    else:
        _print_table(
            [{"id": c.get("id", ""), "title": c['properties'].get("title") or ""} for c in cols['features']],
            [("id", "ID"), ("title", "Title")]
        )


if __name__ == "__main__":
    app()
