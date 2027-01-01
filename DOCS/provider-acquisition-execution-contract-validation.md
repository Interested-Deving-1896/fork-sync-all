# Provider acquisition execution contract validation

Implementation: `scripts/validate-provider-acquisition-execution.py`.

This offline validator complements JSON Schema validation by parsing provider
URLs and binding the archive path to the exact repository path and full
immutable commit. It rejects credential-bearing URLs, noncanonical paths,
encoded path separators, query/fragment smuggling, cross-host URLs, provider
origin mismatches, invalid resource limits, and any enabled extraction,
source-execution, repository-write, or mirror-propagation capability.

Run it against either checked-in example:

```sh
python scripts/validate-provider-acquisition-execution.py \
  config/provider-acquisition-execution.github.example.json
python scripts/validate-provider-acquisition-execution.py \
  config/provider-acquisition-execution.gitlab.example.json
```

The validator performs no network access and obtains no credentials. A
successful result means only that the declarative contract is internally
consistent. It does not authenticate provider identity or provenance, verify
TLS, fetch an archive, prove archive bytes correspond to the commit, extract
content, assess licensing, or authorize acquisition. The future provider
client remains a separate implementation and review gate.
