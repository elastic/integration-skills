---
name: generate-documentation
description: "Use when writing, regenerating, or editing the README of an Elastic integration package (_dev/build/docs/README.md): docs for a new package or a newly added data stream, template compliance, or targeted changes such as troubleshooting, setup steps, or compatible versions. Uses the existing README or a research-integration brief as the vendor source and checks it with a bundled static validator and a rule-by-rule review. Not for rendering docs/README.md (elastic-package build)."
license: Apache-2.0
compatibility: "Requires Python 3.9+ (standard library only) for scripts/validate_readme.py."
metadata:
  author: elastic
  version: "0.1"
---

# generate-documentation

Generate or modify the documentation of an Elastic integration package,
following the standard README template. The skill uses the package
files, the references and scripts bundled in this directory, and one
source of vendor knowledge: the existing README when you update a
package, or the research brief written by `research-integration` when
you document a new one. It needs no LLM provider configuration and no
other tooling to generate or validate the document.

## When to use

Use this skill when tasks include:
- writing the README for a new integration package
- regenerating an existing README so it follows the current template
- making a targeted change to an existing README ("add a troubleshooting
  entry for X", "update the compatible versions")
- checking that a README follows the template structure

## When not to use

Do not use this skill as the primary guide for:
- rendering `docs/README.md` from the template (`elastic-package build`,
  see `elastic-package-cli`)
- researching a vendor product from scratch (`research-integration`);
  this skill consumes the research brief, it does not produce one
- reviewing package quality beyond documentation (`review-integration`)
- `changelog.yml` entries and version bumps (`package-spec`)
- input packages and content packages; the template and the validator
  assume an integration package with `data_stream/` directories

## Inputs

| Input | Default | Notes |
|---|---|---|
| Package root | Nearest parent directory with a `manifest.yml` | The directory that contains `manifest.yml` and `_dev/` |
| Mode | `rewrite` | `rewrite` regenerates the whole document. `modify` applies a targeted change. |
| Modification request | none | Required for `modify`. If the user describes a specific change, the mode is `modify`. |
| Doc file | `README.md` | A filename in `_dev/build/docs/`. Must end in `.md` and contain no path; the validator rejects anything else. |
| Research brief | none | Path to the `research-brief.md` written by `research-integration`, normally `research_results/<product_slug>/research-brief.md`. Expected for a new integration. |

If no research brief was given, look for one at
`research_results/<product_slug>/research-brief.md` under the repository
root before you conclude there is none. You cannot run
`research-integration` yourself; if there is no brief, step 2 says when
to offer it to the user.

If `_dev/build/docs/` has more than one `.md` file and the user did not
name one, use `README.md` and say which other files you skipped.

## References

Paths are relative to the directory that contains this `SKILL.md`.

| File | Purpose |
|---|---|
| `references/package-docs-readme.md.tmpl` | The README template. Source of truth for section structure. |
| `references/section-instructions.md` | What each section must contain and which research brief sections feed it. |
| `references/style-rules.md` | Formatting rules. |
| `references/language-preferences.md` | Wording: voice, American English, word choice, articles, punctuation, accessibility, inclusive language. Based on the Elastic Docs style guide. |
| `references/example-fortinet-fortigate.md` | A finished README. Use it for format and level of detail only. |
| `references/validation.md` | Every validation rule with its severity, and the review procedure for the rules the script can't check. |
| `scripts/validate_readme.py` | Static validator for the rules with a definite answer: structure, template functions against the package, links, and markup. |

The output is always `<package root>/_dev/build/docs/<doc file>`. Never
write to `<package root>/docs/`; that directory holds build output.

When sources disagree, follow them in this order: package files,
`references/section-instructions.md`, `references/style-rules.md` and
`references/language-preferences.md`, template comments, the example. The example shows depth and tone; it
never overrides a written rule.

## Workflow

### 1. Load the references

- **Rewrite mode:** read `references/package-docs-readme.md.tmpl`,
  `references/section-instructions.md`, `references/style-rules.md`, and
  `references/language-preferences.md` before writing anything. Read `references/example-fortinet-fortigate.md`
  once to calibrate format and depth.
- **Modify mode:** read `references/style-rules.md`,
  `references/language-preferences.md`, and the parts of the
  template and `references/section-instructions.md` for the sections you
  change. Skip the example.

The example shows how to write, not what to write. Never copy its
content; none of it applies to another integration.

How to read the template:

- `{{/* ... */}}` blocks are instructions to you. Do not copy them, with
  two exceptions: the Elastic Managed block (copy it verbatim when
  agentless is enabled) and the commented `{{ fields "..." }}` and
  `{{ event "..." }}` calls (write them uncommented, in the shape from
  section 7 of `references/section-instructions.md`).
- The prose under `### Data streams` that explains the template functions
  ("For each data_stream_name...", "uncomment and use") is instructions.
  Do not copy it.
- `...`, `* ...`, and `{placeholder}` text are slots to fill.
- `{[.Manifest.Title]}` means the `title` from the package `manifest.yml`.
- `{{ inputDocs }}`, `{{ fields "x" }}`, `{{ event "x" }}`, `{{ ilm }}`,
  and `{{ transform }}` are build-time functions. Write them literally.
- Drop the `{{- generatedHeader }}` line. The document starts with the H1.
- Keep the standard wording that `references/section-instructions.md`
  names: the Agent-based deployment first paragraph, the Troubleshooting
  first sentence, and the Performance and scaling sentence.

### 2. Build the package context

Read the package once, up front, and keep the facts for all sections.
Do not re-read files per section.

| Fact | Where |
|---|---|
| Name, title, description, version, type, categories | `manifest.yml` |
| Stack version constraint | `manifest.yml` → `conditions.kibana.version` |
| Inputs per policy template, with their `vars` | `manifest.yml` → `policy_templates[].inputs[]` |
| Agentless enabled | `manifest.yml` → `policy_templates[].deployment_modes.agentless.enabled` |
| Data stream names | Directory names under `data_stream/` |
| Data stream type, title, dataset, `vars` | `data_stream/<name>/manifest.yml` |
| Sample event present | `data_stream/<name>/sample_event.json` exists |
| What the data looks like | `data_stream/<name>/fields/*.yml`, and the sample event |
| Dashboards | `kibana/dashboard/` |
| Existing documentation | `_dev/build/docs/<doc file>` |
| Research brief | The research brief input, if there is one |

Vendor-specific content (compatibility, prerequisites, vendor setup
steps, validation, troubleshooting, and links) comes from one of two
sources, depending on the package:

- **Existing package.** The existing README is the vendor knowledge
  source. A scaffolded README that still holds only the template
  placeholders does not count as existing documentation.
- **New integration.** The research brief is the vendor knowledge
  source. Read the brief itself; open its companion files under
  `references/` only when a section needs detail the brief points to.

When both exist and disagree on a vendor fact, prefer the research
brief. The package files win over both for anything the package defines:
configuration options, labels, defaults, inputs, and dataset names. The
brief describes the planned integration, so its configuration plan and
data stream list can differ from what was built.

If there is no research brief, decide whether one would help before you
write anything. It helps when any of these is true:

- the package has no existing README with real content;
- in rewrite mode, the existing README lacks vendor setup steps or the
  supported vendor versions;
- in modify mode, the requested change needs vendor facts the existing
  README does not have.

If a brief would help and a user can answer, ask once, with two choices:

- **Run research first.** The user runs `/research-integration <product>`,
  then runs this skill again with the brief. The result is thorough, but
  research uses many more tokens. Stop here if the user picks this.
- **Continue without research.** Use only the package files and the
  existing README. Nothing is looked up elsewhere, so vendor facts they
  do not contain become `INFORMATION NOT AVAILABLE` placeholders.

If no user can answer (a subagent or an automated run), do not ask:
continue without research, and say in your report which vendor sections
hold placeholders and that `research-integration` can supply them.

For a large `fields.yml`, do not read the whole file. The README lists
fields through `{{ fields }}`, so you only need the field groups to
describe what the data stream contains.

### 3a. Rewrite mode

Generate the document one `##` section at a time, in template order:

1. Overview
2. What data does this integration collect?
3. What do I need to use this integration?
4. How do I deploy this integration?
5. Troubleshooting
6. Performance and scaling
7. Reference

For each section:

1. Take the section and its subsections from the template.
2. Apply that section's requirements from
   `references/section-instructions.md`.
3. If there is a research brief, pull the brief sections listed for it.
4. Reuse the existing README's text for the section unless it contradicts
   the package files, the research brief, the section instructions, or
   the style rules. Where it does, edit it minimally rather than
   rewriting the section.
5. Write the complete section, including every subsection the template
   shows. Do not create `###` subsections the template and the section
   instructions do not call for, other than the prerequisite categories
   in section 3.

Follow `references/style-rules.md` and `references/language-preferences.md`
in every section, including the rule against inventing facts and the
missing-information placeholder.

### 3b. Modify mode

1. Read the existing document. If it does not exist, switch to rewrite
   mode and say so.
2. Decide the scope of the request:
   - **Specific**: the request clearly targets one to three sections, by
     name or by content ("update compatible versions" targets Overview).
   - **Global**: it affects the whole document: style changes throughout,
     applying the current template, adding or removing sections.
   - **Add or remove a data stream** is specific. It covers What data
     does this integration collect?, Set up steps in Kibana and
     Validation under How do I deploy this integration?, and Data
     streams under Reference. Also update How it works and the
     prerequisites if the data stream uses a new input type.
   - If the request is too vague to act on ("make it better"), ask the
     user what they want changed. If you cannot ask, treat it as global.
3. For a specific scope, rewrite only the affected `##` sections. Leave
   every other section byte-for-byte unchanged.
4. For a global scope, revise every section against the request.
5. In both cases, preserve content the request does not touch, keep each
   section header and level, and apply the style rules to the text you
   write.

Read package files, and the research brief if one was given, only as far
as the change needs.

### 4. Assemble and normalize

Put the sections together in template order. Step 5 checks the result
against `references/validation.md`.

In modify mode with a specific scope, apply the rules only to the
sections you changed, and report any violation you see elsewhere instead
of fixing it.

### 5. Write and validate

Write the document to `<package root>/_dev/build/docs/<doc file>`, then
validate it with both checks, in this order. Validation is not optional:
run both checks after every generation, in rewrite and modify mode.

1. **Script.** Run the static validator:

   ```bash
   python3 scripts/validate_readme.py <package root> [doc file]
   ```

   Run it with the path relative to this skill's directory, or give the
   full path. It prints one finding per line with a severity and a rule
   ID, only reports (it never changes the document), and exits with:

   | Exit code | Meaning |
   |---|---|
   | `0` | No critical or major findings |
   | `1` | At least one critical or major finding |
   | `2` | Usage error, or the package or document was not found |

   Fix every `CRITICAL` and `MAJOR` finding, and `MINOR` findings where
   the fix is unambiguous. Add `--format json` for machine-readable
   output.

2. **Review.** Read `references/validation.md` and follow its review
   procedure: check the document against each review rule, and fix every
   `CRITICAL` and `MAJOR` finding.

Every change to the document starts validation over, whatever made it: a
review fix, a one-line edit, or a `sed` command. Run the script on the
whole document again, then review the sections you changed. The document
is done only when the last two things that happened to it were a script
run and a review, in that order, and neither found a `CRITICAL` or
`MAJOR` issue. Stop after three rounds; if findings remain, leave the
document as it is and report them rather than looping.

When a fix needs a fact you don't have, or a judgment only the user can
make (for example, a vendor term that breaks a wording rule), ask the user
as `references/validation.md` describes rather than guessing. If no user
can answer, list the open questions in your report.

Do not edit the script or the template to make a finding go away.

### 6. Report

Tell the user:

- the file you wrote and the mode you used
- the summary line of the final validator run, which must come after
  your last change to the document, and any script findings left open
- review findings left open, with their rule IDs, and any URLs you could
  not check
- questions you asked the user and their answers, or open questions if
  no user could answer
- how many `INFORMATION NOT AVAILABLE` placeholders remain, and in which
  sections (the validator's last `MINOR` finding lists them)
- which vendor knowledge source you used: the research brief (with its
  path), the existing README, both, or neither
- that `elastic-package build` renders the template into `docs/README.md`

