# More design

Design docs for extending the CLI/library beyond the MVP
([issue #18](https://github.com/EOEPCA/user-client/issues/18), follow-up to
[issue #11](https://github.com/EOEPCA/user-client/issues/11)). Each covers
one part of the user journey: login (already shipped), data access,
processing, and results storage.

1. [Discovery extension](1-discovery-extension.md) — consuming the rest of the
   API catalog (`workspace-api`, `s3`, `openeo` rels).
2. [Auth and workspace credentials](2-auth-and-workspace-credentials.md) —
   fetching S3 credentials from the Workspace API ("key sharing").
3. [Data access](3-data-access.md) — downloading STAC assets; using local
   files interchangeably with remote ones.
4. [Processing (openEO)](4-processing-openeo.md) — running processes against
   the `titiler-openeo` backend.
5. [Results storage](5-results-storage.md) — uploading local files and
   processing results to the user's workspace bucket.

Each doc follows: Problem/current state, Design, Open questions to verify,
Out of scope. Several open questions depend on validating behaviour against
the real `develop.eoepca.org` deployment (workspace-api credential shape,
titiler-openeo batch-job support) before implementation starts.

All 5 are now implemented. [Cluster verification
findings](cluster-verification-findings.md) covers what broke (or would
break) when actually run against the real `develop.eoepca.org` deployment —
including one critical S3-addressing bug that failed 100% of uploads. All 5
findings have since been fixed and re-verified live.
