# Provider acquisition contract identity validation

Implementation: `scripts/validate-provider-acquisition-contract.py`.

Run:

```sh
python scripts/validate-provider-acquisition-contract.py config/provider-acquisition-execution.github.example.json
python -m pytest -q tests/test_provider_acquisition_contract.py
```

The JSON Schema validates the contract's field shapes, fixed provider origins,
resource bounds, redirect policy, anonymous read-only mode, and disabled
mutation/execution flags. This semantic validator adds cross-field checks that
JSON Schema does not express here: the selected provider must match its fixed
origin; repository and archive URLs must use that provider's host; and the
archive path must identify the exact declared repository and full immutable
commit. URL parsing rejects credentials, ports, query strings, fragments,
encoded paths, and unsafe/non-canonical path components.

The validator is entirely offline. It does not connect to a provider, obtain
credentials, download or extract an archive, execute source, write a repository,
or propagate mirrors. A successful result establishes URL/field consistency
only. It does not authenticate provider provenance, prove the archive bytes
correspond to the commit, establish completeness, or approve redistribution.
The execution contract remains declarative; a separately reviewed acquisition
client and trusted capture/evidence process are still required.
