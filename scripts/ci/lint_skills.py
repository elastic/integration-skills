#!/usr/bin/env python3
"""Static checks for the skills in this repository.

This is a CI helper for the repository, not part of any skill. It uses
only the Python standard library, so it runs unchanged locally and in the
Buildkite image. Each finding is printed as <file>:<line>: <message>.

Checks:
  1. Every directory in skills/ has a SKILL.md whose frontmatter follows
     the Agent Skills specification (https://agentskills.io/specification):
     a name that matches the directory, and a description of 1-1024
     characters. By repository convention, each also has the license in
     EXPECTED_LICENSE.
  2. The skills listed in .claude-plugin/marketplace.json match the
     directories in skills/.
  3. Relative markdown links, and backticked paths into a references/,
     scripts/, checklists/ or assets/ directory, point at files that
     exist in the skill or in a skill named beside the path, except the
     paths listed in OUTPUT_PATHS below.
  4. Every `elastic-package` command written in a code span or a code
     block names a command and subcommand of the elastic-package CLI at
     the version pinned in elastic-package-version. The commands are read
     from that CLI's --help at run time; see elastic_package.py for how
     the CLI is found or downloaded.
  5. No SKILL.md is longer than 500 lines, the length the specification
     recommends. The descriptions of all skills together fit the 8,000
     characters that Claude Code reserves for the skill listing.
  6. Every tracked JSON file parses, and every shell script passes
     `bash -n`, and shellcheck when it is installed.

Usage:
  lint_skills.py   run the checks

The script checks the repository that contains it, and reads its data
files from the directory it lives in (scripts/ci/).

Exit codes:
  0  no errors
  1  at least one error
  2  the repository layout was not found, or a usage error
"""

import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

import elastic_package

INLINE_CODE_RE = re.compile(r"`[^`]*`")

CI_DIR = Path(__file__).resolve().parent
REPO = CI_DIR.parents[1]
SKILLS = REPO / "skills"
MARKETPLACE = REPO / ".claude-plugin" / "marketplace.json"
CLI_VERSION = CI_DIR / "elastic-package-version"

# Backticked paths that name files a skill writes at run time, not files in
# this repository, keyed by the file that mentions them. Keep this to text
# that is copied into the output as written; in instructions, give the full
# output path instead (for example `research_results/<product_slug>/...`).
OUTPUT_PATHS = {
    # The research brief template. The brief is written to
    # research_results/<product_slug>/, so these paths are relative to it.
    "skills/research-integration/references/research-output-template.md": {
        "references/market-coverage.md",
        "references/entity-coverage.md",
        "references/field-schema-analysis.md",
        "references/sample-events/",
    },
}

errors = []
warnings = []


def rel(path):
    try:
        return path.relative_to(REPO).as_posix()
    except ValueError:
        return path.as_posix()


def error(path, message, line=0):
    where = rel(path) + (":%d" % line if line else "")
    errors.append("%s: %s" % (where, message))


def read_lines(path):
    return path.read_text(encoding="utf-8").splitlines()


def parse_frontmatter(path, report=True):
    """Return the top-level frontmatter keys of a markdown file as a dict.

    Handles plain, quoted and block (| and >) scalars, which is all the
    specification's required fields need. Nested mappings are returned as
    an empty string for their key. Returns None when there is no valid
    frontmatter block.
    """
    lines = read_lines(path)
    if not lines or lines[0].strip() != "---":
        if report:
            error(path, "frontmatter must start on line 1 with ---", 1)
        return None
    end = next((i for i in range(1, len(lines)) if lines[i].strip() == "---"), None)
    if end is None:
        if report:
            error(path, "frontmatter is never closed with ---", 1)
        return None

    fields = {}
    i = 1
    while i < end:
        match = re.match(r"^([A-Za-z0-9_-]+):\s*(.*)$", lines[i])
        i += 1
        if not match:
            continue
        key, value = match.group(1), match.group(2).strip()
        if re.match(r"^[|>][+-]?$", value):
            block = []
            while i < end and (lines[i].startswith((" ", "\t")) or not lines[i].strip()):
                block.append(lines[i].strip())
                i += 1
            value = " ".join(part for part in block if part)
        elif len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        fields[key] = value
    return fields


# 1. Frontmatter


NAME_RE = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
NAME_MAX = 64
DESCRIPTION_MAX = 1024
# Repository convention, not part of the specification: every skill is
# published under the repository's license.
EXPECTED_LICENSE = "Apache-2.0"


def check_frontmatter(skill_dir):
    skill_md = skill_dir / "SKILL.md"
    if not skill_md.is_file():
        error(skill_dir, "no SKILL.md")
        return
    fields = parse_frontmatter(skill_md)
    if fields is None:
        return

    name = fields.get("name", "")
    if not name:
        error(skill_md, "frontmatter has no name", 1)
    else:
        if name != skill_dir.name:
            error(skill_md, "name '%s' does not match directory '%s'" % (name, skill_dir.name), 1)
        if len(name) > NAME_MAX or not NAME_RE.match(name):
            error(
                skill_md,
                "name '%s' must be 1-%d lowercase letters, digits and single hyphens"
                % (name, NAME_MAX),
                1,
            )

    description = fields.get("description", "")
    if not description:
        error(skill_md, "frontmatter has no description", 1)
    elif len(description) > DESCRIPTION_MAX:
        error(
            skill_md,
            "description is %d characters; the limit is %d" % (len(description), DESCRIPTION_MAX),
            1,
        )

    license_name = fields.get("license", "")
    if not license_name:
        error(skill_md, "frontmatter has no license; use '%s'" % EXPECTED_LICENSE, 1)
    elif license_name != EXPECTED_LICENSE:
        error(
            skill_md,
            "license is '%s'; this repository uses '%s'" % (license_name, EXPECTED_LICENSE),
            1,
        )


# 2. Marketplace listing


def check_marketplace(skill_dirs):
    if not MARKETPLACE.is_file():
        error(MARKETPLACE, "file not found")
        return
    try:
        data = json.loads(MARKETPLACE.read_text(encoding="utf-8"))
    except ValueError:
        return  # Reported by the JSON check.

    listed = set()
    for plugin in data.get("plugins", []):
        source = (REPO / plugin.get("source", "./")).resolve()
        for entry in plugin.get("skills", []):
            target = (source / entry).resolve()
            if not (target / "SKILL.md").is_file():
                error(MARKETPLACE, "lists '%s', which has no SKILL.md" % entry)
            listed.add(target)

    for skill_dir in skill_dirs:
        if skill_dir.resolve() not in listed:
            error(MARKETPLACE, "does not list skills/%s" % skill_dir.name)


# 3. References


# Directories a skill may bundle; backticked paths into them are checked.
BUNDLED_DIRS = ("references", "scripts", "checklists", "assets")
BACKTICK_PATH_RE = re.compile(r"`((?:%s)/[^`\s]+)`" % "|".join(BUNDLED_DIRS))
LINK_RE = re.compile(r"\[[^\]]*\]\(\s*<?([^)\s>]+)>?(?:\s+\"[^\"]*\")?\s*\)")
SCHEME_RE = re.compile(r"^[a-zA-Z][a-zA-Z0-9+.-]*:")
# Paths that are patterns or placeholders, not real files.
PLACEHOLDER_CHARS = set("*<>{}$[]")


def prose_paragraphs(path):
    """Yield paragraphs outside fenced code blocks as lists of (number, text).

    A paragraph is a run of consecutive non-blank lines.
    """
    in_fence = False
    paragraph = []
    for number, line in enumerate(read_lines(path), 1):
        is_fence = line.lstrip().startswith("```")
        if is_fence:
            in_fence = not in_fence
        if is_fence or in_fence or not line.strip():
            if paragraph:
                yield paragraph
                paragraph = []
            continue
        paragraph.append((number, line))
    if paragraph:
        yield paragraph


def check_bundled_paths(skill_dir, md, paragraph, skill_names):
    """Check backticked paths such as `references/foo.md`.

    Skills refer to each other's files as "the `other-skill` skill's
    `references/foo.md`". A path is therefore looked up in the skill that
    contains it and in every skill named in the same paragraph. When the
    paragraph names no skill, a file of that path in any skill is accepted.
    """
    text = " ".join(line for _, line in paragraph)
    mentioned = [
        name
        for name in re.findall(r"`([a-z0-9-]+)`", text)
        if name in skill_names and name != skill_dir.name
    ]
    candidates = [skill_dir.name] + (mentioned or sorted(skill_names))

    for number, line in paragraph:
        for path_text in BACKTICK_PATH_RE.findall(line):
            if PLACEHOLDER_CHARS & set(path_text):
                continue
            target = path_text.split("#", 1)[0].rstrip(".,:;)")
            if target in OUTPUT_PATHS.get(rel(md), ()):
                continue
            if any((SKILLS / name / target).exists() for name in candidates):
                continue
            where = (
                "skills/%s or the skills named beside it (%s)"
                % (skill_dir.name, ", ".join(mentioned))
                if mentioned
                else "any skill"
            )
            error(md, "`%s` does not exist in %s" % (path_text, where), number)


def check_links(md, number, line):
    """Check that relative markdown links resolve from the file's directory."""
    for target in LINK_RE.findall(INLINE_CODE_RE.sub("", line)):
        if SCHEME_RE.match(target) or target.startswith(("#", "/")):
            continue
        if PLACEHOLDER_CHARS & set(target):
            continue
        target_path = target.split("#", 1)[0].split("?", 1)[0]
        if target_path and not (md.parent / target_path).exists():
            error(md, "link target '%s' does not exist" % target, number)


def check_references(skill_dir, skill_names):
    for md in sorted(skill_dir.rglob("*.md")):
        for paragraph in prose_paragraphs(md):
            check_bundled_paths(skill_dir, md, paragraph, skill_names)
            for number, line in paragraph:
                check_links(md, number, line)


# 4. Commands


WORD_RE = re.compile(r"^[a-z][a-z0-9-]*$")
# Global flags of elastic-package that take a value.
VALUE_FLAGS = {"-C", "--change-directory"}


def load_commands():
    """Return {command: set of subcommands} from the pinned elastic-package.

    Returns {} after reporting an error when the CLI cannot be had.
    """
    try:
        binary = elastic_package.cli()
    except elastic_package.CLIError as exc:
        error(CLI_VERSION, "cannot get the pinned elastic-package: %s" % exc)
        return {}
    commands = elastic_package.commands(binary)
    if not commands:
        error(CLI_VERSION, "%s --help lists no commands" % binary)
    return commands


def code_fragments(path):
    """Yield (line number, text) for fenced code lines and inline code spans."""
    in_fence = False
    for number, line in enumerate(read_lines(path), 1):
        if line.lstrip().startswith("```"):
            in_fence = not in_fence
            continue
        if in_fence:
            # A shell comment is prose, not a command.
            yield number, re.sub(r"(^|\s)#.*$", "", line)
        else:
            for span in INLINE_CODE_RE.findall(line):
                yield number, span.strip("`")


def command_words(argument_text):
    """Return up to two command words that follow `elastic-package`."""
    words = []
    tokens = argument_text.split()
    i = 0
    while i < len(tokens) and len(words) < 2:
        token = tokens[i]
        if token in VALUE_FLAGS:
            i += 2
            continue
        if token.startswith("-") and not words:
            i += 1
            continue
        if not WORD_RE.match(token):
            break
        words.append(token)
        i += 1
    return words


def check_commands(skill_dir, commands):
    """Check the command and subcommand after each `elastic-package`."""
    for md in sorted(skill_dir.rglob("*.md")):
        for number, text in code_fragments(md):
            for match in re.finditer(r"(?<![\w/.-])elastic-package\s+([^|;&`\n]*)", text):
                words = command_words(match.group(1))
                if not words:
                    continue
                command = words[0]
                if command not in commands:
                    error(md, "`elastic-package %s` is not a command" % command, number)
                elif len(words) == 2 and commands[command] and words[1] not in commands[command]:
                    error(
                        md,
                        "`elastic-package %s %s` is not a subcommand (%s)"
                        % (command, words[1], ", ".join(sorted(commands[command]))),
                        number,
                    )


# 5. Size


# The specification recommends keeping SKILL.md under 500 lines.
SKILL_MD_MAX_LINES = 500
# Claude Code shortens descriptions when the listing of all skills is
# larger than its budget; 8,000 characters is the smallest budget it uses.
DESCRIPTIONS_MAX = 8000


def check_size(skill_dir):
    skill_md = skill_dir / "SKILL.md"
    if not skill_md.is_file():
        return
    lines = len(read_lines(skill_md))
    if lines > SKILL_MD_MAX_LINES:
        error(
            skill_md,
            "%d lines; the limit is %d. Move detail into references/"
            % (lines, SKILL_MD_MAX_LINES),
            SKILL_MD_MAX_LINES + 1,
        )


def check_descriptions_total(skill_dirs):
    total = 0
    for skill_dir in skill_dirs:
        skill_md = skill_dir / "SKILL.md"
        if skill_md.is_file():
            fields = parse_frontmatter(skill_md, report=False) or {}
            total += len(fields.get("description", ""))
    if total > DESCRIPTIONS_MAX:
        error(
            SKILLS,
            "the descriptions total %d characters; the limit is %d" % (total, DESCRIPTIONS_MAX),
        )


# 6. File validity


def tracked_files(*patterns):
    """Files matching the glob patterns, tracked or untracked but not ignored.

    Falls back to walking the tree when git cannot list the files.
    """
    result = subprocess.run(
        ["git", "-C", str(REPO), "ls-files", "--cached", "--others", "--exclude-standard", "--"]
        + list(patterns),
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode != 0:
        skip = {".git", "node_modules", ".venv"}
        return sorted(
            p
            for pattern in patterns
            for p in REPO.rglob(pattern)
            if p.is_file() and not skip & set(p.relative_to(REPO).parts)
        )
    return [REPO / line for line in result.stdout.splitlines() if (REPO / line).is_file()]


def check_json():
    for path in tracked_files("*.json"):
        try:
            json.loads(path.read_text(encoding="utf-8"))
        except ValueError as exc:
            line = getattr(exc, "lineno", 0)
            error(path, "invalid JSON: %s" % getattr(exc, "msg", exc), line)


def check_shell():
    scripts = tracked_files("*.sh")
    for path in scripts:
        result = subprocess.run(
            ["bash", "-n", str(path)], capture_output=True, text=True, check=False
        )
        if result.returncode != 0:
            # bash reports "<path>: line N: message".
            for message in result.stderr.strip().splitlines():
                match = re.search(r": line (\d+): (.*)$", message)
                if match:
                    error(path, "bash -n: %s" % match.group(2), int(match.group(1)))
                else:
                    error(path, "bash -n: %s" % message)

    if not scripts:
        return
    if shutil.which("shellcheck") is None:
        warnings.append("shellcheck is not installed; skipped (bash -n still ran)")
        return
    result = subprocess.run(
        ["shellcheck", "--severity=warning", "--format=gcc"] + [str(p) for p in scripts],
        capture_output=True,
        text=True,
        check=False,
    )
    # gcc format: <path>:<line>:<column>: <level>: <message>
    for message in result.stdout.splitlines():
        match = re.match(r"^(.*?):(\d+):\d+: \w+: (.*)$", message)
        if match:
            error(Path(match.group(1)), "shellcheck: %s" % match.group(3), int(match.group(2)))
        elif message.strip():
            errors.append("shellcheck: %s" % message)


def usage():
    print(__doc__.split("Usage:")[1].split("Exit codes:")[0].rstrip(), file=sys.stderr)
    return 2


def main(argv):
    if argv:
        return usage()
    if not SKILLS.is_dir():
        print("error: skills directory not found: %s" % SKILLS, file=sys.stderr)
        return 2

    skill_dirs = sorted(p for p in SKILLS.iterdir() if p.is_dir())
    skill_names = {p.name for p in skill_dirs}
    commands = load_commands()
    for skill_dir in skill_dirs:
        check_frontmatter(skill_dir)
        check_references(skill_dir, skill_names)
        check_size(skill_dir)
        if commands:
            check_commands(skill_dir, commands)
    check_descriptions_total(skill_dirs)
    check_marketplace(skill_dirs)
    check_json()
    check_shell()

    for message in warnings:
        print("warning: %s" % message)
    for message in errors:
        print("error: %s" % message)
    print(
        "Checked %d skills: %d error(s), %d warning(s)"
        % (len(skill_dirs), len(errors), len(warnings))
    )
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
