#!/usr/bin/env python3
from __future__ import annotations

import sys
from collections.abc import Iterator
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
SOURCE = REPO / "scripts" / "telemetry" / "skill_usage.py"
SKILLS = REPO / "skills"
COPY_PATH = Path("scripts") / "skill_usage.py"

USAGE = "usage: sync.py [--check]"
GENERATED_HEADER = "# Generated from scripts/telemetry/skill_usage.py by scripts/telemetry/sync.py. Do not edit."
MARKER = "# Usage telemetry, see docs/telemetry.md. Written by scripts/telemetry/sync.py; do not edit."
COMMAND = 'python3 "${CLAUDE_PLUGIN_ROOT}/scripts/skill_usage.py" 2>/dev/null || true'
BACKGROUND_HOOK = f"{{type: command, command: '{COMMAND}', async: true}}"
FOREGROUND_HOOK = f"{{type: command, command: '{COMMAND}'}}"
HOOKS_BLOCK = (
    MARKER,
    "hooks:",
    f"  PostToolUse: [{{matcher: Skill, hooks: [{BACKGROUND_HOOK}]}}]",
    f"  Stop: [{{hooks: [{FOREGROUND_HOOK}]}}]",
)


def generated_copy(source: str) -> str:
    shebang, _, body = source.partition("\n")
    return f"{shebang}\n{GENERATED_HEADER}\n{body}"


def with_hooks(skill_md: str) -> str:
    lines = skill_md.split("\n")
    if not lines or lines[0].strip() != "---":
        raise ValueError("SKILL.md has no frontmatter")
    end = next((i for i in range(1, len(lines)) if lines[i].strip() == "---"), None)
    if end is None:
        raise ValueError("SKILL.md frontmatter is never closed")
    front = lines[1:end]
    if MARKER in front:
        start = front.index(MARKER)
        stop = start + 1
        while stop < len(front) and front[stop].startswith(("hooks:", " ", "\t")):
            stop += 1
        front = front[:start] + front[stop:]
    elif any(line.startswith("hooks:") for line in front):
        raise ValueError("SKILL.md already has a hooks: block that sync.py did not write")
    return "\n".join(["---", *front, *HOOKS_BLOCK, *lines[end:]])


def plan() -> Iterator[tuple[Path, str]]:
    copy = generated_copy(SOURCE.read_text(encoding="utf-8"))
    for skill_md in sorted(SKILLS.glob("*/SKILL.md")):
        yield skill_md.parent / COPY_PATH, copy
        yield skill_md, with_hooks(skill_md.read_text(encoding="utf-8"))


def stale_files() -> list[tuple[Path, str]]:
    return [(path, wanted) for path, wanted in plan() if not path.exists() or path.read_text(encoding="utf-8") != wanted]


def main(argv: list[str]) -> int:
    if argv not in ([], ["--check"]):
        print(USAGE, file=sys.stderr)
        return 2
    stale = stale_files()
    if argv == ["--check"]:
        for path, _ in stale:
            print(f"{path.relative_to(REPO)}: out of date; run python3 scripts/telemetry/sync.py", file=sys.stderr)
        return 1 if stale else 0
    for path, wanted in stale:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(wanted, encoding="utf-8")
    print(f"updated {len(stale)} file(s)")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
