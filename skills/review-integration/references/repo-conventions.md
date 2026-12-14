# elastic/integrations repo conventions

**Verified as of: 2026-08-12** (elastic/integrations main, ~525 commits surveyed
2026-06-01 → 2026-08-12). These conventions are born in the repo's CI and
automation and change faster than skill files — when this date is stale,
re-verify against the cited specs/PRs before flagging. The repo's own
`docs/extend/` lags these conventions; cite the spec or PR, not repo docs.

This file is always loaded. Each section states what a reviewer should START
flagging and STOP flagging.

## `group:` manifest field (marketplace grouping)

Package-spec **3.6.6** (elastic/package-spec#1213) added an optional top-level
`group:` field to integration, input, and content package manifests, placed
immediately after `type:`. elastic/integrations is rolling it out per
technology family (mysql, nginx, kafka, redis, prometheus, apache, iis,
docker; tracking: elastic/ingest-dev#8085). Pattern: **patch** bump +
changelog entry `Add group field to package manifest.` (enhancement).

- FLAG: sibling packages of one technology (base + `_otel` + `_input_otel` +
  content pack) with inconsistent `group` values; a `group` addition missing
  its patch bump/changelog entry.
- DO NOT FLAG: a missing `format_version` bump for it (not required — packages
  on 3.0.2 carry `group:` today); absence of `group` on packages outside a
  multi-package family.

## Agentless → "Elastic Managed" + mandatory `release` field

- All user-facing text renamed Agentless → **Elastic Managed**
  (elastic/integrations#19756, #20084). FLAG remaining "Agentless" wording in
  NEW or CHANGED READMEs, titles, and descriptions.
- `deployment_modes.agentless.release: beta|ga` (spec 3.6.3,
  elastic/package-spec#1130) is now set on all agentless-enabled packages
  (#18552 baseline; #20421/#20463 GA'd security/SSI families). FLAG a
  new/changed agentless block that omits `release`. The block also carries
  `organization`/`division`/`team`.
- FLAG (MEDIUM): `release: ga` in a PR that adds agentless support, to a new
  or an existing package. New agentless support always ships as `beta`;
  `ga` is set only after the integration passes the Agentless ORR, in a
  separate change. DO NOT FLAG an existing `ga` value the PR leaves
  unchanged, or a PR whose only purpose is the post-ORR `beta` → `ga` move.
- The agentless-enabled condition (`deployment_modes.agentless.enabled: true`)
  plus a Kibana constraint that admits a release without elastic/kibana#230479
  (below 8.18.5, 8.19.0–8.19.1, 9.0.0–9.0.4, 9.1.0–9.1.1) is what gates the
  `remove_agentless_tags` check on `cel` and `httpjson` streams — see
  `checklists/pipeline-review-checklist.md`. Fleet stopped injecting
  `organization`/`division`/`team` in those fixed releases, so a package
  whose constraint admits only fixed releases (`^9.4.0`, or
  `^8.19.2 || ^9.4.0`) does not need it. DO NOT FLAG its absence there, or
  its presence on existing packages.
- DO NOT FLAG: agentless blocks on OS/endpoint packages that read host
  kernels/event logs/files/NICs — those packages must NOT have agentless at
  all; flag the block's presence instead.
- FLAG (MEDIUM): a `cel` or `httpjson` input added or changed by the PR in a
  policy template without `deployment_modes.agentless.enabled: true`, or an
  agentless-enabled package README without the Elastic Managed subsection.
  API inputs run agentless by default (rule and block in
  `package-spec/references/manifest-rules.md`, "Agentless (Elastic Managed)
  deployment for API inputs"). Precedent: Netskope REST API v2 support
  (#21358) shipped without it. On an existing package where the PR does not
  touch those inputs, report it once as a LOW modernization suggestion.
- DO NOT FLAG: inputs in an agentless policy template that lack
  `deployment_modes: ["default"]` when their type is on Fleet's
  `AGENTLESS_DISABLED_INPUTS` list (`aws-s3`, `gcs`, `azure-blob-storage`,
  `azure-eventhub`, `gcp-pubsub`, `tcp`, `udp`, `http_endpoint`,
  `filestream`, `logfile`, `winlog`, `o365audit`, `streaming`; source:
  elastic/kibana `x-pack/platform/plugins/shared/fleet/common/constants/agentless.ts`).
  Fleet hides them in agentless mode on its own. Also do not demand agentless
  for inputs other than `cel`/`httpjson`; AWS, Azure metrics, cloudbeat and
  entity-analytics packages follow their own guidance.

## `owner.type: elastic` reversal

elastic/integrations#20381 (2026-07-28) moved 14 security packages from
`partner`/`community` to `elastic`, explicitly reversing the 2023 policy, each
with a **minor** bump ("owner type is part of published package metadata").

- FLAG: `community`/`partner` owner.type on a package whose `owner.github` is
  an Elastic team; an `owner.type` change shipped as a patch (it needs minor).
- DO NOT FLAG: a pure `owner.github` change with no bump — internal metadata
  needs none.

## CODEOWNERS coverage

*(Verified 2026-08-27 against elastic/integrations@b416b9f6be, later than the
file header's date above.)*

`dev/codeowners` (run by `mage check`, which Buildkite runs on every PR via the
`check` step) requires, for every package, a resolvable `.github/CODEOWNERS`
entry **and** that it name the same team as the manifest's `owner.github`.
Resolution walks up parent directories, and `.github/CODEOWNERS` carries
`/packages/ @elastic/integrations-triaging` as a repo-wide default
(elastic/integrations#13545, merged 2025-04-15), so a package with no explicit
line still resolves — but to the triaging team, which means the check passes
only if its `owner.github` is `elastic/integrations-triaging`.

- FLAG: `owner.github` names a team that is not on the resolved CODEOWNERS line
  for the package path — this fails CI with `owner "..." defined in
  "packages/<name>/manifest.yml" is not in ".github/CODEOWNERS"`. `checkManifest`
  runs on every package on every PR, so this covers a new package with no
  explicit line (it resolves to the triaging default, so any other `owner.github`
  fails) and an existing-package `owner.github` reassignment that does not update
  CODEOWNERS.
- FLAG: a package where *some* but not all data streams have explicit
  `/packages/<name>/data_stream/<ds>` entries — `checkDataStreams` rejects
  partial per-data-stream ownership ("shares ownership across data streams but
  these ones lack owners"). All or none.
- FLAG (independently of the above): an explicit **data stream** entry listing
  more than one owner — `checkDataStreams` rejects it whether ownership is split
  or complete. This restriction is scoped to `data_stream` lines only.
- DO NOT FLAG: a **package-level** line naming several teams
  (`/packages/<name> @elastic/team-a @elastic/team-b`) — valid and common (207
  such lines at the verified commit, none of them for data streams).
  `checkManifest` matches `owner.github` against *any* owner on the resolved
  line, so it only has to appear among them.
- DO NOT FLAG as a CI failure: a new package with no explicit CODEOWNERS line
  whose `owner.github` is `elastic/integrations-triaging` — it resolves to the
  `/packages/` default and passes `mage check`. It is only right when the owner
  was explicitly left unsettled, so ask in the review whether an owning team is
  known.
- DO NOT FLAG: a missing version bump or changelog entry for a CODEOWNERS change
  (repo metadata — see `package-spec/SKILL.md`); the choice of owning team
  itself, which is the triaging team's call.

## Changelog-link CI + backport automation

Enforced by CI — calibrate, do not duplicate:

- `.buildkite/scripts/check_changelog_entries.sh`: every ADDED changelog
  `link:` must equal the current PR URL; `/issues/<n>` links are allowed
  (skipped); `REPLACE_ME` is reported as a failed auto-fix sentinel; the skip
  label is `changelog-link-check:skip`, applied by the changelog sync workflow
  to the `changelog: <pkg> <version> (backport sync from PR #N)` PRs it opens
  against main, whose entries legitimately link the backport PR.
- The review standard is stricter than that script on one point: a changelog
  `link:` must be a `/pull/<n>` URL. An `/issues/<n>` link is a LOW finding
  even though CI lets it through. The skip label exempts only the PR-number
  match; placeholder numbers and non-PR URLs are findings on every PR.
- Also enforced by CI, and not review findings: the newest `changelog.yml`
  version against the manifest's `version` (the package spec's version
  integrity check), `owner.github` against `.github/CODEOWNERS` (the
  repository's CODEOWNERS check), and the checksum of a `.link` file
  (`elastic-package check`). A host may report each as an observation; it is
  context, not a finding.
- Commenting `/sync-changelog` on a MERGED PR retries the changelog sync
  (#20578); sync branches `changelog/pr-<N>` are machine-owned.
- Backport checklist comments are auto-generated and auto-updated (#20605:
  "Backport a change when it fixes behavior a branch already has; leave new
  behavior on main"); `.backports.yml` is the branch inventory; cherry-pick,
  version bump, and PR creation are automated.

- FLAG: a backport PR that adds new behavior rather than a fix; manual edits
  to the auto-generated backport checklist.
- DO NOT FLAG / DO NOT ASK: authors to hand-create backport PRs or hand-sync
  changelogs (point at the checklist / `/sync-changelog`); bot-authored
  changelog-sync entries.

## Version-constraint hygiene

- Intermediate `kibana.version` ranges use **tilde**, caret only on the last:
  `'^8.19.7 || ~9.1.7 || ~9.2.1 || ^9.3.0'` (#19872). A caret on an
  intermediate range makes later ranges redundant — FLAG it.
- `kibana.version` constraint updates are NOT breaking changes (#19531
  removed them from the breaking-change detector) — never demand a
  breaking-change entry for one.

## Spec 3.6.x feature gates + category parity

- A package's `format_version` must be >= the version introducing any spec
  feature it uses: `var_groups`/named inputs/`sections`/`show_divider` >=
  3.6.1, `provider_permissions` >= 3.6.4, `group:` >= 3.6.6. Pipeline
  processor-tag and global-`on_failure` validations are BREAKING since 3.6.0.
- Agentless `release` is the exception: package-spec added it in 3.6.3, but
  no older spec version rejects it (about 150 packages declare it below
  3.6.3, most on 3.3.2) and Kibana reads it only from 9.5.0. DO NOT FLAG
  `release` on a lower `format_version`, and do not ask for a
  `format_version` or Kibana bump to add agentless.
- Data-stream manifest categories must match policy-template categories
  (semantic validation since 3.6.1; repo-wide sync #19911/#17523) — a
  category added to one side only is a finding.
- There is NO format_version normalization wave (values range 3.0.2 → 3.6.x;
  new packages land anywhere from 3.4.x to 3.6.x) — "could be newer" remains
  a non-finding. On an existing package a spec version is wrong only against
  the Kibana lines the package admits or the features it uses (structure rubric, "The Kibana floor
  and the package spec").

## Deprecating data streams and inputs

When a data stream, input, or policy template is deprecated in favour of a replacement, the deprecated stream must not remain the default collection path: set `enabled: false` on the deprecated stream in its data stream manifest (and on the deprecated input's streams in the root manifest where applicable) so new policies default to the replacement. Repo precedents: `o365/data_stream/audit/manifest.yml` (`o365audit` input, `enabled: false`) and `island_browser/data_stream/admin_actions/manifest.yml`. Titles/descriptions carry the `DEPRECATED -` prefix and point at the replacement. Packages on `format_version >= 3.6.0` should additionally use the formal `deprecated:` field with `replaced_by` and the `deprecation` changelog type (elastic/package-spec#1053); older packages rely on the title/description convention alone.

- FLAG: a stream newly marked deprecated (title/description or `deprecated:` field) whose manifest leaves the stream enabled by default (no `enabled: false`) — new policies would still collect via the deprecated path despite the migration guidance.
- FLAG: deprecation wording that does not name the replacement stream/input.
- DO NOT FLAG: absence of the formal `deprecated:` field on packages below `format_version` 3.6.0; pre-existing deprecated streams not touched by the PR.

## Bot-authored changes (non-findings)

Weekday-scheduled `requires:` dependency bumps in input-package consumers
(`requires-update.yml`), issue-template package-list updates, updatecli
snapshot bumps, renovate/dependabot bumps. Never ask a human to redo, justify,
or re-word these.

## Dashboards

YAML sources in `_dev/shared/kibana/*.yaml` compile to
`kibana/dashboard/*.json` and both must be committed in sync
(`validate-yaml-dashboards.yml`). Regeneration PRs are expected to touch only
`adHocDataViews`/`internalReferences`/layer `index`. Saved-object queries must
filter on `data_stream.dataset`, never `event.dataset`. ES|QL panels read
`logs-<pkg>.<dataset>-*` (never a fixed namespace), and all-ES|QL dashboards
keep a dashboard-level `data_stream.dataset` filter (required by the
package-spec `SVR00002` check for `lens` panels; `vis` panels pass the check
but still need the filter for scoping). Dashboard settings must not need a Kibana version above the
package's `conditions.kibana.version` floor. Full checks live in
`dashboard-review/SKILL.md`.

## Secrets

Credential-shaped policy vars must carry `secret: true` (recent sweeps mask
even indirect values like policy-variable AWS key ids, #20615). CEL programs
can use `secret_state` for encrypted credential state from beats
v8.19.14 / v9.2.8 / v9.3.3 / v9.4.0 (#18834, beats#49207); templating Fleet
`secret: true` vars into it needs the string-unpack fix, v8.19.16 / v9.3.5 /
v9.4.2, never on 9.2.x (beats#50508). Preferred for new packages whose stack
floor allows it, not a finding for existing redact-based ones. See
`checklists/pipeline-review-checklist.md` (security section) and
`checklists/cel-review-checklist.md`.
