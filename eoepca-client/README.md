# eoepca-client

Client library and CLI for EOEPCA.

## Requirements

- Python 3.12 or higher

## Quickstart

Install with [uv](https://docs.astral.sh/uv/) (Python 3.12+).

From PyPI (when published):

```bash
uv tool install eoepca-client
```

From this repository (current option — the package is not on PyPI yet):

```bash
cd eoepca-client
uv tool install .
```

Or add to a project and use `uv run`:

```bash
uv add eoepca-client
uv run eoepca login
```

Log in with your platform username and password:

```bash
uv run eoepca login --username USER --password PASS
```

Or interactively (prompts on a TTY):

```bash
uv run eoepca login
```

Or via environment variables:

```bash
export EOEPCA_USERNAME=... EOEPCA_PASSWORD=...
uv run eoepca login
```

Device flow is used only when `EOEPCA_CLIENT_SECRET` is set (confidential clients).

Search STAC items:

```bash
eoepca stac search --collection <collection-id> --bbox -10,40,5,55 --limit 5
```

```bash
eoepca stac item add <collection-id> ./item.geojson
eoepca stac item rm <collection-id> <item-id>
```

`stac item add` accepts either a local file path or a URL for the item body
— use whichever is convenient.

Download an asset from an item:

```bash
eoepca stac asset download <collection-id> <item-id> <asset-key> ./out.tif
```

Show your workspace's S3 bucket info:

```bash
eoepca workspace info
```

Upload, list, and download files in your workspace bucket:

```bash
eoepca s3 upload ./out.tif result.tif   # key defaults to the file's basename
eoepca s3 ls
eoepca s3 download result.tif ./out.tif
```

`workspace`/`s3` commands require the `s3` extra
(`pip install eoepca-client[s3]`).

List and run openEO processes:

```bash
eoepca process list
eoepca process download ./graph.json ./result.tif  # graph.json: an openEO process graph
```

`process` commands require the `processing` extra
(`pip install eoepca-client[processing]`).

List collections in resource and data catalogue:

```bash
eoepca resource-and-data-catalogue collections
```

Search a collection in resource and data catalogue (various CLI options):

```bash
eoepca resource-and-data-catalogue items <collectionId>
eoepca resource-and-data-catalogue items <collectionId> --query lorem
eoepca resource-and-data-catalogue items <collectionId> --datetime 2025-11-11
eoepca resource-and-data-catalogue items <collectionId> --datetime 2025-11-11/..
eoepca resource-and-data-catalogue items <collectionId> --datetime ../2025-11-11
eoepca resource-and-data-catalogue items <collectionId> --bbox -180,-90,180,90
eoepca resource-and-data-catalogue items <collectionId> --limit 2
```

Check who you are logged in as:

```bash
eoepca whoami
```

Use `--output json` on any command for machine-readable output.

## Platform discovery

`-p` / `--platform` accepts:

- a **named platform** from builtins or `~/.config/eoepca/config.toml` (e.g. `develop`)
- a **local API catalog** file (RFC 9727 linkset JSON)
- a **catalog URL** (`https://…/.well-known/api-catalog`, or a base URL that is completed with that path)
- a **domain** (fetches `https://<domain>/.well-known/api-catalog`)

```bash
eoepca stac collections -p ./api-catalog.json
eoepca login -p develop                              # built-in develop config
eoepca login -p https://<deployment>/.well-known/api-catalog
eoepca whoami -p staging.example.org
```

The catalog supplies the OIDC issuer (`eoepca:default_client_id`, realm), the
STAC endpoint (preferring a `data` target with `eoepca:auth: oidc-write`),
and — when present — the `workspace-api`, `s3` (incl. `eoepca:virtual_hosting`),
and `openeo` (`titiler-openeo` backend) endpoints.

## Library usage

```python
from pathlib import Path

from eoepca_client import Client

c = Client(platform="develop")
c.login()

# Read — returns a pre-configured pystac_client.Client
stac = c.eoapi.stac()

# list_collections() uses plain HTTP rather than stac.get_collections(),
# which validates each collection strictly against the STAC spec and can
# reject collections with incomplete metadata.
for col in c.eoapi.list_collections():
    print(col["id"], col.get("title"))

search = stac.search(collections=["my-coll"], bbox=[-10, 40, 5, 55], limit=5)
for item in search.items():
    print(item.id)

# Write — STAC Transactions helper
tx = c.eoapi.stac_transactions
created = tx.add_item("my-coll", "./item.geojson")
tx.delete_item("my-coll", created.id)

# Process (openEO) and store the result in your workspace bucket
graph = "./graph.json"  # or a process graph dict, JSON string, or URL
result_path = c.processing.download(graph, Path("/tmp/result.tif"))
uri = c.workspace.upload_file(result_path)
```

## Notebooks

Interactive walkthroughs of the same workflows live in
[`notebooks/`](notebooks/):

- [`01-getting-started.ipynb`](notebooks/01-getting-started.ipynb) — login,
  discover collections, search, download an asset, add/remove a STAC item.
- [`02-processing-and-storage.ipynb`](notebooks/02-processing-and-storage.ipynb)
  — run an openEO process and store/retrieve the result in your workspace
  bucket.

```bash
pip install jupyter 'eoepca-client[s3,processing]'
jupyter notebook notebooks/
```

## Installation (development)

From the repository:

```bash
cd eoepca-client
uv sync --extra dev --extra test
```

Verify the CLI:

```bash
uv run eoepca --help
```

## Testing

```bash
cd eoepca-client
uv sync --extra test
uv run pytest
```

Optional live test against develop (requires credentials and a writeable collection):

```bash
EOEPCA_E2E=1 \
EOEPCA_USERNAME=... \
EOEPCA_PASSWORD=... \
EOEPCA_COLLECTION=ws-... \
uv run pytest tests/test_e2e.py -v
```

## Development

Set up pre-commit hooks (config lives at the repository root):

```bash
cd ..  # repository root
uv run --project eoepca-client pre-commit install
```

## License

This project is licensed under the Apache License 2.0 — see the [LICENSE](../LICENSE) file at the repository root.
