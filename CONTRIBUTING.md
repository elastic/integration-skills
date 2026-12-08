# Contributing to Integration Skills

Thanks for your interest in improving Integration Skills. This repository contains agent workflows (skills) for building and maintaining Elastic integrations. Contributions are primarily documentation and workflow improvements — the skills themselves are markdown files with reference materials.

## Reporting bugs

If a skill produces wrong output, fails unexpectedly, or behaves inconsistently, [open a bug report](https://github.com/elastic/integration-skills/issues/new?template=bug_report.yml). The template will ask for the skill name, your agent environment, reproduction steps, and relevant output.

**Important:** Strip credentials, API keys, and any other sensitive data from logs and output before submitting.

## Suggesting improvements

Have an idea for a new skill, a better workflow, or an improvement to an existing skill? [Open a feature request](https://github.com/elastic/integration-skills/issues/new?template=feature_request.yml).

## Contributing changes

1. **Fork** the repository and create a branch from `main`.
2. Make your changes. Skills live under `skills/` — each skill has a `SKILL.md` and optionally a `references/` directory with supporting material.
3. Test your changes by loading the modified skill into your agent environment (Cursor, Claude Code, etc.) and verifying the workflow produces correct output.
4. Run `make check` before opening a pull request, and fix what it reports. CI runs the same checks on every pull request, and a failure blocks merge. See [Checks](#checks).
5. **Open a pull request** against `main` with a clear description of what changed and why.

### Checks

`make check` runs `make lint`. It needs `python3`, `bash`, `make`, and the Claude Code CLI (fetched with `npx` when it is not installed). It also needs network access the first time, to download the pinned `elastic-package` and, when it is not installed, the Claude Code CLI. No model or secrets are needed.

`make lint` prints each finding as `file:line: message`. It checks:

- **Frontmatter:** every directory in `skills/` has a `SKILL.md` whose `name` matches the directory and whose `description` follows the [Agent Skills specification](https://agentskills.io/specification) (at most 1,024 characters; all descriptions together at most 8,000).
- **License:** every `SKILL.md` needs `license: Apache-2.0`.
- **Marketplace listing:** `.claude-plugin/marketplace.json` lists every skill directory and nothing that does not exist.
- **References:** relative Markdown links, and backticked paths into `references/`, `scripts/`, `checklists/` or `assets/`, point at files that exist.
- **Commands:** every `elastic-package` command in a code span or code block is a command and subcommand of the `elastic-package` version pinned in `scripts/ci/elastic-package-version`. The lint reads them from that CLI's `--help`. It uses your installed `elastic-package` if it is exactly that version, and otherwise downloads the release from GitHub into `.cache/elastic-package/`. To move to a new release, change the version in that file.
- **Size:** no `SKILL.md` is longer than 500 lines. Move examples and detail into the skill's `references/` and point to them.
- **File validity:** JSON files parse, and shell scripts pass `bash -n` (and `shellcheck` when it is installed).

It then runs `claude plugin validate . --strict`.

A backticked path is looked up in the skill that contains it and in any skill named in the same paragraph, so refer to another skill's file as "the `other-skill` skill's `references/foo.md`". When a skill tells an agent to write a file, give the full output path (for example `research_results/<product_slug>/references/market-coverage.md`) so it is not mistaken for a file of the skill. A template of a generated file may use paths relative to its output; list those in `OUTPUT_PATHS` in `scripts/ci/lint_skills.py`.

### What makes a good contribution

- Fixes to incorrect or outdated guidance in skill files
- New reference material that improves skill output quality (processor patterns, field mapping examples, test fixtures)
- Improvements to skill workflows that make them more reliable across different LLMs
- New skills that address gaps in the integration development lifecycle
- Typo and clarity fixes

### Scope

This repository contains skills (structured markdown and reference docs), not application code. The core deliverable is the `skills/` directory. Each skill follows the [Agent Skills](https://agentskills.io/) open standard.

## Code of conduct

This project follows the [Elastic Community Code of Conduct](https://www.elastic.co/community/codeofconduct). By participating, you agree to uphold this code.
