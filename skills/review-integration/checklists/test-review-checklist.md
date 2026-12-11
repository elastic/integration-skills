# Test review checklist

What a reviewer checks in handwritten tests. How to write and run a test is in
the `integration-testing` skill. Generated `*-expected.json` and
`sample_event*.json` are excluded from review (see
`../references/domains/tests/rubric.md`): every item is about handwritten
inputs, configurations and mocks.

**Start from the change, not from the tests.** List what the change adds or
alters (a branch, a field, a request, a variable, a page of results), then
find the test that would fail if that part were wrong. When the change leaves
a test or a mock untouched, read the untouched file: a mock written for the
old behaviour passes while the new behaviour is never run.

Each item has an id (`TEST-1`). Ids are stable: a new item takes the next free number wherever it is
placed, and the number of a removed item is not used again. A host may ask for the id of the rule
behind a finding.

### Pipeline tests (`_dev/test/pipeline/`)

- [ ] TEST-1 Each branch the change adds or alters (a router condition, a sub-pipeline, a branch inside a Painless script, a conditional processor) has an input event that reaches it -- **MEDIUM**
  - Not a branch that ends in a pipeline error (the `on_failure` handler, a `fail` processor): `elastic-package` fails a pipeline test whose output has `error.message`, so no fixture can reach it and pass. Do not ask for one. See "What each kind of test can check" in `../references/domains/conflicts-core.md`
- [ ] TEST-2 The input events include the shapes the source sends for the changed fields: absent, null, empty, and the other type where the pipeline guards for one -- **MEDIUM**
  - These are shapes that the pipeline handles without an error. A shape that makes a processor fail is a failure path: see TEST-1
- [ ] TEST-3 `test-common-config.yml` exists and has `fields.tags: [preserve_original_event]`. The file is optional in package-spec; it matters when a pipeline of the data stream reads `tags` (for example to keep or remove `event.original` by the `preserve_original_event` tag), because no pipeline test reaches that branch without it -- **MEDIUM** if such a pipeline exists and no test config sets the tag; **LOW** if no pipeline of the data stream depends on it
- [ ] TEST-4 A `numeric_keyword_fields` or `dynamic_fields` entry is there because the source sends that shape, not to make a test pass. A number under a `keyword` mapping is usually better converted in the pipeline -- **LOW**
- [ ] TEST-5 Input events are synthetic (`../references/review-calibration.md`, "Data anonymization findings") -- **CRITICAL** for real data

### System tests (`_dev/test/system/`, `_dev/deploy/`)

- [ ] TEST-6 A new data stream has a system test, or the package says why its input cannot run in CI (a cloud storage input with no emulator, for example) -- **MEDIUM**
- [ ] TEST-7 The test configuration selects the changed input and sets the variables the changed template reads. A variable whose default leaves the new path unused is set in at least one configuration -- **MEDIUM**
  - With elastic-package v0.121.0 or later, a value under `data_stream.vars` is also applied to an input-level or package-level variable of the same name (a value under top-level `vars` wins). Such a placement is not a defect, and no finding says the variable is unset. Top-level `vars` is still the documented place: a **LOW** layout note at most
- [ ] TEST-8 The mock matches a request on what the program must send: path, method, query, body, and the continuation value of each page. A rule that answers any request cannot fail when the program stops sending the right one -- **MEDIUM**
- [ ] TEST-9 For pagination or a cursor: more than one page, a last page that ends the walk, and an `assert.hit_count` that only the whole walk reaches -- **MEDIUM**
- [ ] TEST-10 A mock that starts again from its first response is paired with deduplication in the stream or a count that ends the test first. Otherwise a slow run receives the same events twice and the count is not stable -- **MEDIUM**
- [ ] TEST-11 When the change is about an error path, a mock rule returns a status that the program routes to that path -- **LOW**
- [ ] TEST-12 Mock responses and sample logs are synthetic -- **CRITICAL** for real data

### Policy tests (`_dev/test/policy/`)

- [ ] TEST-13 A change to how a template renders a variable has a policy test that sets the value in question, the value that used to render wrongly included -- **MEDIUM**
- [ ] TEST-14 Every variable the fixture sets has a visible effect in its `.expected` file (the key-presence exception of the tests rubric). A set variable with no effect means the template reads another name (see "Manifest to template consistency" in `../references/consistency-rules.md`) -- **MEDIUM**
- [ ] TEST-15 A conditional block that the change adds to a template is rendered by some fixture -- **LOW**

### Script tests (`_dev/test/scripts/`)

A script test is the one kind that can check a failure path, a configuration
that the package must refuse, and an upgrade. When a change is about one of
those and the data stream has script tests, the test to ask for is a script
test, never a pipeline test.

- [ ] TEST-16 Assertions name fields as they are indexed, after the pipeline, not as the input emits them -- **MEDIUM**
- [ ] TEST-17 The mock returns a status that reaches the code under test. Programs treat some non-200 codes as ordinary results, and such a code never reaches error handling -- **MEDIUM**
- [ ] TEST-18 An exact-count assertion also confirms that no more documents arrive (`get_docs -want N -confirm ...`) -- **LOW**
- [ ] TEST-19 A change that claims continuity across an upgrade (a migrated input, a kept cursor, kept data) has an upgrade test: `upgrade_package_latest` between two collections -- **MEDIUM** if claimed and untested
- [ ] TEST-20 An upgrade test upgrades from the version it is about. When the behaviour it guards left in an earlier release, the test installs that release by number -- **MEDIUM**

The format of a script test, its mock service and the reasons behind TEST-16
to TEST-18 are in `integration-testing/references/script-testing.md`. The
system test layout for one input type is in
`integration-testing/references/system-testing-<type>.md`.
