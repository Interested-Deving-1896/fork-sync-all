# Mintlify documentation engine integration

## Decision

Treat Mintlify as an optional documentation platform and an architectural reference for docs-as-code workflows. Do not make FSA dependent on Mintlify or move FSA governance into a hosted editor.

## What the source material establishes

- Mintlify renders documentation from a Git repository; its canonical content is Markdown/MDX plus `docs.json`, assets, and optional API specifications.
- Its web editor supports visual and source editing, collaboration, Git synchronization, branch-based work, and PR review flows.
- Its agent can edit documentation and configuration on a branch. Agent output remains a proposed change that must be reviewed.
- The hosted platform is proprietary. Platform API availability and features are plan-dependent; do not assume API access, MCP access, preview entitlement, or OSS-program eligibility.

References:
- https://github.com/mintlify
- https://www.mintlify.com/blog/editor
- https://www.mintlify.com/docs/editor/index
- https://www.mintlify.com/docs/reference/concepts
- https://www.mintlify.com/docs/api/introduction
- https://github.com/mintlify/docs/blob/main/skill.md

## FSA capability model

Define a vendor-neutral documentation-engine capability with these separable stages:

1. **Discover** repository, documentation root, content formats, configuration, assets, and API specifications.
2. **Plan** navigation and information architecture without writing to a protected branch.
3. **Author** Markdown/MDX and config changes on an isolated feature branch.
4. **Validate** syntax, frontmatter, navigation references, links, local assets, API schemas, and generated output offline where possible.
5. **Preview** through local builds or an authorized PR preview integration. A preview is not a production publication.
6. **Review** exact commit diffs, generated artifacts, provenance, and validation evidence.
7. **Publish** only through the existing repository-specific authorization and release gates.

Mintlify is one optional adapter for this model; local Markdown/MDX tooling and other documentation systems remain valid providers.

## FSA governance mapping

- Documentation edits on a dedicated branch and draft PR are within the existing scoped development workflow.
- PR previews are review artifacts and must not be interpreted as production deployment.
- Merge, auto-merge, default-branch writes, production publication, deployment, GitHub App installation, repository permission changes, billing changes, and credential operations remain separately gated under FSA #1011.
- Keep DRY_RUN fail-closed. No workflow may infer permission to publish from permission to edit or preview.
- Use repository-scoped, least-privilege permissions if a future authorized Mintlify GitHub App connection is considered. Never request organization-wide access by default.

## Portability and lock-in controls

- Git remains the source of truth; retain content in the repository under its existing license.
- Keep a provider-neutral content manifest and build/validation path so docs remain useful if Mintlify is unavailable or discontinued.
- Do not require Mintlify-specific components for core technical meaning. Prefer standard Markdown/MDX and isolate provider-specific enhancements.
- Pin CLI/tool versions in any future CI integration and record provenance for generated output.
- Do not commit secrets, private workspace data, customer records, or tokens into documentation.

## Acceptance checks

- [ ] Documented vendor-neutral lifecycle and provider boundary.
- [ ] Preview, merge, publish, and deploy are separate states.
- [ ] No account connection, app installation, hosted site creation, billing change, or production publish in this proposal.
- [ ] Local/offline validation remains possible.
- [ ] Agent-generated edits are reviewable diffs, not privileged direct writes.
- [ ] Future provider adapter must declare capabilities, plan requirements, permissions, side effects, and unsupported operations.

## Current disposition

Architecture and governance proposal only. No Mintlify account is connected, no GitHub App is installed, no hosted site is created, and no content is published or deployed.