# Style and formatting rules

Formatting rules. Apply them to every section you write.

Wording rules (voice, spelling, word choice, accessibility, inclusive
language) are in `references/language-preferences.md`.

## Lists

Every list must have an introductory sentence ending with a colon.

Wrong:

```markdown
- Item one
- Item two
```

Right:

```markdown
This integration supports the following:
- Item one
- Item two
```

- In lists, do not use bold for conceptual emphasis. List items are plain
  text. This includes setting names: write
  `- Listen Port: the TCP port to listen on`, not `- **Listen Port**: ...`.
- Never bold numbered step titles: write `1. Verify agent status`, not
  `1. **Verify agent status**`.
- Use `- ` for bullets, including nested bullets, even where the template
  shows `* `.

## Monospace

Use backticks for:

- Code and commands: `vault audit enable`
- File paths: `/var/log/vault/`
- Configuration values: `true`, `8200`
- Data stream names: `audit`, `log`

## Headings

- Use sentence case for all headings: `### Vendor-specific issues`, not
  `### Vendor-Specific Issues`. Only the first word is capitalized, plus
  proper nouns and acronyms (TCP, UDP, API).
- Use the exact section and subsection titles from the template and
  `references/section-instructions.md`.
- Never use bold pseudo-headers (`**Network requirements**`). Use a real
  heading at the right level.

## UI elements

- Use bold only for UI elements the user navigates to or selects: menu
  paths, pages, buttons, and checkboxes. For example: "Navigate to
  **Settings** > **Logging**, then select **Apply**."
- Do not use backticks for UI elements. Backticks are for code, paths,
  values, and data stream names.
- Write UI labels exactly as the product shows them, even when a label
  contains a word this guide tells you to avoid. An input titled
  "Collect logs from Cisco ASA via TCP" in `manifest.yml` keeps "via".
  The word choice rules apply to your own prose, not to quoted labels.
- Take integration labels (input titles, setting titles) from the
  package manifests, not from the research brief or the existing README,
  which can differ from what the package defines.

## Links

- Anchor links (`[text](#section)`) and `docs-content://` links break when
  the docs are published. To refer to
  another section, name it without linking: "see the Reference section".
  Use full `https://www.elastic.co/docs/...` URLs.
- Copy URLs from the research brief or the existing README exactly. Do not
  modify, shorten, or invent URLs.

## Code blocks

- Specify the language after the opening fence (`bash`, `yaml`, `json`,
  `text`).
- Never put a shell comment (a line starting with `#`) outside a code
  block. It renders as an H1 heading.

## Missing information

Never invent facts, versions, steps, or URLs. If you cannot find the
information in the package, the research brief, or the existing README,
write this placeholder so a human can fill it in. Do not count it as a
violation of any other rule:

```markdown
<!-- INFORMATION NOT AVAILABLE - PLEASE UPDATE -->
```
