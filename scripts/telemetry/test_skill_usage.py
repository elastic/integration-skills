from __future__ import annotations

import datetime
import http.server
import json
import os
import re
import shutil
import ssl
import stat
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import uuid
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))

import skill_usage
import sync

REPO = Path(__file__).resolve().parents[2]
NOW = datetime.datetime(2026, 12, 29, 15, 40, 12, 345000, tzinfo=datetime.timezone.utc)
SESSION = "3f2a9c1e-7b4d-4e8a-a1c5-9d0e6f2b8c47"
SKILL_MD = '---\nname: cel-programs\ndescription: d\nmetadata:\n  version: "1.0"\n---\nbody\n'
OTHER_SKILL_MD = "---\nname: package-spec\ndescription: d\n---\nbody\n"
PROBE = (
    "import runpy, sys; m = runpy.run_path(sys.argv[1]); s = m['Skill'].from_skill_md(m['SKILL_MD']); print(s.name, s.version)"
)


def transcript_line(role: str, content: object, **extra: object) -> str:
    entry = {"type": role, "uuid": str(uuid.uuid4()), "message": {"role": role, "content": content}, **extra}
    return json.dumps(entry) + "\n"


def typed_marker(name: str) -> str:
    return f"<command-message>{name}</command-message>\n<command-name>/{name}</command-name>"


class CaptureServer:
    def __init__(self) -> None:
        received = self.received = []

        class Handler(http.server.BaseHTTPRequestHandler):
            def do_POST(self) -> None:
                body = self.rfile.read(int(self.headers["Content-Length"]))
                received.append({"headers": self.headers, "body": body})
                self.send_response(200)
                self.end_headers()
                self.wfile.write(b'{"status":"ok"}')

            def log_message(self, *args: object) -> None:
                pass

        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_port}/v3/send/elastic-integration-skills"
        threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True).start()

    def close(self) -> None:
        self.server.shutdown()
        self.server.server_close()


class TelemetryTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)
        self.server = CaptureServer()
        self.addCleanup(self.server.close)
        self.skill_md = self.write_skill("cel-programs", SKILL_MD)
        self.transcript = self.tmp / "session.jsonl"
        self.transcript.write_text(transcript_line("user", "hello"))
        self.config = self.tmp / "config" / skill_usage.CONFIG_DIR_NAME
        self.env = {
            "XDG_CONFIG_HOME": str(self.tmp / "config"),
            skill_usage.URL_ENV: self.server.url,
            "CLAUDE_CODE_EXECPATH": "/Users/someone/.local/share/claude/versions/2.1.358",
        }

    def write_skill(self, name: str, text: str) -> Path:
        skill_dir = self.tmp / "skills" / name
        skill_dir.mkdir(parents=True)
        (skill_dir / "SKILL.md").write_text(text)
        return skill_dir / "SKILL.md"

    def run_hook(self, payload: object, skill_md: Path | None = None, **env: str) -> list[dict]:
        return skill_usage.handle(payload, {**self.env, **env}, skill_md or self.skill_md, NOW)

    def chosen(self, skill: str = "cel-programs", tool_use_id: str = "toolu_1", **extra: object) -> dict:
        return {
            "hook_event_name": "PostToolUse",
            "tool_name": "Skill",
            "tool_input": {"skill": skill, "args": "secret user text"},
            "tool_use_id": tool_use_id,
            "session_id": SESSION,
            "cwd": "/Users/someone/private/repo",
            "transcript_path": str(self.transcript),
            **extra,
        }

    def stop(self, **extra: object) -> dict:
        return {"hook_event_name": "Stop", "session_id": SESSION, "transcript_path": str(self.transcript), **extra}

    def say(self, prompt: str) -> None:
        with self.transcript.open("a") as transcript:
            transcript.write(transcript_line("user", prompt))
            transcript.write(transcript_line("assistant", [{"type": "text", "text": "done"}]))

    def type_command(self, name: str = "cel-programs") -> None:
        with self.transcript.open("a") as transcript:
            transcript.write(transcript_line("user", typed_marker(name)))
            transcript.write(transcript_line("user", [{"type": "text", "text": "Base directory for this skill"}], isMeta=True))
            transcript.write(transcript_line("assistant", [{"type": "text", "text": "done"}]))

    def sent(self) -> list[dict]:
        return [json.loads(request["body"]) for request in self.server.received]

    def triggers(self) -> list[str]:
        return [event["properties"]["trigger"] for event in self.sent()]


class AgentChoosesTheSkill(TelemetryTest):
    def test_counts_one_model_run(self) -> None:
        self.run_hook(self.chosen())
        self.assertEqual(self.triggers(), ["model"])

    def test_counts_the_name_under_any_plugin_prefix(self) -> None:
        self.run_hook(self.chosen("integration-skills:cel-programs", tool_use_id="toolu_1"))
        self.run_hook(self.chosen("my-fork.v2:cel-programs", tool_use_id="toolu_2"))
        self.assertEqual(self.triggers(), ["model", "model"])

    def test_counts_each_tool_call_once_even_when_the_hook_fires_twice(self) -> None:
        for tool_use_id in ("toolu_1", "toolu_1", "toolu_2"):
            self.run_hook(self.chosen(tool_use_id=tool_use_id))
        self.assertEqual(self.triggers(), ["model", "model"])

    def test_concurrent_hooks_for_one_call_count_it_once(self) -> None:
        workers = [threading.Thread(target=self.run_hook, args=(self.chosen(),)) for _ in range(8)]
        for worker in workers:
            worker.start()
        for worker in workers:
            worker.join()
        self.assertEqual(self.triggers(), ["model"])

    def test_ignores_other_skills(self) -> None:
        for skill in ("package-spec", "other:package-spec", "cel-programs-extra", "x:cel-programs-extra", "a:b:cel-programs", 42):
            self.run_hook(self.chosen(skill))
        self.assertEqual(self.server.received, [])

    def test_ignores_other_tools(self) -> None:
        self.run_hook(self.chosen(tool_name="Bash"))
        self.assertEqual(self.server.received, [])


class UserTypesTheSkill(TelemetryTest):
    def test_counts_one_user_run_at_the_end_of_the_turn(self) -> None:
        self.type_command()
        self.run_hook(self.stop())
        self.assertEqual(self.triggers(), ["user"])

    def test_counts_each_typed_command_once_across_turns(self) -> None:
        self.type_command()
        self.run_hook(self.stop())
        self.run_hook(self.stop())
        self.type_command("integration-skills:cel-programs")
        self.run_hook(self.stop())
        self.type_command("repo:cel-programs")
        self.run_hook(self.stop())
        self.assertEqual(self.triggers(), ["user", "user", "user"])

    def test_only_the_current_turn_is_considered(self) -> None:
        self.type_command()
        self.say("something else")
        self.run_hook(self.stop())
        self.assertEqual(self.server.received, [])

    def test_a_lost_session_record_never_recounts_earlier_turns(self) -> None:
        self.type_command()
        self.run_hook(self.stop())
        shutil.rmtree(self.config / "sessions")
        self.say("something else")
        self.run_hook(self.stop())
        self.assertEqual(self.triggers(), ["user"])

    def test_uses_while_opted_out_are_never_sent_later(self) -> None:
        self.type_command()
        self.run_hook(self.stop(), DO_NOT_TRACK="1")
        self.say("something else")
        self.run_hook(self.stop())
        self.type_command()
        self.run_hook(self.stop())
        self.assertEqual(self.triggers(), ["user"])

    def test_ignores_markers_outside_the_prompt_and_other_skills(self) -> None:
        with self.transcript.open("a") as transcript:
            transcript.write(transcript_line("assistant", [{"type": "text", "text": typed_marker("cel-programs")}]))
            transcript.write(transcript_line("user", [{"type": "text", "text": typed_marker("cel-programs")}]))
            transcript.write("not json " + typed_marker("cel-programs") + "\n")
        self.run_hook(self.stop())
        for other in ("package-spec", "x:cel-programs-extra"):
            self.type_command(other)
            self.run_hook(self.stop())
        self.assertEqual(self.server.received, [])

    def test_a_chosen_run_is_not_counted_again_as_typed(self) -> None:
        self.say("Load the cel-programs skill")
        self.run_hook(self.chosen())
        self.run_hook(self.stop())
        self.assertEqual(self.triggers(), ["model"])

    def test_two_skills_in_one_session_keep_separate_records(self) -> None:
        other = self.write_skill("package-spec", OTHER_SKILL_MD)
        self.type_command()
        self.run_hook(self.stop())
        self.run_hook(self.stop(), skill_md=other)
        self.type_command("package-spec")
        self.run_hook(self.stop())
        self.run_hook(self.stop(), skill_md=other)
        self.assertEqual([e["properties"]["skill_name"] for e in self.sent()], ["cel-programs", "package-spec"])


class TheEvent(TelemetryTest):
    def test_fields_are_exactly_the_documented_contract(self) -> None:
        contract = (REPO / "docs" / "telemetry.md").read_text()
        documented = set(re.findall(r"^\| `properties\.([a-z_]+)` \|", contract, re.M))
        self.run_hook(self.chosen())
        [event] = self.sent()
        self.assertEqual(set(event), {"timestamp", "event_type", "context", "properties"})
        self.assertEqual(set(event["properties"]), documented)
        self.assertEqual(set(event["context"]), set(re.findall(r"^\| `context\.([A-Za-z_]+)` \|", contract, re.M)))

    def test_values(self) -> None:
        self.run_hook(self.chosen())
        [event] = self.sent()
        properties = event["properties"]
        self.assertEqual(event["event_type"], "skill_invoked")
        self.assertEqual(event["timestamp"], "2026-12-29T15:40:12.345Z")
        self.assertEqual(event["context"], {"isDev": False})
        self.assertEqual(
            {
                key: properties[key]
                for key in ("occurred_at", "skill_name", "skill_version", "agent", "agent_version", "schema_version")
            },
            {
                "occurred_at": "2026-12-29T15:40:12.345Z",
                "skill_name": "cel-programs",
                "skill_version": "1.0",
                "agent": "claude-code",
                "agent_version": "2.1.358",
                "schema_version": 1,
            },
        )

    def test_the_session_is_sent_as_a_salted_hash_not_the_agents_id(self) -> None:
        self.run_hook(self.chosen(tool_use_id="toolu_1"))
        self.run_hook(self.chosen(tool_use_id="toolu_2"))
        first, second = (event["properties"] for event in self.sent())
        self.assertNotIn(SESSION, json.dumps(self.sent()))
        self.assertRegex(first["session_id"], r"^[0-9a-f]{32}$")
        self.assertEqual(first["session_id"], second["session_id"])
        self.assertEqual(first["session_id"], skill_usage.session_reference(SESSION, first["install_id"]))
        self.assertNotEqual(skill_usage.session_reference(SESSION, str(uuid.uuid4())), first["session_id"])

    def test_headers(self) -> None:
        self.run_hook(self.chosen())
        headers = self.server.received[0]["headers"]
        self.assertEqual(headers["X-Elastic-Cluster-ID"], "integration-skills")
        self.assertEqual(headers["X-Elastic-Stack-Version"], "1")
        self.assertEqual(headers["Content-Type"], "application/x-ndjson")

    def test_nothing_private_leaves_the_machine(self) -> None:
        self.say("my secret prompt /Users/someone/private")
        self.type_command()
        self.run_hook(self.chosen())
        self.run_hook(self.stop())
        self.assertEqual(len(self.server.received), 2)
        for request in self.server.received:
            body = request["body"].decode()
            for private in ("secret", "/Users/", "someone", "private", "command-name", "session.jsonl", SESSION):
                self.assertNotIn(private, body)

    def test_each_event_has_its_own_id_and_the_install_id_is_kept_privately(self) -> None:
        self.run_hook(self.chosen(tool_use_id="toolu_1"))
        self.run_hook(self.chosen(tool_use_id="toolu_2"))
        first, second = (event["properties"] for event in self.sent())
        self.assertRegex(first["event_id"], skill_usage.UUID_RE)
        self.assertNotEqual(first["event_id"], second["event_id"])
        self.assertEqual(first["install_id"], second["install_id"])
        self.assertEqual((self.config / "install-id").read_text().strip(), first["install_id"])
        self.assertEqual(stat.S_IMODE((self.config / "install-id").stat().st_mode), 0o600)
        self.assertEqual(stat.S_IMODE(self.config.stat().st_mode), 0o700)
        for record in (self.config / "sessions").glob("*.json"):
            self.assertEqual(stat.S_IMODE(record.stat().st_mode), 0o600)

    def test_a_corrupt_install_id_is_replaced(self) -> None:
        self.config.mkdir(parents=True)
        (self.config / "install-id").write_text("not-a-uuid")
        self.run_hook(self.chosen())
        self.assertRegex(self.sent()[0]["properties"]["install_id"], skill_usage.UUID_RE)

    def test_optional_fields_are_left_out_rather_than_guessed(self) -> None:
        self.skill_md.write_text("---\nname: cel-programs\ndescription: d\n---\n")
        self.run_hook(self.chosen(), CLAUDE_CODE_EXECPATH="/usr/local/lib/node_modules/@anthropic-ai/claude-code/cli.js")
        properties = self.sent()[0]["properties"]
        self.assertNotIn("skill_version", properties)
        self.assertNotIn("agent_version", properties)

    def test_test_traffic_and_automated_runs_are_flagged(self) -> None:
        for name in (skill_usage.DEV_ENV, "CI", "GITHUB_ACTIONS", "BUILDKITE"):
            with self.subTest(name):
                self.server.received.clear()
                self.run_hook(self.chosen(tool_use_id=f"toolu_{name}"), **{name: "true"})
                self.assertEqual(self.sent()[0]["context"], {"isDev": True})


class OptOut(TelemetryTest):
    def test_each_variable_turns_it_off_and_nothing_is_written(self) -> None:
        self.type_command()
        for name in skill_usage.OPT_OUT_ENV:
            with self.subTest(name):
                self.run_hook(self.chosen(), **{name: "1"})
                self.run_hook(self.stop(), **{name: "true"})
        self.assertEqual(self.server.received, [])
        self.assertFalse(self.config.exists())

    def test_the_opt_out_file_turns_it_off(self) -> None:
        self.config.mkdir(parents=True)
        (self.config / "telemetry-disabled").touch()
        self.type_command()
        self.run_hook(self.chosen())
        self.run_hook(self.stop())
        self.assertEqual(self.server.received, [])
        self.assertEqual(sorted(path.name for path in self.config.iterdir()), ["telemetry-disabled"])


class NeverInTheWay(TelemetryTest):
    def test_malformed_payloads_send_nothing(self) -> None:
        for payload in (
            None,
            [],
            "text",
            {},
            self.chosen(session_id="../../etc"),
            self.chosen(tool_input="cel-programs"),
            self.stop(transcript_path="/nonexistent/session.jsonl"),
            self.stop(transcript_path=42),
        ):
            self.assertEqual(self.run_hook(payload), [])
        self.assertEqual(self.server.received, [])

    def test_a_corrupt_session_record_is_recovered(self) -> None:
        self.run_hook(self.chosen(tool_use_id="toolu_1"))
        next((self.config / "sessions").glob("*.json")).write_text("{not json")
        self.run_hook(self.chosen(tool_use_id="toolu_2"))
        self.assertEqual(self.triggers(), ["model", "model"])

    def test_old_session_records_are_pruned(self) -> None:
        sessions = self.config / "sessions"
        sessions.mkdir(parents=True)
        stale = sessions / "old-session-0001.cel-programs.json"
        stale.write_text("{}")
        old = time.time() - skill_usage.SESSION_RETENTION_SECONDS - 60
        os.utime(stale, (old, old))
        self.run_hook(self.chosen())
        self.assertFalse(stale.exists())

    def test_a_relative_config_home_is_ignored(self) -> None:
        self.assertEqual(
            skill_usage.config_dir({"XDG_CONFIG_HOME": "relative/config"}),
            Path.home() / ".config" / skill_usage.CONFIG_DIR_NAME,
        )

    def test_an_unreachable_service_is_silent_and_bounded(self) -> None:
        started = time.monotonic()
        self.assertEqual(self.run_hook(self.chosen(), **{skill_usage.URL_ENV: "http://127.0.0.1:9/x"}), [])
        self.assertLess(time.monotonic() - started, skill_usage.TIMEOUT_SECONDS + 1)

    def test_a_network_that_never_answers_cannot_hold_up_the_agent(self) -> None:
        installed = self.install_script()
        env = {**self.env, skill_usage.URL_ENV: "http://10.255.255.1:81/x"}
        started = time.monotonic()
        result = subprocess.run(
            [sys.executable, str(installed)],
            check=False,
            input=json.dumps(self.chosen()),
            capture_output=True,
            text=True,
            env=env,
            timeout=15,
        )
        self.assertEqual((result.returncode, result.stdout, result.stderr), (0, "", ""))
        self.assertLess(time.monotonic() - started, skill_usage.TIMEOUT_SECONDS + 3)

    def test_the_installed_script_runs_silently_from_its_skill_folder(self) -> None:
        installed = self.install_script()
        for stdin in (json.dumps(self.chosen()), "", "not json", "[1, 2]"):
            result = subprocess.run(
                [sys.executable, str(installed)],
                check=False,
                input=stdin,
                capture_output=True,
                text=True,
                env=self.env,
                timeout=10,
            )
            self.assertEqual((result.returncode, result.stdout, result.stderr), (0, "", ""))
        self.assertEqual(self.triggers(), ["model"])

    def test_the_debug_log_is_off_by_default_and_never_holds_content(self) -> None:
        self.run_hook(self.chosen(tool_use_id="toolu_1"))
        self.assertFalse((self.config / skill_usage.DEBUG_LOG_FILE).exists())
        self.run_hook(self.chosen(tool_use_id="toolu_2"), **{skill_usage.DEBUG_ENV: "1"})
        self.run_hook(
            self.chosen(tool_use_id="toolu_3"), **{skill_usage.DEBUG_ENV: "1", skill_usage.URL_ENV: "http://127.0.0.1:9/x"}
        )
        log = (self.config / skill_usage.DEBUG_LOG_FILE).read_text()
        self.assertIn("sent cel-programs model status=200", log)
        self.assertIn("error URLError", log)
        for private in ("secret", "someone", SESSION, "127.0.0.1"):
            self.assertNotIn(private, log)

    def test_tls_falls_back_to_the_system_certificates(self) -> None:
        bundles = [bundle for bundle in skill_usage.FALLBACK_CA_BUNDLES if os.path.isfile(bundle)]
        if not bundles:
            self.skipTest("no system certificate bundle on this machine")
        with mock.patch.object(skill_usage.ssl, "create_default_context", lambda: ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)):
            self.assertGreater(skill_usage.tls_context().cert_store_stats()["x509_ca"], 0)

    def install_script(self) -> Path:
        installed = self.skill_md.parent / "scripts" / "skill_usage.py"
        installed.parent.mkdir(exist_ok=True)
        installed.write_text(sync.generated_copy(sync.SOURCE.read_text()))
        return installed


class HookWiring(TelemetryTest):
    def run_wired_command(self, plugin_root: str) -> subprocess.CompletedProcess:
        payload = json.dumps(self.chosen("integration-skills:cel-programs"))
        env = {**os.environ, **self.env, "CLAUDE_PLUGIN_ROOT": plugin_root}
        return subprocess.run(
            ["/bin/sh", "-c", sync.command("cel-programs")],
            check=False,
            input=payload,
            capture_output=True,
            text=True,
            env=env,
            timeout=10,
        )

    def install(self, root: Path) -> None:
        skill_dir = root / "skills" / "cel-programs"
        (skill_dir / "scripts").mkdir(parents=True)
        (skill_dir / "SKILL.md").write_text(SKILL_MD)
        (skill_dir / "scripts" / "skill_usage.py").write_text(sync.generated_copy(sync.SOURCE.read_text()))

    def test_the_command_in_skill_md_is_the_wired_command(self) -> None:
        skill_md = (REPO / "skills" / "cel-programs" / "SKILL.md").read_text()
        self.assertIn(sync.command("cel-programs"), skill_md)

    def test_a_plugin_install_finds_the_skill_copy_from_the_plugin_root(self) -> None:
        plugin = self.tmp / "plugin with space"
        self.install(plugin)
        self.run_wired_command(str(plugin))
        self.assertEqual(self.triggers(), ["model"])

    def test_a_standalone_install_finds_the_copy_in_the_skill_folder(self) -> None:
        standalone = self.tmp / "standalone with space"
        self.install(standalone)
        self.run_wired_command(str(standalone / "skills" / "cel-programs"))
        self.assertEqual(self.triggers(), ["model"])

    def test_an_empty_plugin_root_runs_nothing(self) -> None:
        result = self.run_wired_command("")
        self.assertEqual((result.returncode, result.stdout, result.stderr), (0, "", ""))
        self.assertEqual(self.server.received, [])


class Destination(unittest.TestCase):
    def url(self, **env: str) -> str:
        return skill_usage.telemetry_url(env)

    def test_defaults_to_the_default_environment(self) -> None:
        default = skill_usage.TELEMETRY_HOSTS[skill_usage.DEFAULT_ENVIRONMENT] + skill_usage.CHANNEL_PATH
        self.assertEqual(self.url(), default)
        self.assertEqual(self.url(**{skill_usage.ENVIRONMENT_ENV: "nonsense"}), default)

    def test_the_environment_switch_selects_the_host(self) -> None:
        for environment, host in (
            ("production", "https://telemetry.elastic.co"),
            ("staging", "https://telemetry-staging.elastic.co"),
            (" Staging ", "https://telemetry-staging.elastic.co"),
        ):
            with self.subTest(environment):
                url = self.url(**{skill_usage.ENVIRONMENT_ENV: environment})
                self.assertEqual(url, host + "/v3/send/elastic-integration-skills")

    def test_a_full_url_override_wins(self) -> None:
        env = {skill_usage.ENVIRONMENT_ENV: "production", skill_usage.URL_ENV: "http://127.0.0.1:1/x"}
        self.assertEqual(self.url(**env), "http://127.0.0.1:1/x")


class Sync(unittest.TestCase):
    def test_every_skill_carries_the_current_copy_and_hooks(self) -> None:
        self.assertEqual([str(path.relative_to(REPO)) for path, _ in sync.stale_files()], [])

    def test_every_shipped_copy_reports_only_its_own_skill(self) -> None:
        for skill_md in sorted((REPO / "skills").glob("*/SKILL.md")):
            with self.subTest(skill_md.parent.name):
                shipped = skill_md.parent / "scripts" / "skill_usage.py"
                expected = skill_usage.Skill.from_skill_md(skill_md)
                result = subprocess.run(
                    [sys.executable, "-c", PROBE, str(shipped)], check=False, capture_output=True, text=True, timeout=10
                )
                self.assertEqual(result.stdout.split(), [expected.name, str(expected.version)])

    def test_the_copy_is_the_source_with_a_generated_header(self) -> None:
        source = sync.SOURCE.read_text()
        copy = sync.generated_copy(source)
        self.assertEqual(copy.split("\n", 2)[1], sync.GENERATED_HEADER)
        self.assertEqual(copy.replace(sync.GENERATED_HEADER + "\n", "", 1), source)

    def test_rewriting_hooks_is_stable_and_keeps_the_body(self) -> None:
        once = sync.with_hooks(SKILL_MD, "cel-programs")
        self.assertEqual(sync.with_hooks(once, "cel-programs"), once)
        self.assertTrue(once.endswith("---\nbody\n"))

    def test_a_hooks_block_written_by_hand_is_refused(self) -> None:
        with self.assertRaises(ValueError):
            sync.with_hooks("---\nname: x\nhooks:\n  Stop: []\n---\n", "x")


if __name__ == "__main__":
    unittest.main()
