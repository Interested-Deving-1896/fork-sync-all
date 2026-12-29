# Provider metadata receipt verification

The provider metadata receipt validator checks a previously captured GitHub
or GitLab commit-metadata response without making network requests.

A receipt binds the declared repository and observed ref to the exact provider
API request URL, HTTP 200 status, JSON content type, an offset-aware timestamp,
a recorded TLS-verification claim, the raw UTF-8 response body, and its SHA-256
digest. The validator parses that exact body and requires the provider-returned
full commit ID (sha for GitHub, id for GitLab) to match the expected commit.

Run it with:

```sh
python scripts/provider-metadata-receipt.py config/provider-metadata-receipt.github.example.json
```

This is a consistency and tamper-evidence check for a captured receipt, not
provider authentication. The TLS field is a transport assertion supplied by
the capture process; offline validation cannot independently verify the TLS
session, response origin, signer, completeness, or freshness. The raw-body
digest detects changes only relative to the digest recorded in the same
receipt. A trusted capture process and protected receipt provenance remain
required.

The validator performs no HTTP request, credential access, archive download,
extraction, source execution, repository write, mirror propagation, or BDFS
handoff. It does not authorize a downloader or turn metadata consistency into
license approval.
