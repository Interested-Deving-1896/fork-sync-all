# Offline provider acquisition planning

Implementation: `scripts/provider-acquisition-plan.py`.

This stage converts a previously validated provider evidence record into a
non-executable acquisition plan. It requires the caller to repeat the exact
canonical repository URL and full immutable commit ID as explicit allowlist
arguments. A mismatch is rejected. The archive URL is inherited only from
the metadata validator, which enforces the GitHub/GitLab host and exact
repository/commit path shape.

## Usage

```sh
python3 scripts/provider-acquisition-plan.py \
  config/provider-evidence.github.example.json \
  --allow-repository https://github.com/acme/widget \
  --allow-commit aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa
python3 -m pytest -q tests/test_provider_acquisition_plan.py
```

## Safety boundary

The output is a plan, not an acquisition. Network access, credentials,
redirects, archive extraction, source execution, repository writes, and mirror
propagation are explicitly disabled. No response-size or timeout is implied
or selected by this stage. The plan enumerates the controls that a future
separately reviewed downloader must implement: fixed provider API origins,
bounded response size and timeout, same-origin redirect policy, read-only
permissions, archive/commit correspondence, independent archive digest,
and license/provenance review.

The explicit allowlist proves only that the input matches the values supplied
to this invocation; it does not establish that those values were independently
approved, that the provider supplied authentic metadata, or that the archive
contains the complete source tree. This tool performs no HTTP requests and
must not be described as downloading or materializing source.
