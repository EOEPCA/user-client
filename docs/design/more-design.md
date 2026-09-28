# More design

The CLI/library extension work planned here (discovery extension,
workspace/S3 credentials, data access, openEO processing, results storage)
has been implemented — see the [package
README](../../eoepca-client/README.md) for usage and library examples.

[Cluster verification findings](cluster-verification-findings.md) records
issues found when testing the implementation against a real deployment —
useful background for some of the less obvious choices in the code (S3
addressing style, workspace-name discovery, which OIDC client to log in as,
etc.). Most have been fixed; one (S3 uploads) is currently blocked by a
platform-side misconfiguration, not something the client can work around —
see finding 9.
