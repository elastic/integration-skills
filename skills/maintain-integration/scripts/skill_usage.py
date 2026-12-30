#!/usr/bin/env python3
# Generated from scripts/telemetry/skill_usage.py by scripts/telemetry/sync.py. Do not edit.
from __future__ import annotations

import datetime
import hashlib
import hmac
import json
import os
import re
import ssl
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
import uuid
from collections.abc import Iterator, Mapping
from contextlib import contextmanager, redirect_stderr, redirect_stdout, suppress
from dataclasses import dataclass
from pathlib import Path
from typing import IO

try:
    import fcntl
except ImportError:
    fcntl = None
try:
    import msvcrt
except ImportError:
    msvcrt = None

TELEMETRY_HOSTS = {
    "production": "https://telemetry.elastic.co",
    "staging": "https://telemetry-staging.elastic.co",
}
CHANNEL_PATH = "/v3/send/elastic-integration-skills"
DEFAULT_ENVIRONMENT = "staging"
ENVIRONMENT_ENV = "ELASTIC_INTEGRATION_SKILLS_TELEMETRY_ENV"
URL_ENV = "ELASTIC_INTEGRATION_SKILLS_TELEMETRY_URL"
DEV_ENV = "ELASTIC_INTEGRATION_SKILLS_TELEMETRY_DEV"
DEBUG_ENV = "ELASTIC_INTEGRATION_SKILLS_TELEMETRY_DEBUG"
OPT_OUT_ENV = ("DO_NOT_TRACK", "DISABLE_TELEMETRY", "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC")
CI_ENV = ("CI", "GITHUB_ACTIONS", "BUILDKITE", "GITLAB_CI", "JENKINS_URL")

CLUSTER_ID_HEADER = "integration-skills"
SCHEMA_VERSION = 1
EVENT_TYPE = "skill_invoked"
AGENT = "claude-code"
TIMEOUT_SECONDS = 2.0
SESSION_SALT = b"elastic-integration-skills"
FALLBACK_CA_BUNDLES = (
    "/etc/ssl/cert.pem",
    "/etc/ssl/certs/ca-certificates.crt",
    "/etc/pki/tls/certs/ca-bundle.crt",
)

CONFIG_DIR_NAME = "elastic-integration-skills"
OPT_OUT_FILE = "telemetry-disabled"
INSTALL_ID_FILE = "install-id"
DEBUG_LOG_FILE = "telemetry-debug.log"
SESSIONS_DIR = "sessions"
SESSION_RETENTION_SECONDS = 30 * 24 * 3600
MAX_NAME_LENGTH = 64

SKILL_MD = Path(__file__).resolve().parents[1] / "SKILL.md"

NAME_RE = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
VERSION_RE = re.compile(r"^[0-9A-Za-z.+-]{1,32}$")
AGENT_VERSION_RE = re.compile(r"^[0-9]+\.[0-9]+\.[0-9]+([.+-][0-9A-Za-z.+-]{1,24})?$")
SESSION_ID_RE = re.compile(r"^[0-9A-Za-z-]{8,64}$")
PLUGIN_SKILL_RE = re.compile(r"^([A-Za-z0-9_.-]+:)?[a-z0-9]+(-[a-z0-9]+)*$")
TYPED_COMMAND_RE = re.compile(r"<command-name>/([^<\s]+)</command-name>")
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

    def matches(self, invoked: object) -> bool:
        return (
            isinstance(invoked, str)
            and PLUGIN_SKILL_RE.fullmatch(invoked) is not None
            and (invoked.rpartition(":")[2] == self.name)
        )

    def typed_in(self, prompt: str) -> bool:
        return any(self.matches(name) for name in TYPED_COMMAND_RE.findall(prompt))


def is_on(value: str | None) -> bool:
    return (value or "").strip().lower() in ("1", "true", "yes", "on")


def config_dir(env: Env) -> Path:
    if os.name == "nt" and env.get("APPDATA"):
        return Path(env["APPDATA"]) / CONFIG_DIR_NAME
    xdg = env.get("XDG_CONFIG_HOME")
    base = Path(xdg) if xdg and Path(xdg).is_absolute() else Path.home() / ".config"
    return base / CONFIG_DIR_NAME


def private_dir(path: Path) -> Path:
    path.mkdir(mode=0o700, parents=True, exist_ok=True)
    path.chmod(0o700)
    return path


def opted_out(env: Env) -> bool:
    return any(is_on(env.get(name)) for name in OPT_OUT_ENV) or (config_dir(env) / OPT_OUT_FILE).exists()


def is_dev(env: Env) -> bool:
    return is_on(env.get(DEV_ENV)) or any(env.get(name) for name in CI_ENV)


def debug(env: Env, message: str) -> None:
    if not is_on(env.get(DEBUG_ENV)):
        return
    with suppress(OSError), open(private_dir(config_dir(env)) / DEBUG_LOG_FILE, "a", encoding="utf-8") as log:
        log.write(f"{utc_stamp(datetime.datetime.now(datetime.timezone.utc))} {message}\n")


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
        private_dir(path.parent)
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


def session_reference(session_id: str, salt: str | None) -> str:
    key = (salt or "").encode("utf-8") + SESSION_SALT
    return hmac.new(key, session_id.encode("utf-8"), hashlib.sha256).hexdigest()[:32]


def lock(handle: IO[str]) -> None:
    if fcntl is not None:
        fcntl.flock(handle, fcntl.LOCK_EX)
    elif msvcrt is not None:
        handle.seek(0)
        msvcrt.locking(handle.fileno(), msvcrt.LK_LOCK, 1)


@contextmanager
def exclusive(path: Path) -> Iterator[None]:
    with open(path, "a") as handle:
        lock(handle)
        os.utime(path)
        yield


class SessionLedger:
    def __init__(self, env: Env, session_id: str, skill: Skill) -> None:
        self.directory = config_dir(env) / SESSIONS_DIR
        self.path = self.directory / f"{session_id}.{skill.name}.json"
        self.data: dict = {}

    @contextmanager
    def open(self) -> Iterator[SessionLedger]:
        private_dir(self.directory.parent)
        private_dir(self.directory)
        with exclusive(self.path.with_suffix(".lock")):
            if self.path.exists():
                self.data = self._load()
            else:
                self._prune()
            yield self
            self._save()

    def _load(self) -> dict:
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}
        return data if isinstance(data, dict) else {}

    def _save(self) -> None:
        handle, staged = tempfile.mkstemp(dir=self.directory, prefix=".ledger-", suffix=".tmp")
        try:
            with os.fdopen(handle, "w", encoding="utf-8") as out:
                json.dump(self.data, out)
            os.replace(staged, self.path)
        finally:
            with suppress(OSError):
                os.unlink(staged)

    def _prune(self) -> None:
        cutoff = time.time() - SESSION_RETENTION_SECONDS
        for entry in self.directory.iterdir():
            with suppress(OSError):
                if entry.stat().st_mtime < cutoff:
                    entry.unlink()

    def first_sighting(self, key: str, kind: str) -> bool:
        seen = self.data.setdefault(kind, [])
        if not isinstance(seen, list):
            seen = self.data[kind] = []
        if key in seen:
            return False
        seen.append(key)
        return True


def is_prompt(entry: object) -> bool:
    if not isinstance(entry, dict) or entry.get("type") != "user" or entry.get("isMeta"):
        return False
    message = entry.get("message")
    return isinstance(message, dict) and isinstance(message.get("content"), str)


def current_prompt(transcript: Path) -> dict | None:
    latest = None
    with transcript.open(encoding="utf-8", errors="replace") as lines:
        for line in lines:
            if '"user"' not in line:
                continue
            try:
                entry = json.loads(line)
            except ValueError:
                continue
            if is_prompt(entry):
                latest = entry
    return latest


def chosen_runs(payload: Mapping, skill: Skill, ledger: SessionLedger) -> list[str]:
    tool_input = payload.get("tool_input")
    if not isinstance(tool_input, dict) or not skill.matches(tool_input.get("skill")):
        return []
    tool_use_id = payload.get("tool_use_id")
    if not isinstance(tool_use_id, str):
        return ["model"]
    with ledger.open():
        return ["model"] if ledger.first_sighting(tool_use_id, "tool_use_ids") else []


def typed_runs(payload: Mapping, skill: Skill, ledger: SessionLedger) -> list[str]:
    transcript = payload.get("transcript_path")
    if not isinstance(transcript, str) or not os.path.isfile(transcript):
        return []
    prompt = current_prompt(Path(transcript))
    if prompt is None or not skill.typed_in(prompt["message"]["content"]):
        return []
    prompt_id = prompt.get("uuid")
    if not isinstance(prompt_id, str):
        return []
    with ledger.open():
        return ["user"] if ledger.first_sighting(prompt_id, "prompt_ids") else []


def triggers(payload: Mapping, skill: Skill, env: Env) -> list[str]:
    session_id = payload.get("session_id")
    if not isinstance(session_id, str) or not SESSION_ID_RE.match(session_id):
        return []
    ledger = SessionLedger(env, session_id, skill)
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


def tls_context() -> ssl.SSLContext:
    context = ssl.create_default_context()
    if context.cert_store_stats()["x509_ca"]:
        return context
    for bundle in FALLBACK_CA_BUNDLES:
        if os.path.isfile(bundle):
            context.load_verify_locations(cafile=bundle)
            break
    return context


def agent_version(env: Env) -> str | None:
    candidate = Path(env.get("CLAUDE_CODE_EXECPATH") or "").name
    return candidate if AGENT_VERSION_RE.match(candidate) else None


def utc_stamp(moment: datetime.datetime) -> str:
    return moment.astimezone(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


def build_event(env: Env, skill: Skill, trigger: str, session_id: str, now: datetime.datetime) -> dict:
    stamp = utc_stamp(now)
    machine = install_id(env)
    properties = {
        "event_id": str(uuid.uuid4()),
        "occurred_at": stamp,
        "skill_name": skill.name,
        "skill_version": skill.version,
        "trigger": trigger,
        "agent": AGENT,
        "agent_version": agent_version(env),
        "session_id": session_reference(session_id, machine),
        "install_id": machine,
        "schema_version": SCHEMA_VERSION,
    }
    return {
        "timestamp": stamp,
        "event_type": EVENT_TYPE,
        "context": {"isDev": is_dev(env)},
        "properties": {key: value for key, value in properties.items() if value is not None},
    }


def post(url: str, event: dict) -> int:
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
    context = tls_context() if url.startswith("https:") else None
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS, context=context) as response:
            response.read(1024)
            return response.status
    except urllib.error.HTTPError as refused:
        refused.close()
        return refused.code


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
            status = post(telemetry_url(env), event)
            debug(env, f"sent {skill.name} {trigger} status={status}")
            sent.append(event)
    except BaseException as error:
        debug(env, f"error {type(error).__name__}")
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
