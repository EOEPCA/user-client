# eoepca-client demo

A walkthrough of the `eoepca` CLI against `develop.eoepca.org`: login, data
discovery, STAC writes, workspace storage, and openEO processing.

## Setup

Run everything from this directory, which holds the input files:

- `graph.json` — openEO process graph: an RGB image of Iceland
  (Sentinel-2, 2023-10-31) scaled to PNG.
- `ndvi.json` — openEO process graph: NDVI (vegetation index) over the same
  area (Sentinel-2, 2023-07-18), coloured red (water) to green (vegetation).
- `item.geojson` — a minimal STAC item (`demo-item`) for the write demo.

```bash
cd eoepca-client/demo
```

`eoepca` must be the current version of this repo. Either activate the
project venv (`source ../.venv/bin/activate`) or install it as an editable
tool:

```bash
uv tool install --reinstall --editable '..[s3,processing]'
```

## 1. Login and identity

```bash
# Log in to the platform's Keycloak; the token (with refresh) is stored locally
eoepca login

# Show who we are logged in as and when the token expires
eoepca whoami
```

## 2. Discover and search data

```bash
# List the STAC collections available on the platform
eoepca stac collections

# Search Sentinel-2 scenes over Reykjavik for October 2023
# (keep the "=" in --bbox=, otherwise the leading minus is read as a flag)
eoepca stac search -c sentinel-2-iceland --bbox=-22.0,64.0,-21.8,64.2 \
  --datetime 2023-10-01/2023-10-31 --limit 3
```

## 3. Download an asset

```bash
# Download the thumbnail asset of one scene found above
eoepca stac asset download sentinel-2-iceland S2A_27WVM_20231031_0_L2A thumbnail thumbnail.jpg

# Open it
xdg-open thumbnail.jpg
```

## 4. Add and remove a STAC item

```bash
# Publish a local STAC item into eric's own collection
eoepca stac item add eric.foo item.geojson

# Confirm it is now searchable
eoepca stac search -c eric.foo

# Remove it again
eoepca stac item rm eric.foo demo-item
```

## 5. Workspace storage (S3)

```bash
# Show the workspace bucket, S3 endpoint, and region (never the keys)
eoepca workspace info

# List objects in the workspace bucket under a prefix
eoepca s3 ls end2end/

# Download an object from the workspace bucket
eoepca s3 download application-package/s-expression/s-expression-0_0_2.cwl app.cwl
```

## 6. openEO processing

```bash
# List the processes the openEO backend (titiler-openeo) supports
eoepca process list

# Run the process graph on the platform and download the result (~5-10 s)
eoepca process download graph.json iceland.png

# Open it
chafa iceland.png

# Compute NDVI on the platform: red + NIR bands -> NDVI -> red-yellow-green colormap
eoepca process download ndvi.json ndvi.png

# Open it: water is red, vegetation green, built-up areas pale
chafa ndvi.png
```

## 7. Store the result — known platform issue

```bash
# Upload the processed image to the workspace bucket.
# Currently fails with "413 Request Entity Too Large": the MinIO ingress on
# develop has APISIX client-control set to max_body_size: 0, which rejects
# any request with a body. Platform-side misconfiguration, not a client bug —
# listing and downloading (above) work because they send no body.
eoepca s3 upload iceland.png
```

## 8. Scripting (optional)

```bash
# Every command supports -o json for use in scripts
eoepca stac collections -o json | jq -r '.[].id'
```

## Record the demo video

`demo.tape` scripts the whole walkthrough above for
[VHS](https://github.com/charmbracelet/vhs): it types each command with a short
comment, runs it for real against develop, and renders `eoepca-cli-demo.mp4`
(1600×900). Re-render whenever the platform or the CLI changes.

```bash
go install github.com/charmbracelet/vhs@latest   # also needs ttyd and ffmpeg
~/go/bin/vhs demo.tape
```

Check the platform is healthy first (`eoepca login` and `eoepca stac collections`
must succeed) — every step is live, so a broken service ends up in the video.

If develop is unavailable, render the same walkthrough with the platform mocked:

```bash
~/go/bin/vhs demo-mock.tape
```

A terminal can only draw an image as ~30 rows of block characters, so after
rendering either tape, swap the chafa mosaics for the real images (it finds where
and when chafa drew each one and overlays the file at full resolution):

```bash
uv run --no-project --with numpy python overlay_images.py eoepca-cli-demo.mp4
```

`demo-mock.tape` puts `mock/eoepca` first on `PATH`. It runs the real CLI
(argument parsing, prompts, tables, errors) with only the network calls replaced
by fixtures captured from real develop runs (`mock/fixtures/`: STAC items, openEO
process list, and the actual thumbnail, RGB and NDVI results). Both tapes share
their steps in `demo-steps.tape`.

## Cleanup

```bash
# Remove downloaded files and log out
rm -f thumbnail.jpg iceland.png ndvi.png app.cwl
eoepca logout
```
