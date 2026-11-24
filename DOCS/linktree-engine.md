# Linktree Engine

The FSA Linktree Engine is a provider-neutral link-in-bio profile pipeline. “Linktree” is a convenient project name, not a dependency on the commercial Linktree service.

## Current implementation

The initial offline core provides:

- A versioned canonical JSON profile (`schema/linktree-profile.schema.json`).
- A dependency-free validator and static HTML/CSS renderer (`scripts/linktree_engine.py`).
- An example profile (`examples/linktree-profile.example.json`).
- Offline unit tests (`tests/test_linktree_engine.py`).
- Escaped user content, HTTP(S)-only destinations, no embedded URL credentials, accessible navigation, responsive styling, `noopener noreferrer`, a restrictive page CSP, and analytics disabled by default.

## Use

Validate a profile:

```sh
python3 scripts/linktree_engine.py validate examples/linktree-profile.example.json
```

Render a static site:

```sh
python3 scripts/linktree_engine.py render examples/linktree-profile.example.json --output /tmp/linktree-site
```

The renderer writes only `index.html` and `style.css` to the requested output directory. It does not publish, modify a remote repository, change DNS, or replace an existing profile.

Run tests:

```sh
python3 -m unittest tests.test_linktree_engine -v
```

## Architecture and next adapters

The canonical profile is the source of truth. Provider adapters translate it into target-specific formats without changing profile semantics:

- Static HTML/CSS and GitHub Pages.
- LittleLink and LittleLink-Server.
- LinkFree and its theme format.
- linkyee and other static profile generators.
- Self-hosted deployments where the application exposes a documented, permitted configuration interface.
- Commercial Linktree only through documented public interfaces or user-authorized exports; never bypass authentication or scrape private account data.

Link audits must call the shared External Services Engine from issue #1067 rather than implementing a second HTTP client. A 403, CAPTCHA, bot restriction, or rate limit is inconclusive, not proof that a destination is dead.

## Safety and privacy

- Analytics provider is `none` in this core. No third-party scripts, pixels, cookies, or telemetry are emitted.
- Only HTTP(S) destinations are accepted; embedded URL credentials and unsafe schemes are rejected.
- All user-controlled text and attribute values are HTML-escaped.
- External links opened in a new tab include `noopener noreferrer`.
- The renderer never embeds secrets and never performs network requests.
- Publishing adapters must be dry-run-first, least-privilege, auditable, idempotent, and must produce reviewable diffs. Domain/DNS changes and destructive replacement remain separate approval-gated actions.

## Current limitations

This is a working validator/static renderer, not yet the complete multi-provider engine. Repository discovery, upstream/fork divergence analysis, URL revalidation, provider import/export adapters, deployment automation, visual/accessibility testing, and cross-port integration remain follow-up work tracked by issue #1124. No existing Linktree URL or profile repository is modified by this initial core.
