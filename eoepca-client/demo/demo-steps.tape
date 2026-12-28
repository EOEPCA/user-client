# Demo steps shared by demo.tape (live) and demo-mock.tape (canned).
# Not meant to be run on its own: it has no Output or settings.

# --- 1. Login and identity ---
Type "# Log in to EOEPCA (Keycloak). The token is stored and refreshed automatically." Enter
Sleep 500ms
Type "eoepca login" Enter
Wait /Username/
Type "eric" Enter
Wait /Password/
Type "changeme" Enter
Wait
Sleep 1s
Type "# Who am I logged in as?" Enter
Type "eoepca whoami" Enter
Wait
Sleep 3s
Type "clear" Enter

# --- 2. Discover and search data ---
Type "# Which STAC collections does the platform offer?" Enter
Type "eoepca stac collections" Enter
Wait
Sleep 3s
Type "# Search Sentinel-2 scenes over Reykjavik, October 2023" Enter
Type "eoepca stac search -c sentinel-2-iceland --bbox=-22.0,64.0,-21.8,64.2 --datetime 2023-10-01/2023-10-31 --limit 3" Enter
Wait
Sleep 3s
Type "clear" Enter

# --- 3. Download an asset ---
Type "# Download the thumbnail of one scene and show it" Enter
Type "eoepca stac asset download sentinel-2-iceland S2A_27WVM_20231031_0_L2A thumbnail thumbnail.jpg" Enter
Wait
Type "chafa --format symbols --symbols block --size 90x30 thumbnail.jpg" Enter
Wait
Sleep 3s
Type "clear" Enter

# --- 4. Add and remove a STAC item ---
Type "# Publish a STAC item into my own collection..." Enter
Type "eoepca stac item add eric.foo item.geojson" Enter
Wait
Sleep 1s
Type "eoepca stac search -c eric.foo" Enter
Wait
Sleep 2s
Type "# ...and remove it again" Enter
Type "eoepca stac item rm eric.foo demo-item" Enter
Wait
Sleep 2s
Type "clear" Enter

# --- 5. Workspace storage (S3) ---
Type "# My workspace bucket: credentials come from the Workspace API (keys never shown)" Enter
Type "eoepca workspace info" Enter
Wait
Sleep 3s
Type "# Browse objects in the bucket" Enter
Type "eoepca s3 ls end2end/ | head -8" Enter
Wait
Sleep 3s
Type "clear" Enter

# --- 6. openEO processing ---
Type "# Processes offered by the openEO backend" Enter
Type "eoepca process list | head -14" Enter
Wait
Sleep 3s
Type "clear" Enter
Type "# Run a process graph on the platform: true-colour image of Reykjavik" Enter
Type "eoepca process download graph.json iceland.png" Enter
Wait
Type "chafa --format symbols --symbols block --size 90x30 iceland.png" Enter
Wait
Sleep 4s
Type "clear" Enter
Type "# Same area, NDVI: water red, vegetation green" Enter
Type "eoepca process download ndvi.json ndvi.png" Enter
Wait
Type "chafa --format symbols --symbols block --size 90x30 ndvi.png" Enter
Wait
Sleep 4s
Type "clear" Enter

# --- 7. Store the result: known platform issue ---
Type "# Store the result in the workspace bucket." Enter
Type "# Known issue: develop's MinIO gateway rejects every upload (413)." Enter
Type "eoepca s3 upload iceland.png" Enter
Wait
Sleep 4s
Type "clear" Enter

# --- 8. Scripting ---
Type "# Every command speaks JSON for scripting" Enter
Type "eoepca stac collections -o json | jq -r '.[].id'" Enter
Wait
Sleep 4s
