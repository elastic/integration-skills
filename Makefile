# Checks for this repository. CI runs the same targets.
#
#   make check            all checks; currently the same as `make lint`
#   make lint             static checks on the skills and the plugin manifest
#
# `make lint` checks the elastic-package commands in the skills against the
# CLI version pinned in scripts/ci/elastic-package-version. It uses an
# installed elastic-package of that version, or downloads the release into
# .cache/elastic-package/.

# Use the installed Claude Code CLI, or fetch it with npx when it is absent.
CLAUDE ?= $(shell command -v claude >/dev/null 2>&1 && echo claude || echo "npx --yes @anthropic-ai/claude-code@latest")

.PHONY: check lint lint-skills validate-plugin

check: lint

lint: lint-skills validate-plugin

lint-skills:
	python3 scripts/ci/lint_skills.py

validate-plugin:
	$(CLAUDE) plugin validate . --strict
