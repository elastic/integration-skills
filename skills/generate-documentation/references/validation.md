# Validation rules

Every rule the finished README must meet, with its severity and who checks
it:

- **Script** rules have a definite answer. `scripts/validate_readme.py`
  checks them and prints the rule ID with each finding.
- **Review** rules need judgment: wording in context, accuracy against the
  sources, completeness. You check them in the review step by reading the
  document against this list.

Severities:

| Severity | Meaning | What to do |
|---|---|---|
| `CRITICAL` | Breaks the build or the published page, or states something false | Fix before anything else |
| `MAJOR` | Breaks a template, package, or style rule | Fix |
| `MINOR` | Lowers quality | Fix when the fix is unambiguous; otherwise report it |

## Review procedure

Run this after the script reports no `CRITICAL` or `MAJOR` findings,
every time the document is generated or changed.

1. Read the whole document once for each group of review rules below:
   accuracy, content, format, and wording. In modify mode, review only
   the sections you changed and report violations elsewhere without
   fixing them.
2. Write each finding down as `[SEVERITY] line N: <rule ID>: <what is
   wrong>`.
3. Fix every `CRITICAL` and `MAJOR` finding, and each `MINOR` finding
   whose fix is unambiguous.
4. If you changed the document in any way, start again: run the script
   on the whole document, then review the sections you changed. Never
   finish on an edit; the last two steps are always a script run and a
   review, and the summary line you report comes from that last script
   run.
5. Stop when a script run and the review that follows it find no
   `CRITICAL` or `MAJOR` issues, or after three rounds. Report what is
   left.

Ask the user instead of guessing when:

- a fix needs a fact that is not in the package, the research brief, the
  existing README, or a source the user gave you (a version, a setup step,
  a URL);
- a rule conflicts with the vendor's own term or a UI label, and you can't
  tell which the reader needs;
- the fix would remove vendor content that the existing README had;
- a URL you need doesn't work and you have no replacement from a source.

Group the questions and ask them once, at the end of a round. If no user
can answer (for example, you are running as a subagent or in an automated
run), use the missing-information placeholder where a fact is missing,
leave the text as it is where a judgment is needed, and list each open
question in your report.

Text the wording rules skip: code blocks, inline code, URLs, bold UI
labels, text in double quotes, `title` values from the package manifests,
data stream names, and other `snake_case` identifiers. Write those exactly
as the product or package shows them.

## Script rules

| ID | Severity | Rule |
|---|---|---|
| `file.merge-conflict` | CRITICAL | No merge conflict markers |
| `file.work-marker` | MAJOR | No TODO, FIXME, TBD, or XXX |
| `file.newline` | MINOR | The file ends with exactly one newline |
| `structure.h1` | CRITICAL / MAJOR | Exactly one H1, and it is the first heading. A `#` line outside a code block is an H1 |
| `structure.title` | MAJOR | The H1 is `<manifest title> Integration for Elastic` |
| `structure.required-section` | CRITICAL | All seven template sections are present |
| `structure.duplicate-section` | CRITICAL | No section appears twice |
| `structure.unexpected-section` | MAJOR | No H2 sections other than the seven |
| `structure.section-order` | MAJOR | Sections follow the template order |
| `structure.section-title` | MINOR | Section titles match the template exactly |
| `structure.required-subsection` | MAJOR | Required subsections are present, including one `### Set up steps in <product>` |
| `structure.duplicate-subsection` | MAJOR | No subsection appears twice in one section |
| `structure.subsection-order` | MAJOR | Deploy subsections follow the template order |
| `structure.agentless` | MAJOR | `### Elastic Managed enabled integration` is present only when agentless is enabled, once, directly after `### Agent-based deployment`; no legacy `### Agentless deployment` |
| `structure.data-stream-headings` | MINOR | Each data stream has a `#### <name>` heading under `### Data streams`, with H5 `fields` and `sample event` headings |
| `structure.api-usage` | MINOR | `### API usage` is present exactly when the package has an API, cloud, or http_endpoint input |
| `structure.heading-levels` | MAJOR | Heading levels do not skip a level |
| `structure.heading-punctuation` | MINOR | Headings do not end with `.`, `:`, `;`, `,`, or `!` |
| `structure.empty-section` | MINOR | No heading without content before the next heading at the same or a higher level |
| `template.functions` | CRITICAL / MAJOR | `{{ inputDocs }}`, `{{ ilm }}`, `{{ transform }}`, and `{{ fields }}` for every data stream are present; `{{ event }}` and sample event headings exactly for data streams with a `sample_event.json`; no function names a data stream that does not exist |
| `template.placement` | MAJOR | Each template function is in its template position |
| `template.variable` | CRITICAL | No unresolved `{[ ... ]}` |
| `template.leftover` | MAJOR | No template comments, instruction text, or placeholder links left in |
| `template.standard-text` | MAJOR | The standard Agent-based deployment paragraph, Troubleshooting link, and Performance and scaling sentence are present |
| `template.package-placeholder` | MAJOR | No missing-information placeholder in a section the package files define |
| `template.placeholder-count` | MINOR | Counts the placeholders left for a human; report them |
| `package.dataset` | MAJOR | Every `data_stream.dataset` value exists in the package |
| `package.validation-dataset` | MAJOR | `### Validation` shows a `data_stream.dataset` filter |
| `package.validation-dashboards` | MINOR | `### Validation` mentions dashboards when the package ships them |
| `package.version` | MAJOR | A stated package version matches `manifest.yml` |
| `code.unclosed` | CRITICAL | Every code block is closed |
| `code.empty` | CRITICAL | No empty code blocks |
| `code.template-syntax` | MAJOR | No `{{` inside code blocks |
| `code.placeholder` | MAJOR | No placeholders inside code blocks |
| `code.language` | MINOR | Every code block names its language |
| `links.anchor` | CRITICAL | No anchor links (`[text](#section)`) |
| `links.docs-content` | CRITICAL | No `docs-content://` links |
| `links.malformed` | MAJOR | No space between `]` and `(` |
| `links.private-host` | MAJOR | No links to local or private addresses |
| `links.image-alt` | MAJOR | Every image has alt text |
| `links.text` | MAJOR / MINOR | Link text is not "here", "click here", "read more", or a raw URL |
| `format.list-intro` | MAJOR | Every list follows a sentence ending with a colon |
| `format.numbered-steps` | MINOR | Setup subsections use numbered steps |
| `format.blank-lines` | MINOR | One blank line after each heading, and never two in a row |
| `format.em-dash` | MAJOR | No em dashes in prose |
| `format.exclamation` | MAJOR | No exclamation points in prose |
| `format.ellipsis` | MAJOR | No ellipses in prose |

## Review rules

### Accuracy

| ID | Severity | Rule |
|---|---|---|
| `accuracy.no-invention` | CRITICAL | Every fact, version, step, and setting comes from the package, the research brief, the existing README, or a source the user gave you. Anything else is a missing-information placeholder |
| `accuracy.url-source` | CRITICAL | Every URL comes from one of those sources or the template, copied exactly |
| `accuracy.url-works` | MAJOR | Every URL you added or changed works. Open it with your web fetch tool if you have one; list any URL you could not check in the report |
| `accuracy.settings` | MAJOR | Every configuration option, default, and input you describe exists in a manifest, with that default |
| `accuracy.labels` | MAJOR | UI and setting labels match the manifest `title` exactly |
| `accuracy.fields` | MAJOR | Field names in the text exist in the package field files or in ECS |
| `accuracy.versions` | MAJOR | Stack and vendor versions follow `references/section-instructions.md`. The Stack versions cover exactly `conditions.kibana.version`: no version in a gap between its ranges reads as supported |
| `accuracy.vendor-product` | MINOR | `### Set up steps in <product>` names the vendor product, not the package title |

### Content

| ID | Severity | Rule |
|---|---|---|
| `content.sections` | MAJOR | Each section has what `references/section-instructions.md` asks for |
| `content.vendor-steps` | MAJOR | Vendor setup steps from the existing README or the brief are kept, not summarized away |
| `content.troubleshooting-inputs` | MINOR | Troubleshooting covers each input the package uses |
| `content.vendor-resources` | MINOR | `#### Vendor resources` holds only real vendor setup links; remove it if there are none |
| `content.why` | MINOR | A step whose reason is not obvious says why |
| `content.acronyms` | MINOR | Unfamiliar acronyms are spelled out on first use |

### Format

From `references/style-rules.md`:

| ID | Severity | Rule |
|---|---|---|
| `format.bold` | MAJOR | No bold pseudo-headers, and no bold on list items, setting names, or step titles. Bold is only for UI elements |
| `format.ui-backticks` | MINOR | UI elements are bold, not in backticks; code, paths, values, and data stream names are in backticks |
| `format.settings-list` | MINOR | Settings are described in a list, not a table |
| `format.bullets` | MINOR | Bullets use `- ` |
| `format.sentence-case` | MINOR | Headings use sentence case |
| `format.parallel-lists` | MINOR | List items do not mix verb phrases and noun phrases |

### Wording

From `references/language-preferences.md`. These apply to your own prose,
not to the skipped text listed above.

| ID | Severity | Rule |
|---|---|---|
| `wording.first-person` | MAJOR | No I, me, my, or mine; address the user as "you" |
| `wording.do-not-use` | MAJOR | None of the words under "Do not use" |
| `wording.wordy` | MAJOR | No wordy phrases from the table |
| `wording.latin` | MAJOR | No Latin terms from the table |
| `wording.versions` | MAJOR | "Later" and "earlier", not "higher", "newer", "lower", or "older" |
| `wording.device-verbs` | MAJOR | "Select", not "click" |
| `wording.american` | MAJOR | American spelling, except in vendor product and UI names |
| `wording.directional` | MAJOR | No screen positions ("on the left", "top-right corner") |
| `wording.placeholders` | MAJOR | No informal placeholders (`{...}`, `<your-...>`, `[placeholder]`); use real content or the missing-information placeholder |
| `wording.articles` | MAJOR | Articles before acronyms follow the sound: "an API", "a URL", "a SIEM" |
| `wording.inclusive` | MINOR | No terms from the inclusive language table, unless the term is the product's own technical name |
| `wording.vague` | MINOR | No vague phrases; state the fact instead |
| `wording.active-voice` | MINOR | Active voice, especially in steps |
| `wording.oxford-comma` | MINOR | Oxford comma in lists of three or more |
| `wording.abbreviation-plurals` | MINOR | No apostrophe in plural abbreviations ("APIs") |
| `wording.repeated-words` | MINOR | No accidentally repeated words |
