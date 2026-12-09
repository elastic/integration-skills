# Migration review checklist

For a change that replaces one input of a data stream with another (httpjson
with CEL, logfile with filestream, an agent input with an OTel receiver),
renames or moves a variable, or removes a stream template.

Every item asks the same question: **what happens to an installation that
already runs the old version?** A new installation tests none of it, and
neither does a system test that starts from an empty policy.

## What the package spec provides

- **Input migration.** `migrate_from: <previous input type>` on a policy
  template input (`policy_templates[].inputs[]`) or on a stream (`streams[]`)
  lets Fleet carry the policy configuration of the previous input over to the
  one that replaces it. It needs `format_version` 3.6.0 or later, so a Kibana
  floor of 9.4. The spec restricts it to "inputs that don't need agent's state
  persistence": what the agent stored for the old input (a cursor, a file
  offset) does not move.
- **Variable migration.** `migrate_from` on a variable, with `name`, `scope`
  (`input` or `stream`) or `stream`, carries the value of a variable that was
  renamed or moved. It needs `format_version` 3.7.0 or later, so a Kibana
  floor of 9.6.

Source: `spec/integration/manifest.spec.yml` and
`spec/integration/data_stream/manifest.spec.yml` in elastic/package-spec, at
[`045c3eeb`](https://github.com/elastic/package-spec/blob/045c3eebc7037c48fc97df2415fa4db83f3ee2bb/spec/integration/manifest.spec.yml#L778-L786).

Fleet carries values, variable by variable. Nothing carries behaviour: what
the old input did with a value is in its template and its code, and the
removed template is the only record of it. Read it from the base branch.

## Checklist

Each item has an id (`MIG-1`). Ids are stable: a new item takes the next free number wherever it is
placed, and the number of a removed item is not used again. A host may ask for the id of the rule
behind a finding.

### Variables

- [ ] MIG-1 Every variable of the old stream has a variable of the same name in the new one, or a variable-level `migrate_from`, or is documented as not migrated. Go through the old manifest's list one by one, the free-form variables included -- **HIGH** if a setting that a user configured stops applying without a word
- [ ] MIG-2 The new input accepts every value that the old one accepted for a carried variable. Find how the removed template and the old input clamped, defaulted and validated each value: a value that the old one adjusted and the new one rejects gives a migrated policy that does not start -- **HIGH**
- [ ] MIG-3 Every new variable has a default that is right for a migrated policy, which was saved before the variable existed -- **MEDIUM**

### What the old input did without being told

- [ ] MIG-4 Behaviour that was implicit in the old input is explicit in the new one. `httpjson` sets `Accept: application/json` on every request and `Content-Type: application/json` on a `POST` request that sets no `Content-Type` of its own ([`request.go` at v9.4.0](https://github.com/elastic/beats/blob/b988690b1bd5ae02f00c3facb413d4ee758563fe/x-pack/filebeat/input/httpjson/request.go#L482-L497)); a CEL program sends only the headers it sets -- **MEDIUM**; **HIGH** if the API refuses the request without them
- [ ] MIG-5 Pagination, the request window, retries and rate limiting give the same collection as before, or the changelog states the difference -- **MEDIUM**

### State and documents

- [ ] MIG-6 A claim that collection continues from the stored position after the upgrade is shown by an upgrade test (`../../integration-testing/references/script-testing.md`, "Upgrade test pattern"). Input migration does not move agent state -- **MEDIUM** if claimed and untested; **HIGH** if the claim is false
- [ ] MIG-7 The first run of the new input does not re-collect or skip what the old one last collected: compare the new stream's first request window and its `_id` (fingerprint) with the old stream's -- **MEDIUM**

### Release

- [ ] MIG-8 `format_version` and the Kibana floor allow the `migrate_from` form in use (see `../references/domains/structure/rubric.md`) -- **HIGH** if not
- [ ] MIG-9 The changelog and the README say which versions migrate on their own and what a user must do for the others -- **MEDIUM** when a manual step exists and is not stated
