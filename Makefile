# Checks for this repository. CI runs the same targets.
#
#   make check            all checks: lint and test
#   make lint             static checks on the skills and the plugin manifest
#   make test             unit tests for the usage telemetry hook (scripts/telemetry),
#                         and a check that every skill carries the current copy
#
# `make lint` checks the elastic-package commands in the skills against the
# CLI version pinned in scripts/ci/elastic_package.py. It downloads that
# release into .cache/elastic-package/ and reuses it on later runs.

# Claude Code is fetched with npx because CI has no installed claude.
# ~2.1.0 means the newest 2.1.x patch on every run (--prefer-online skips
# the npx cache); Renovate bumps the minor or major.
# renovate: datasource=npm depName=@anthropic-ai/claude-code
CLAUDE_CODE_VERSION ?= ~2.1.0
CLAUDE ?= npx --yes --prefer-online @anthropic-ai/claude-code@$(CLAUDE_CODE_VERSION)

.PHONY: check lint lint-skills validate-plugin test

check: lint test

lint: lint-skills validate-plugin

lint-skills:
	python3 scripts/ci/lint_skills.py

validate-plugin:
	@echo "--- Plugin manifest"
	$(CLAUDE) --version
	$(CLAUDE) plugin validate . --strict

test:
	python3 scripts/telemetry/sync.py --check
	python3 -m unittest discover -s scripts/telemetry
