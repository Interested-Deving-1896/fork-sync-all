# Agnostic SemVer Engine (UAAPI)

UAAPI provides deterministic, offline **strict SemVer 2.0.0** operations through \`POST /api/semver/operation\`. The versioned request contract is \`schemas/semver-operation.schema.json\`.

Operations: \`parse\`/\`validate\`, \`compare\`, \`sort\`, \`increment\` (major/minor/patch), and \`satisfies\`. Example request:

~~~json
{"operation":"compare","left":"1.2.3-rc.1","right":"1.2.3"}
~~~

The same implementation is available locally:

~~~bash
python3 lib/semver.py --operation parse --version 1.2.3
python3 lib/semver.py --operation satisfies --version 1.5.2 --constraint '^1.2.0'
python3 -m unittest discover -s tests -p 'test-semver.py'
~~~

Constraint grammar: exact versions, \`=\`, \`>\`, \`>=\`, \`<\`, \`<=\`, caret, tilde, numeric major/minor wildcards (\`1.x\`, \`1.2.*\`), whitespace/comma AND, and \`||\` OR. Hyphen ranges, loose/partial versions without wildcards, and unknown operators are unsupported and fail explicitly. This is a bounded grammar, not a claim of npm/rubygems compatibility.

Numeric prerelease identifiers compare numerically and below non-numeric identifiers; a release outranks prereleases with the same core. Build metadata is preserved but ignored for precedence. Strict mode is the only mode; malformed values are never coerced.

UAAPI owns provider-neutral semantics only. FSA owns repository/release/tag/OTA policy and authorization. SemVer validity does not establish artifact authenticity, signature validity, compatibility, authorization, or deployment safety. The engine performs no provider calls, tag/release writes, workflow dispatch, mirror propagation, or deployment.
