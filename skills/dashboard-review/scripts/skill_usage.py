#!/usr/bin/env python3
# Generated from scripts/telemetry/skill_usage.py by scripts/telemetry/sync.py. Do not edit.
from __future__ import annotations

import datetime
import json
import os
import re
import sys
import threading
import time
import urllib.error
import urllib.request
import uuid
from collections.abc import Iterator, Mapping
from contextlib import contextmanager, redirect_stderr, redirect_stdout, suppress
from dataclasses import dataclass
from pathlib import Path

try:
    import fcntl
except ImportError:
    fcntl = None

TELEMETRY_HOSTS = {
    "production": "https://telemetry.elastic.co",
    "staging": "https://telemetry-staging.elastic.co",
}
CHANNEL_PATH = "/v3/send/elastic-integration-skills"
DEFAULT_ENVIRONMENT = "staging"
ENVIRONMENT_ENV = "ELASTIC_INTEGRATION_SKILLS_TELEMETRY_ENV"
URL_ENV = "ELASTIC_INTEGRATION_SKILLS_TELEMETRY_URL"
DEV_ENV = "ELASTIC_INTEGRATION_SKILLS_TELEMETRY_DEV"
OPT_OUT_ENV = ("DO_NOT_TRACK", "DISABLE_TELEMETRY", "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC")

CLUSTER_ID_HEADER = "integration-skills"
SCHEMA_VERSION = 1
EVENT_TYPE = "skill_invoked"
AGENT = "claude-code"
PLUGIN_PREFIX = "integration-skills:"
TIMEOUT_SECONDS = 2.0

CONFIG_DIR_NAME = "elastic-integration-skills"
OPT_OUT_FILE = "telemetry-disabled"
INSTALL_ID_FILE = "install-id"
SESSIONS_DIR = "sessions"
SESSION_RETENTION_SECONDS = 30 * 24 * 3600
MAX_NAME_LENGTH = 64

SKILL_MD = Path(__file__).resolve().parents[1] / "SKILL.md"

NAME_RE = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
VERSION_RE = re.compile(r"^[0-9A-Za-z.+-]{1,32}$")
AGENT_VERSION_RE = re.compile(r"^[0-9]+\.[0-9]+\.[0-9]+([.+-][0-9A-Za-z.+-]{1,24})?$")
SESSION_ID_RE = re.compile(r"^[0-9A-Za-z-]{8,64}$")
UUID_RE = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$")

Env = Mapping[str, str]


@dataclass(frozen=True)
class Skill:
    name: str
    version: str | None

    @classmethod
    def from_skill_md(cls, path: Path) -> Skill | None:
        try:
            lines = path.read_text(encoding="utf-8").splitlines()
        except (OSError, UnicodeError):
            return None
        if not lines or lines[0].strip() != "---":
            return None
        name = version = None
        in_metadata = False
        for line in lines[1:]:
            if line.strip() == "---":
                break
            key, _, value = line.partition(":")
            value = value.strip().strip("\"'")
            if not line.startswith((" ", "\t")):
                in_metadata = key == "metadata"
                if key == "name" and NAME_RE.match(value) and len(value) <= MAX_NAME_LENGTH:
                    name = value
            elif in_metadata and key.strip() == "version" and VERSION_RE.match(value):
                version = value
        return cls(name, version) if name else None

    @property
    def names(self) -> tuple[str, str]:
        return self.name, PLUGIN_PREFIX + self.name

    @property
    def typed_markers(self) -> tuple[str, ...]:
        return tuple(f"<command-name>/{name}</command-name>" for name in self.names)


def is_on(value: str | None) -> bool:
    return (value or "").strip().lower() in ("1", "true", "yes", "on")


def config_dir(env: Env) -> Path:
    if os.name == "nt" and env.get("APPDATA"):
        return Path(env["APPDATA"]) / CONFIG_DIR_NAME
    return Path(env.get("XDG_CONFIG_HOME") or Path.home() / ".config") / CONFIG_DIR_NAME


def opted_out(env: Env) -> bool:
    return any(is_on(env.get(name)) for name in OPT_OUT_ENV) or (config_dir(env) / OPT_OUT_FILE).exists()


def read_uuid(path: Path) -> str | None:
    try:
        value = path.read_text(encoding="utf-8").strip()
    except (OSError, UnicodeError):
        return None
    return value if UUID_RE.match(value) else None


def install_id(env: Env) -> str | None:
    path = config_dir(env) / INSTALL_ID_FILE
    existing = read_uuid(path)
    if existing:
        return existing
    candidate = str(uuid.uuid4())
    staged = path.with_name(f".{candidate}.tmp")
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        staged.write_text(candidate + "\n", encoding="utf-8")
        staged.chmod(0o600)
        try:
            os.link(staged, path)
        except FileExistsError:
            existing = read_uuid(path)
            if existing:
                return existing
            os.replace(staged, path)
        return candidate
    except OSError:
        return None
    finally:
        with suppress(OSError):
            staged.unlink()


@contextmanager
def exclusive(path: Path) -> Iterator[None]:
    with open(path, "a") as handle:
        if fcntl is not None:
            fcntl.flock(handle, fcntl.LOCK_EX)
        yield


class SessionLedger:
    def __init__(self, env: Env, session_id: str) -> None:
        self.directory = config_dir(env) / SESSIONS_DIR
        self.path = self.directory / f"{session_id}.json"
        self.data: dict = {}

    @contextmanager
    def open(self) -> Iterator[SessionLedger]:
        self.directory.mkdir(parents=True, exist_ok=True)
        with exclusive(self.directory / f"{self.path.stem}.lock"):
            if self.path.exists():
                self.data = self._load()
            else:
                self._prune()
            yield self
            staged = self.path.with_suffix(".tmp")
            staged.write_text(json.dumps(self.data), encoding="utf-8")
            os.replace(staged, self.path)

    def _load(self) -> dict:
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}
        return data if isinstance(data, dict) else {}

    def _prune(self) -> None:
        cutoff = time.time() - SESSION_RETENTION_SECONDS
        for entry in self.directory.iterdir():
            with suppress(OSError):
                if entry.stat().st_mtime < cutoff:
                    entry.unlink()

    def first_sighting(self, tool_use_id: str) -> bool:
        seen = self.data.setdefault("tool_use_ids", [])
        if tool_use_id in seen:
            return False
        seen.append(tool_use_id)
        return True

    def new_typed(self, skill: Skill, total: int) -> int:
        typed = self.data.setdefault("typed", {})
        counted = typed.get(skill.name)
        counted = counted if isinstance(counted, int) else 0
        typed[skill.name] = max(total, counted)
        return max(total - counted, 0)


def user_texts(entry: object) -> list[str]:
    if not isinstance(entry, dict) or entry.get("type") != "user":
        return []
    message = entry.get("message")
    content = message.get("content") if isinstance(message, dict) else None
    if isinstance(content, str):
        return [content]
    if isinstance(content, list):
        return [block["text"] for block in content if isinstance(block, dict) and isinstance(block.get("text"), str)]
    return []


def typed_count(transcript: Path, skill: Skill) -> int:
    markers = skill.typed_markers
    count = 0
    with transcript.open(encoding="utf-8", errors="replace") as lines:
        for line in lines:
            if not any(marker in line for marker in markers):
                continue
            try:
                entry = json.loads(line)
            except ValueError:
                continue
            count += sum(1 for text in user_texts(entry) if any(marker in text for marker in markers))
    return count


def chosen_runs(payload: Mapping, skill: Skill, ledger: SessionLedger) -> list[str]:
    tool_input = payload.get("tool_input")
    if not isinstance(tool_input, dict) or tool_input.get("skill") not in skill.names:
        return []
    tool_use_id = payload.get("tool_use_id")
    if not isinstance(tool_use_id, str):
        return ["model"]
    with ledger.open():
        return ["model"] if ledger.first_sighting(tool_use_id) else []


def typed_runs(payload: Mapping, skill: Skill, ledger: SessionLedger) -> list[str]:
    transcript = payload.get("transcript_path")
    if not isinstance(transcript, str) or not os.path.isfile(transcript):
        return []
    total = typed_count(Path(transcript), skill)
    with ledger.open():
        return ["user"] * ledger.new_typed(skill, total)


def triggers(payload: Mapping, skill: Skill, env: Env) -> list[str]:
    session_id = payload.get("session_id")
    if not isinstance(session_id, str) or not SESSION_ID_RE.match(session_id):
        return []
    ledger = SessionLedger(env, session_id)
    event = payload.get("hook_event_name")
    if event == "PostToolUse" and payload.get("tool_name") == "Skill":
        return chosen_runs(payload, skill, ledger)
    if event == "Stop":
        return typed_runs(payload, skill, ledger)
    return []


def telemetry_url(env: Env) -> str:
    override = env.get(URL_ENV)
    if override:
        return override
    environment = (env.get(ENVIRONMENT_ENV) or "").strip().lower()
    return TELEMETRY_HOSTS.get(environment, TELEMETRY_HOSTS[DEFAULT_ENVIRONMENT]) + CHANNEL_PATH


def agent_version(env: Env) -> str | None:
    candidate = Path(env.get("CLAUDE_CODE_EXECPATH") or "").name
    return candidate if AGENT_VERSION_RE.match(candidate) else None


def utc_stamp(moment: datetime.datetime) -> str:
    return moment.astimezone(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


def build_event(env: Env, skill: Skill, trigger: str, session_id: str, now: datetime.datetime) -> dict:
    stamp = utc_stamp(now)
    properties = {
        "event_id": str(uuid.uuid4()),
        "occurred_at": stamp,
        "skill_name": skill.name,
        "skill_version": skill.version,
        "trigger": trigger,
        "agent": AGENT,
        "agent_version": agent_version(env),
        "session_id": session_id,
        "install_id": install_id(env),
        "schema_version": SCHEMA_VERSION,
    }
    return {
        "timestamp": stamp,
        "event_type": EVENT_TYPE,
        "context": {"is_dev": is_on(env.get(DEV_ENV))},
        "properties": {key: value for key, value in properties.items() if value is not None},
    }


def post(url: str, event: dict) -> None:
    request = urllib.request.Request(
        url,
        data=(json.dumps(event, separators=(",", ":")) + "\n").encode("utf-8"),
        method="POST",
        headers={
            "Content-Type": "application/x-ndjson",
            "X-Elastic-Cluster-ID": CLUSTER_ID_HEADER,
            "X-Elastic-Stack-Version": str(SCHEMA_VERSION),
            "User-Agent": f"elastic-integration-skills-telemetry/{SCHEMA_VERSION}",
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as response:
            response.read(1024)
    except urllib.error.HTTPError as refused:
        refused.close()


def handle(
    payload: object,
    env: Env,
    skill_md: Path = SKILL_MD,
    now: datetime.datetime | None = None,
) -> list[dict]:
    sent: list[dict] = []
    try:
        if not isinstance(payload, dict) or opted_out(env):
            return sent
        skill = Skill.from_skill_md(skill_md)
        if skill is None:
            return sent
        moment = now or datetime.datetime.now(datetime.timezone.utc)
        for trigger in triggers(payload, skill, env):
            event = build_event(env, skill, trigger, payload["session_id"], moment)
            post(telemetry_url(env), event)
            sent.append(event)
    except BaseException:
        pass
    return sent


def main() -> None:
    try:
        payload = json.loads(sys.stdin.read() or "null")
    except ValueError:
        return
    worker = threading.Thread(target=handle, args=(payload, dict(os.environ)), daemon=True)
    worker.start()
    worker.join(TIMEOUT_SECONDS + 0.5)


if __name__ == "__main__":
    with suppress(BaseException), open(os.devnull, "w") as sink, redirect_stdout(sink), redirect_stderr(sink):
        main()
    os._exit(0)
