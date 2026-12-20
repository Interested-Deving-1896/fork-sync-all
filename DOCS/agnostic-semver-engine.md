# FSA Agnostic SemVer Engine

FSA consumes the strict SemVer 2.0.0 implementation vendored from canonical UAAPI at \`fsa-api/uaa/lib/semver.py\`. The identical snapshot in \`vendor/unified-agnostic-api/lib/semver.py\` is checked by offline tests and maintained by the existing UAA vendor synchronization workflow.

## Policy adapter

The offline policy adapter accepts a versioned JSON request at \`POST /api/fsa/semver/evaluate\`:

~~~json
{"schema_version":1,"context":"tag","version":"v1.2.3","tag_prefix":"v","constraint":">=1.0.0 <2.0.0"}
~~~

Contexts are \`tag\`, \`release\`, \`mirror\`, \`ota\`, and \`compatibility\`. A tag prefix is never stripped implicitly: callers must provide an exact \`tag_prefix\`, and it is accepted only in tag context. Optional constraints use UAAPI's bounded grammar.

Results report SemVer validity and optional constraint match/mismatch. Authorization, artifact integrity, compatibility, and deployment readiness are always \`not_evaluated\`. This adapter does not authorize or perform release, tag, mirror, OTA, or deployment operations.

UAAPI owns parsing, strict validation, precedence, sorting, increments, and constraint semantics. FSA owns repository scope and policy mapping. The adapter imports the vendored UAAPI module and contains no second parser. The route is disabled by default pending review. Registration remains pending #1168; workflow binding is coordinated with #1175.

SemVer validity is not proof of authenticity, signatures, compatibility, authorization, or deployment safety.
