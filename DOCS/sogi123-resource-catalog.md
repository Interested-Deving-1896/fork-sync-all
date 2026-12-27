# Agnostic Sogi123 resource discovery — FSA component

This is an initial **offline-only metadata validator** for the proposed Agnostic Sogi123 Engine tracked in [#1535](https://github.com/Interested-Deving-1896/fork-sync-all/issues/1535).

## Current component

- Entrypoint: `scripts/sogi123_resource_catalog.py`
- Unit tests: `tests/test_sogi123_resource_catalog.py`
- Operation: parse and validate a local JSON catalogue; emit a JSON validation report.
- Network access: none.
- Side effects: none; the tool does not write files or mutate repositories.

Example:

```sh
python3 scripts/sogi123_resource_catalog.py path/to/catalogue.json
python3 -m unittest tests.test_sogi123_resource_catalog
```

## Contract boundaries

The component validates stable resource identifiers, canonical HTTPS links, publisher/resource metadata, explicit audience/region/language fields, publication dates, license and source states, freshness timestamps and provenance. It rejects unknown fields and person-level sensitive-data fields.

Unknown license, freshness or source status remains unknown. The validator does not infer age/grade suitability, legal or curriculum status, endorsements, or whether a source is safe/appropriate for a particular person.

## Not implemented

- No network fetcher, crawler, browser automation or external API request.
- No live SOGI 123/BC source availability check.
- No content download or republication.
- No workflow binding, Full Pipeline membership, canonical registry acceptance or production activation.
- No student records, personal profiles, identity inference, analytics or targeting.

UAAPI owns the shared consumer schema/API contract ([UAAPI #54](https://github.com/Interested-Deving-1896/unified-agnostic-api/issues/54)); BDFS consumes optional offline metadata ([BDFS #264](https://github.com/Interested-Deving-1896/btrfs-dwarfs-framework/issues/264)).
