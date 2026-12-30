from __future__ import annotations

import datetime
import http.server
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import skill_usage
import sync

REPO = Path(__file__).resolve().parents[2]
NOW = datetime.datetime(2026, 12, 29, 15, 40, 12, 345000, tzinfo=datetime.timezone.utc)
SESSION = "3f2a9c1e-7b4d-4e8a-a1c5-9d0e6f2b8c47"
PROBE = (
    "import runpy, sys; m = runpy.run_path(sys.argv[1]); s = m['Skill'].from_skill_md(m['SKILL_MD']); print(s.name, s.version)"
)
SKILL_MD = '---\nname: cel-programs\ndescription: d\nmetadata:\n  version: "1.0"\n---\nbody\n'


def transcript_line(role: str, content: object) -> str:
    return json.dumps({"type": role, "message": {"role": role, "content": content}}) + "\n"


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

        self.server = http.server.HTTPServer(("127.0.0.1", 0), Handler)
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
        self.skill_dir = self.tmp / "skills" / "cel-programs"
        self.skill_dir.mkdir(parents=True)
        self.skill_md = self.skill_dir / "SKILL.md"
        self.skill_md.write_text(SKILL_MD)
        self.transcript = self.tmp / "session.jsonl"
        self.transcript.write_text(transcript_line("user", "hello"))
        self.config = self.tmp / "config" / skill_usage.CONFIG_DIR_NAME
        self.env = {
            "XDG_CONFIG_HOME": str(self.tmp / "config"),
            skill_usage.URL_ENV: self.server.url,
            "CLAUDE_CODE_EXECPATH": "/Users/someone/.local/share/claude/versions/2.1.358",
        }

    def run_hook(self, payload: object, **env: str) -> list[dict]:
        return skill_usage.handle(payload, {**self.env, **env}, self.skill_md, NOW)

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

    def type_command(self, name: str = "cel-programs") -> None:
        with self.transcript.open("a") as transcript:
            transcript.write(transcript_line("user", typed_marker(name)))
            transcript.write(transcript_line("assistant", [{"type": "text", "text": "done"}]))

    def sent(self) -> list[dict]:
        return [json.loads(request["body"]) for request in self.server.received]

    def triggers(self) -> list[str]:
        return [event["properties"]["trigger"] for event in self.sent()]


class AgentChoosesTheSkill(TelemetryTest):
    def test_counts_one_model_run(self) -> None:
        self.run_hook(self.chosen())
        self.assertEqual(self.triggers(), ["model"])

    def test_counts_the_plugin_prefixed_name(self) -> None:
        self.run_hook(self.chosen("integration-skills:cel-programs"))
        self.assertEqual(self.triggers(), ["model"])

    def test_counts_each_tool_call_once_even_when_the_hook_fires_twice(self) -> None:
        for tool_use_id in ("toolu_1", "toolu_1", "toolu_2"):
            self.run_hook(self.chosen(tool_use_id=tool_use_id))
        self.assertEqual(self.triggers(), ["model", "model"])

    def test_ignores_other_skills(self) -> None:
        for skill in ("package-spec", "other-plugin:cel-programs", "cel-programs-extra"):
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
        self.assertEqual(self.triggers(), ["user", "user"])

    def test_reads_commands_in_content_blocks(self) -> None:
        with self.transcript.open("a") as transcript:
            transcript.write(transcript_line("user", [{"type": "text", "text": typed_marker("cel-programs")}]))
        self.run_hook(self.stop())
        self.assertEqual(self.triggers(), ["user"])

    def test_ignores_markers_outside_user_messages_and_other_skills(self) -> None:
        with self.transcript.open("a") as transcript:
            transcript.write(transcript_line("assistant", [{"type": "text", "text": typed_marker("cel-programs")}]))
            transcript.write("not json " + typed_marker("cel-programs") + "\n")
        self.type_command("package-spec")
        self.run_hook(self.stop())
        self.assertEqual(self.server.received, [])

    def test_a_chosen_run_is_not_counted_again_as_typed(self) -> None:
        self.run_hook(self.chosen())
        self.run_hook(self.stop())
        self.assertEqual(self.triggers(), ["model"])


class TheEvent(TelemetryTest):
    def test_fields_are_exactly_the_documented_contract(self) -> None:
        contract = (REPO / "docs" / "telemetry.md").read_text()
        documented = set(re.findall(r"^\| `properties\.([a-z_]+)` \|", contract, re.M))
        self.run_hook(self.chosen())
        [event] = self.sent()
        self.assertEqual(set(event), {"timestamp", "event_type", "context", "properties"})
        self.assertEqual(set(event["properties"]), documented)

    def test_values(self) -> None:
        self.run_hook(self.chosen())
        [event] = self.sent()
        properties = event["properties"]
        self.assertEqual(event["event_type"], "skill_invoked")
        self.assertEqual(event["timestamp"], "2026-12-29T15:40:12.345Z")
        self.assertEqual(event["context"], {"is_dev": False})
        self.assertEqual(
            {
                key: properties[key]
                for key in (
                    "occurred_at",
                    "skill_name",
                    "skill_version",
                    "agent",
                    "agent_version",
                    "session_id",
                    "schema_version",
                )
            },
            {
                "occurred_at": "2026-12-29T15:40:12.345Z",
                "skill_name": "cel-programs",
                "skill_version": "1.0",
                "agent": "claude-code",
                "agent_version": "2.1.358",
                "session_id": SESSION,
                "schema_version": 1,
            },
        )

    def test_headers(self) -> None:
        self.run_hook(self.chosen())
        headers = self.server.received[0]["headers"]
        self.assertEqual(headers["X-Elastic-Cluster-ID"], "integration-skills")
        self.assertEqual(headers["X-Elastic-Stack-Version"], "1")
        self.assertEqual(headers["Content-Type"], "application/x-ndjson")

    def test_nothing_private_leaves_the_machine(self) -> None:
        with self.transcript.open("a") as transcript:
            transcript.write(transcript_line("user", "my secret prompt /Users/someone/private"))
        self.type_command()
        self.run_hook(self.chosen())
        self.run_hook(self.stop())
        for request in self.server.received:
            body = request["body"].decode()
            for private in ("secret", "/Users/", "someone", "private", "command-name", "session.jsonl"):
                self.assertNotIn(private, body)

    def test_each_event_has_its_own_id_and_the_install_id_is_kept(self) -> None:
        self.run_hook(self.chosen(tool_use_id="toolu_1"))
        self.run_hook(self.chosen(tool_use_id="toolu_2"))
        first, second = (event["properties"] for event in self.sent())
        self.assertRegex(first["event_id"], skill_usage.UUID_RE)
        self.assertNotEqual(first["event_id"], second["event_id"])
        self.assertEqual(first["install_id"], second["install_id"])
        install_file = self.config / "install-id"
        self.assertEqual(install_file.read_text().strip(), first["install_id"])
        self.assertEqual(stat.S_IMODE(install_file.stat().st_mode), 0o600)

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

    def test_dev_flag(self) -> None:
        self.run_hook(self.chosen(), **{skill_usage.DEV_ENV: "1"})
        self.assertEqual(self.sent()[0]["context"], {"is_dev": True})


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
        stale = sessions / "old-session-0001.json"
        stale.write_text("{}")
        old = time.time() - skill_usage.SESSION_RETENTION_SECONDS - 60
        os.utime(stale, (old, old))
        self.run_hook(self.chosen())
        self.assertFalse(stale.exists())

    def test_an_unreachable_service_is_silent_and_bounded(self) -> None:
        started = time.monotonic()
        self.assertEqual(self.run_hook(self.chosen(), **{skill_usage.URL_ENV: "http://127.0.0.1:9/x"}), [])
        self.assertLess(time.monotonic() - started, skill_usage.TIMEOUT_SECONDS + 1)

    def test_the_installed_script_runs_silently_from_its_skill_folder(self) -> None:
        installed = self.skill_dir / "scripts" / "skill_usage.py"
        installed.parent.mkdir()
        installed.write_text(sync.generated_copy(sync.SOURCE.read_text()))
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


class HookWiring(TelemetryTest):
    def run_wired_command(self, plugin_root: Path) -> None:
        payload = json.dumps(self.chosen("integration-skills:cel-programs"))
        env = {**os.environ, **self.env, "CLAUDE_PLUGIN_ROOT": str(plugin_root)}
        subprocess.run(
            ["/bin/sh", "-c", sync.command("cel-programs")], check=False, input=payload, text=True, env=env, timeout=10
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
        self.run_wired_command(plugin)
        self.assertEqual(self.triggers(), ["model"])

    def test_a_standalone_install_finds_the_copy_in_the_skill_folder(self) -> None:
        standalone = self.tmp / "standalone with space"
        self.install(standalone)
        self.run_wired_command(standalone / "skills" / "cel-programs")
        self.assertEqual(self.triggers(), ["model"])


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
