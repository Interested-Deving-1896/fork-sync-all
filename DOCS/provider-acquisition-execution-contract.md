# Provider acquisition execution contract

Schema: `schema/provider-acquisition-execution.schema.json`.

This is a declarative contract for a possible future, separately reviewed
provider archive client. It is not an executable downloader and does not
authorize network access. The current acquisition planner remains offline
and plan-only.

The contract requires:
- a fixed provider origin bound to the declared provider;
- a canonical HTTPS repository URL and full immutable commit;
- an explicit request timeout (1–120 seconds) and response-size ceiling
  (1 byte–1 GiB);
- same-origin redirects only;
- anonymous read-only access (no credentials);
- extraction, source execution, repository writes, and mirror propagation
  hard-disabled.

Schema conformance alone does not prove that a URL resolves to the expected
provider object, that archive bytes correspond to the expected commit, or
that the archive is complete, safe, licensed, or authentic. A future client
must enforce URL parsing and origin/path checks before connecting, stream
with hard byte/time limits, reject redirect origin changes, independently
digest the received bytes, and verify commit correspondence and provenance.
It must not interpret this schema as permission to enable any disabled action.

No network client, archive fetch, extraction, materialization, repository
mutation, mirror operation, or downstream BDFS hand-off is implemented here.

## Automated schema-instance validation

The offline test suite validates this document's schema with the Draft 2020-12
validator from the pinned `jsonschema==4.23.0` test dependency, including URI
format checks. It exercises valid GitHub and GitLab examples and rejects
provider-origin mismatches, malformed commits and URIs, out-of-range resource
limits, unknown fields, and any attempt to enable extraction, execution,
repository writes, or mirror propagation.

This remains offline schema validation only. It does not make HTTP requests,
authenticate provider metadata, prove archive-to-commit correspondence, or
authorize acquisition.
