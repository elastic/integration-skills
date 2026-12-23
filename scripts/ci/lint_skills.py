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
     the version pinned in elastic_package.py. The commands are read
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
from collections import Counter
from pathlib import Path

import elastic_package

CI_DIR = Path(__file__).resolve().parent
REPO = CI_DIR.parents[1]
SKILLS = REPO / "skills"
MARKETPLACE = REPO / ".claude-plugin" / "marketplace.json"
ELASTIC_PACKAGE_PY = CI_DIR / "elastic_package.py"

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
        "references/genai-coverage.md",
        "references/field-schema-analysis.md",
        "references/sample-events/",
    },
}

errors = []
warnings = []
# How much each check covered, for the line it prints in its log group.
counts = Counter()


def rel(path):
    try:
        return path.relative_to(REPO).as_posix()
    except ValueError:
        return path.as_posix()


def error(path, message, line=0):
    where = rel(path) + (f":{line}" if line else "")
    errors.append(f"{where}: {message}")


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
            error(skill_md, f"name '{name}' does not match directory '{skill_dir.name}'", 1)
        if len(name) > NAME_MAX or not NAME_RE.match(name):
            error(
                skill_md,
                f"name '{name}' must be 1-{NAME_MAX} lowercase letters, digits and single hyphens",
                1,
            )

    description = fields.get("description", "")
    if not description:
        error(skill_md, "frontmatter has no description", 1)
    elif len(description) > DESCRIPTION_MAX:
        message = f"description is {len(description)} characters; the limit is {DESCRIPTION_MAX}"
        error(skill_md, message, 1)

    license_name = fields.get("license", "")
    if not license_name:
        error(skill_md, f"frontmatter has no license; use '{EXPECTED_LICENSE}'", 1)
    elif license_name != EXPECTED_LICENSE:
        error(
            skill_md, f"license is '{license_name}'; this repository uses '{EXPECTED_LICENSE}'", 1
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
                error(MARKETPLACE, f"lists '{entry}', which has no SKILL.md")
            listed.add(target)

    for skill_dir in skill_dirs:
        if skill_dir.resolve() not in listed:
            error(MARKETPLACE, f"does not list skills/{skill_dir.name}")


# 3. References


# Directories a skill may bundle; backticked paths into them are checked.
BUNDLED_DIRS = ("references", "scripts", "checklists", "assets")
BUNDLED_PATH_RE = re.compile(rf"(?:{'|'.join(BUNDLED_DIRS)})/\S+")
LINK_RE = re.compile(r"\[[^\]]*\]\(\s*<?([^)\s>]+)>?(?:\s+\"[^\"]*\")?\s*\)")
SCHEME_RE = re.compile(r"^[a-zA-Z][a-zA-Z0-9+.-]*:")
# Paths that are patterns or placeholders, not real files.
PLACEHOLDER_CHARS = set("*<>{}$[]")


# An opening or closing code fence: indented at most 3 spaces, then 3 or more
# backticks or tildes, then an info string (only an opener may have one).
FENCE_RE = re.compile(r"^ {0,3}(`{3,}|~{3,})(.*)$")
# A backslash escape, or a run of backticks.
TICKS_RE = re.compile(r"\\[\s\S]|`+")
RUN_RE = re.compile(r"`+")


def markdown_blocks(path):
    """Yield (is_code, number, lines) for the fenced code and the prose of a file.

    `number` is the line number of lines[0]. Prose is split into paragraphs,
    runs of consecutive non-blank lines. A fence follows CommonMark: it ends
    at a line of the same character, at least as long and with no info
    string, or at the end of the file.
    """
    block, start, fence = [], 1, None

    def flush(is_code):
        if block:
            yield is_code, start, list(block)
            block.clear()

    for number, line in enumerate(read_lines(path), 1):
        match = FENCE_RE.match(line)
        if fence:
            if (
                match
                and match.group(1)[0] == fence[0]
                and len(match.group(1)) >= len(fence)
                and not match.group(2).strip()
            ):
                yield from flush(True)
                fence = None
            else:
                block.append(line)
        elif match and not (match.group(1)[0] == "`" and "`" in match.group(2)):
            yield from flush(False)
            fence, start = match.group(1), number + 1
        elif line.strip():
            if not block:
                start = number
            block.append(line)
        else:
            yield from flush(False)
    yield from flush(bool(fence))


def code_spans(text, number):
    """Find the code spans of a paragraph that starts on line `number`.

    Returns (spans, outside). spans is a list of (line, content). outside is
    the text with each span blanked out (newlines kept), so offsets in it are
    offsets in the paragraph. A run of N backticks closes at the next run of
    exactly N; one with no closer is literal text, as is an escaped backtick.
    """
    spans, outside, pos = [], list(text), 0
    while match := TICKS_RE.search(text, pos):
        pos = match.end()
        if match.group()[0] == "\\":
            continue
        size = len(match.group())
        closer = next((r for r in RUN_RE.finditer(text, pos) if len(r.group()) == size), None)
        if closer is None:
            continue
        content = text[pos : closer.start()].replace("\n", " ")
        if content.startswith(" ") and content.endswith(" ") and content.strip():
            content = content[1:-1]
        spans.append((number + text.count("\n", 0, match.start()), content))
        for i in range(match.start(), closer.end()):
            if text[i] != "\n":
                outside[i] = " "
        pos = closer.end()
    return spans, "".join(outside)


def check_bundled_paths(skill_dir, md, spans, skill_names):
    """Check backticked paths such as `references/foo.md`.

    Skills refer to each other's files as "the `other-skill` skill's
    `references/foo.md`". A path is therefore looked up in the skill that
    contains it and in every skill named in the same paragraph. When the
    paragraph names no skill, a file of that path in any skill is accepted.
    """
    mentioned = [
        content for _, content in spans if content in skill_names and content != skill_dir.name
    ]
    candidates = [skill_dir.name] + (mentioned or sorted(skill_names))

    for line, path_text in spans:
        if not BUNDLED_PATH_RE.fullmatch(path_text) or PLACEHOLDER_CHARS & set(path_text):
            continue
        counts["paths"] += 1
        target = path_text.split("#", 1)[0].rstrip(".,:;)")
        if target in OUTPUT_PATHS.get(rel(md), ()):
            continue
        if any((SKILLS / name / target).exists() for name in candidates):
            continue
        where = (
            f"skills/{skill_dir.name} or the skills named beside it ({', '.join(mentioned)})"
            if mentioned
            else "any skill"
        )
        error(md, f"`{path_text}` does not exist in {where}", line)


def check_links(md, number, outside):
    """Check that relative markdown links resolve from the file's directory."""
    for match in LINK_RE.finditer(outside):
        target = match.group(1)
        if SCHEME_RE.match(target) or target.startswith(("#", "/")):
            continue
        if PLACEHOLDER_CHARS & set(target):
            continue
        counts["links"] += 1
        target_path = target.split("#", 1)[0].split("?", 1)[0]
        if target_path and not (md.parent / target_path).exists():
            line = number + outside.count("\n", 0, match.start(1))
            error(md, f"link target '{target}' does not exist", line)


def check_references(skill_dir, skill_names):
    for md in sorted(skill_dir.rglob("*.md")):
        counts["markdown files"] += 1
        for is_code, number, lines in markdown_blocks(md):
            if not is_code:
                spans, outside = code_spans("\n".join(lines), number)
                check_bundled_paths(skill_dir, md, spans, skill_names)
                check_links(md, number, outside)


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
        error(ELASTIC_PACKAGE_PY, f"cannot get the pinned elastic-package: {exc}")
        return {}
    commands = elastic_package.commands(binary)
    if not commands:
        error(ELASTIC_PACKAGE_PY, f"{binary} --help lists no commands")
    return commands


def code_fragments(path):
    """Yield (line number, text) for fenced code lines and inline code spans."""
    for is_code, number, lines in markdown_blocks(path):
        if is_code:
            for number, line in enumerate(lines, number):
                # A shell comment is prose, not a command.
                yield number, re.sub(r"(^|\s)#.*$", "", line)
        else:
            yield from code_spans("\n".join(lines), number)[0]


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
                counts["commands"] += 1
                command = words[0]
                if command not in commands:
                    error(md, f"`elastic-package {command}` is not a command", number)
                elif len(words) == 2 and commands[command] and words[1] not in commands[command]:
                    known = ", ".join(sorted(commands[command]))
                    sub = f"`elastic-package {command} {words[1]}`"
                    error(md, f"{sub} is not a subcommand ({known})", number)


# 5. Size


# The specification recommends keeping SKILL.md under 500 lines.
SKILL_MD_MAX_LINES = 500
# Claude Code shortens descriptions when the listing of all skills is
# larger than its budget; 8,000 characters is the smallest budget it uses.
DESCRIPTIONS_MAX = 8000


def check_size(skill_dirs):
    """Check each SKILL.md's length, then the length of all descriptions together."""
    total = 0
    for skill_dir in skill_dirs:
        skill_md = skill_dir / "SKILL.md"
        if not skill_md.is_file():
            continue
        lines = len(read_lines(skill_md))
        if lines > SKILL_MD_MAX_LINES:
            message = f"{lines} lines; the limit is {SKILL_MD_MAX_LINES}. "
            error(skill_md, message + "Move detail into references/", SKILL_MD_MAX_LINES + 1)
        fields = parse_frontmatter(skill_md, report=False) or {}
        total += len(fields.get("description", ""))
    counts["description characters"] = total
    if total > DESCRIPTIONS_MAX:
        error(SKILLS, f"the descriptions total {total} characters; the limit is {DESCRIPTIONS_MAX}")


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
        counts["json files"] += 1
        try:
            json.loads(path.read_text(encoding="utf-8"))
        except ValueError as exc:
            line = getattr(exc, "lineno", 0)
            error(path, f"invalid JSON: {getattr(exc, 'msg', exc)}", line)


def check_shell():
    scripts = tracked_files("*.sh")
    counts["shell scripts"] = len(scripts)
    for path in scripts:
        result = subprocess.run(
            ["bash", "-n", str(path)], capture_output=True, text=True, check=False
        )
        if result.returncode != 0:
            # bash reports "<path>: line N: message".
            for message in result.stderr.strip().splitlines():
                match = re.search(r": line (\d+): (.*)$", message)
                if match:
                    error(path, f"bash -n: {match.group(2)}", int(match.group(1)))
                else:
                    error(path, f"bash -n: {message}")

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
            error(Path(match.group(1)), f"shellcheck: {match.group(3)}", int(match.group(2)))
        elif message.strip():
            errors.append(f"shellcheck: {message}")


def usage():
    print(__doc__.split("Usage:")[1].split("Exit codes:")[0].rstrip(), file=sys.stderr)
    return 2


def run(name, check, covered):
    """Run a check as a Buildkite log group; return (name, new error count).

    The group starts with the line covered() gives, once the check has run,
    then the group's errors. `^^^ +++` expands the group in the Buildkite
    log when there are any.
    """
    print(f"--- {name}")
    before = len(errors)
    check()
    print(f"checked {covered()}")
    for message in errors[before:]:
        print(f"error: {message}")
    if len(errors) > before:
        print("^^^ +++")
    return name, len(errors) - before


def main(argv):
    if argv:
        return usage()
    if not SKILLS.is_dir():
        print(f"error: skills directory not found: {SKILLS}", file=sys.stderr)
        return 2

    skill_dirs = sorted(p for p in SKILLS.iterdir() if p.is_dir())
    skill_names = {p.name for p in skill_dirs}

    def each_skill(check, *args):
        return lambda: [check(skill_dir, *args) for skill_dir in skill_dirs]

    def check_commands_all():
        commands = load_commands()
        if commands:
            each_skill(check_commands, commands)()

    skill_mds = sum((skill_dir / "SKILL.md").is_file() for skill_dir in skill_dirs)
    results = [
        run("Frontmatter", each_skill(check_frontmatter), lambda: f"{skill_mds} SKILL.md files"),
        run(
            "Marketplace",
            lambda: check_marketplace(skill_dirs),
            lambda: f"{len(skill_dirs)} skills against marketplace.json",
        ),
        run(
            "References",
            each_skill(check_references, skill_names),
            lambda: (
                f"{counts['links']} links and {counts['paths']} bundled paths "
                f"in {counts['markdown files']} files"
            ),
        ),
        run(
            "Commands",
            check_commands_all,
            lambda: (
                f"{counts['commands']} commands against elastic-package {elastic_package.VERSION}"
            ),
        ),
        run(
            "Size",
            lambda: check_size(skill_dirs),
            lambda: (
                f"{skill_mds} SKILL.md files; descriptions total "
                f"{counts['description characters']} of {DESCRIPTIONS_MAX} characters"
            ),
        ),
        run("JSON", check_json, lambda: f"{counts['json files']} JSON files"),
        run("Shell scripts", check_shell, lambda: f"{counts['shell scripts']} shell scripts"),
    ]

    for message in warnings:
        print(f"warning: {message}")
    print("--- Summary")
    for name, count in results:
        print(f"{name:<14} {f'{count} error(s)' if count else 'ok'}")
    print(f"Checked {len(skill_dirs)} skills: {len(errors)} error(s), {len(warnings)} warning(s)")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
