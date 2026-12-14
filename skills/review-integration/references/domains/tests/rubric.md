# Severity rubric — tests

Canonical review guidance for standalone and hosted reviewers. Apply the
[shared definitions and calibration](../severity-core.md) and
[shared conflict resolutions](../conflicts-core.md).

## Universal rules (same severity regardless of package age)

| Domain | Finding | Severity |
|--------|---------|----------|
| Tests | No handwritten pipeline test/input fixtures | HIGH |
| Tests | Missing test-common-config.yml (optional in package-spec), and a pipeline of the data stream reads `tags` or handles `event.original` by the `preserve_original_event` tag, so that branch is untested | MEDIUM |
| Tests | Missing test-common-config.yml, and no pipeline of the data stream depends on what it sets | LOW |
| Tests | A new data stream has no system test (`_dev/test/system/`), and nothing in the package says why its input cannot run in CI | MEDIUM |
| Tests | The change adds or alters pagination or cursor logic, and no mock serves more than one page, a last page, and a rule for each page that matches the continuation value the program must send | MEDIUM |
| Tests | The change fixes how a template renders a variable, and no policy test renders the value that used to break | MEDIUM |
| Tests | A branch the change adds (in a pipeline, a Painless script or an input program) that no fixture or mock response reaches | MEDIUM |

A test must exercise the change. When a change alters behaviour and leaves the
tests alone, read the unchanged tests and mocks that cover it
(`../../../checklists/test-review-checklist.md`): a mock written for the old
pagination passes while the new one is never run.

## Rules with new-vs-existing severity adjustment

| Domain | Finding | New package | Existing package |
|--------|---------|------------|-----------------|
| Tests | source.geo in dynamic_fields | MEDIUM | LOW (acceptable workaround if version bump not in scope) |

## Generated outputs are excluded

Never read raw `*-expected.json` or `sample_event*.json` during a review, including
through full diffs, repository APIs, or other tools. Do not regenerate, compare,
or audit these snapshots for stale values, mismatches, formatting, or provenance.
Leave their validation to `elastic-package` in CI. Their paths/counts may appear
in the change index solely to explain the exclusion.

One narrow exception: a policy test `.expected` file under `_dev/test/policy/`
may be read for key presence only, to confirm that every variable the fixture's
`vars:` sets has a visible effect in the rendered output. A value that is set in
the fixture and absent from the `.expected` means the template does not read
that variable name (see `template_vars_judgment_residue` in
`consistency-rules.md`). Do not read the `.expected` for anything else.

Review handwritten test configurations, input fixtures, and producing source.
Check which normal, boundary, and failure scenarios they exercise, including
relevant routing branches, missing/optional fields, and recovery behavior. Report
concrete scenario gaps without using generated outputs as evidence.

For a demanding scenario, an already-supplied compact test digest may help. It is
not a default read, proof of complete coverage, or permission to inspect raw
snapshots. Do not create or verify the digest by reading generated outputs.
If permitted evidence is insufficient, state that limitation rather than infer
that all scenarios passed. If only excluded outputs changed, skip the review
without issuing a clean assessment.
