# Severity rubric — structure

Canonical review guidance for standalone and hosted reviewers. Apply the
[shared definitions and calibration](../severity-core.md) and
[shared conflict resolutions](../conflicts-core.md).

This reference covers package structure; it does not introduce a standalone
`structure` domain tag. Keep manifest, changelog, build, and docs tags.

## Universal rules (same severity regardless of package age)

| Domain | Finding | Severity |
|--------|---------|----------|
| Manifest | format_version too low for features used | HIGH |
| Manifest | conditions.kibana.version too low for agent or Kibana features used | HIGH |
| Manifest | `conditions.kibana.version` is low (8.19, for example) and every admitted line can provide what the package uses | Not a finding |
| Manifest | `format_version` >= `"3.6.4"` / Kibana `^9.6.0` / agent `^9.4.0` on a package that declares `provider_permissions` (Federated Identity) | Not a finding -- required floors, not an unjustified bump |
| Manifest | Data stream duplicates root manifest fields | MEDIUM |
| Manifest | `owner.github` of the root manifest, with `@` in front, is not among the package's owners in `.github/CODEOWNERS`: the owners of the nearest folder at or above the package that has a line of its own, the last such line winning (host observation `owner_codeowners`) | HIGH -- the repository's CODEOWNERS check (`dev/codeowners/codeowners.go`) fails. Say which of the two files to change |
| Changelog | The newest version in `changelog.yml` is not the `version` of the root `manifest.yml` (host observation `changelog_version_mismatch`) | HIGH -- the package is built under the manifest's version, so the new entry is released under no version, or a version is released without its entry. Check after a merge from the base branch, which is how the two usually part |
| Manifest | Stream marked deprecated (title/description or `deprecated:` field) but left enabled by default — missing `enabled: false` (see `../../repo-conventions.md`, "Deprecating data streams and inputs") | MEDIUM |

## Rules with new-vs-existing severity adjustment

| Domain | Finding | New package | Existing package |
|--------|---------|------------|-----------------|
| Manifest | Policy template with a `cel` or `httpjson` input does not enable agentless (`deployment_modes.agentless.enabled: true` with `release`, `organization`, `division`, `team`) -- see `../../repo-conventions.md`, "Agentless → Elastic Managed" | MEDIUM | MEDIUM when the PR adds or changes the `cel`/`httpjson` input; otherwise LOW, reported once as a modernization suggestion |
| Changelog | An added changelog `link` is not this PR's pull request URL: a placeholder number (`1`, `9999`, `99999`, `12345`), a URL that is not `/pull/<n>` (an issue link counts), or another PR's number on a PR without the `changelog-link-check:skip` label -- see `../conflicts-core.md` | Placeholder: informational note only (first-version leniency). Non-PR URL or wrong PR: LOW | LOW, reported once (`check_changelog_entries.sh` also fails a wrong PR number pre-merge; do not escalate or repeat per line) |

## Version-related rules

Use these new/existing package adjustments for version-related findings.

| Rule | New package | Existing package |
|------|-----------|-----------------|
| `format_version` | A version that has the features the package uses, and not above what every Kibana line the constraint admits can read (table below). `"3.6.5"` with a floor of 9.4 or later is what a new package is created with; `"3.4.2"` with a floor that admits 8.19 is as valid. Neither pair is a finding, and do not suggest changing one into the other. HIGH when an admitted line cannot read it, or when a feature the package uses needs a higher version. Never a `-next` version. | Any version supporting all features used is acceptable. Only HIGH if features require a higher version than declared. |
| `conditions.kibana.version` | No fixed floor. A floor is not a finding because it is low, and `"^9.4.0"` is not a finding because a lower floor would do. HIGH when a Kibana line the constraint admits cannot provide something the package uses: its `format_version` (table below), an agent feature (CEL functions and config options: `../../version-check-procedure.md`), or a Kibana feature (Federated Identity needs `"^9.6.0"` plus `conditions.agent.version: "^9.4.0"`; dashboard settings: `../dashboard/rubric.md`) | Verify constraint supports all agent features used (CEL functions, config options). Only HIGH if features require a higher version. |

### The Kibana floor and the package spec

Kibana asks the package registry only for packages whose `format_version`
(major.minor) is at or below the newest spec it reads, so a package is never
offered to a Kibana line that cannot read its spec. A constraint that admits
such a line says more than is true.

| Kibana line | Newest spec it reads |
|---|---|
| 8.11 to 8.15 | 3.0 |
| 8.16 to 8.18, 9.0 | 3.3 |
| 8.19, 9.1 | 3.4 |
| 9.2, 9.3 | 3.5 |
| 9.4, 9.5 | 3.6 |
| 9.6 | 3.7 |

Source: `REGISTRY_SPEC_MAX_VERSION` in Kibana's Fleet plugin
([`server/config.ts` at v9.6.0](https://github.com/elastic/kibana/blob/7cd2c77d4e30b20bab895da66b523614d1df4931/x-pack/platform/plugins/shared/fleet/server/config.ts#L34),
read at each line's `.0` tag), applied by the registry in
[`HasCompatibleSpec`](https://github.com/elastic/package-registry/blob/ad95796ece57967b0cd55475ae721f238eab5914/packages/package.go#L607-L632).
A line that the table does not have is unknown, not wrong.

| Finding | New package | Existing package |
|---|---|---|
| `format_version` is above the newest spec that an admitted Kibana line reads (for example `3.6.x` with `^8.19.0 \|\| ^9.1.0`) | HIGH: the package does not exist for that line | Raise it only when the pull request itself changes `format_version` or the Kibana constraint, or adds the feature that needs the newer version. MEDIUM: that line stays on the last version it could read, and the constraint says more than is true. An old mismatch that the pull request does not touch is not a finding |

A host may supply this as a `kibana_floor_spec` observation in
`context/diagnostics.json`. Confirm both values in the root `manifest.yml`
before reporting. The fix is one of two: lower `format_version` to what the
floor reads, when the package uses nothing newer, or raise the floor to the
first line that reads the spec.

For ECS build pins and pipeline version agreement, read
[the fields rubric](../fields/rubric.md#version-related-rules).

## Documentation

Read setup text as a user who follows it step by step. A step that cannot
work as written is a finding, whatever else the README says.

| Finding | Severity |
|---------|----------|
| Setup text that tells the user to send OTLP data to Elastic's managed OTLP endpoint and sets the endpoint without the credential. The endpoint needs both `OTEL_EXPORTER_OTLP_ENDPOINT` and `OTEL_EXPORTER_OTLP_HEADERS="Authorization=ApiKey <key>"` (in a collector's exporter, the `Authorization: "ApiKey <key>"` header); with the endpoint alone every export is refused as unauthenticated. Check each signal the text enables: logs, metrics and traces use the same header | MEDIUM |

Source: [Managed OTLP endpoint](https://github.com/elastic/docs-content/blob/main/reference/managed-inputs/managed-otlp-endpoint.md).

## Release context

Internal metadata-only changes, such as `owner.github` or CODEOWNERS entries, do
not require a package version bump or changelog entry. Judge changelog entry types
only when the diff shows an observable compatibility or behavior change; editorial
bugfix/enhancement reclassification is not a finding. Apply the shared conflict
resolution for first-version placeholders and checks already performed by CI.

Two exceptions:

- **The type contradicts the version bump.** The bump rules are patch for bug
  fixes, minor for new content, major for breaking changes
  (`package-spec/SKILL.md`, "Version bump rules"). An `enhancement` entry in a
  patch bump, a minor bump whose entries are all `bugfix`, or a
  `breaking-change` entry without a major bump in a package at 1.0.0 or later
  is LOW: one of the two is wrong, and the diff says which. A host may supply
  this as a `changelog_type_bump` observation in `context/diagnostics.json`.
  A major bump with no `breaking-change` entry is not a finding (a package
  goes to 1.0.0 with an `enhancement`), and neither is a pre-release version.
- **`deployment_modes.agentless.organization`, `division` and `team` are not
  internal metadata.** Fleet reads them from the installed package to tag an
  agentless deployment
  ([`getAgentlessGlobalDataTags`](https://github.com/elastic/kibana/blob/b2e39752e03b56f48f51943214475ddba1f8e974/x-pack/platform/plugins/shared/fleet/common/services/agentless_policy_helper.ts#L187)),
  so a change to one of them reaches users only with a release. A pull request
  that changes them with no version bump and changelog entry is LOW.

## Additional review exceptions

- The link of a changelog entry that the diff only moves (the same entry
  removed in one place and added in another, as a merge from the base branch
  or a reordering does). It keeps the link of the pull request that wrote it.
  Judge the links of new entries only.

- A missing version bump or changelog entry on a PR whose package changes are
  internal metadata only (e.g. `owner.github`, CODEOWNERS entries). Such
  housekeeping does not require a release; absence of a bump is not a finding
  for these diffs. The agentless `organization`, `division` and `team` values
  are not of this kind (see "Release context").
