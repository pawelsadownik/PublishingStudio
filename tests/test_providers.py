import base64
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from io import BytesIO
import json
import os
from pathlib import Path
import subprocess
from threading import Thread
from time import sleep
import unittest
from unittest.mock import patch

from PIL import Image

from kdp_studio import providers


PNG_B64 = "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAACklEQVR4nGNgAAIAAAUAAen63NgAAAAASUVORK5CYII="


@contextmanager
def endpoint():
    class LocalAdapterEndpoint(BaseHTTPRequestHandler):
        requests = []

        def log_message(self, *_):
            pass

        def do_POST(self):
            incoming = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            self.requests.append((self.path, incoming, self.headers))
            status, outgoing = 200, {}
            if self.path == "/timeout":
                sleep(0.35)
                outgoing = {"text": "OK"}
            elif self.path == "/bad-key":
                status = 401
                outgoing = {"error": self.headers.get("Authorization")}
            elif self.path == "/broken":
                status, outgoing = 200, ["wrong shape"]
            elif self.path == "/redirect":
                self.send_response(307)
                self.send_header("Location", "/custom")
                self.end_headers()
                return
            elif self.path == "/v1/chat/completions":
                outgoing = {"choices": [{"message": {"content": "OpenAI OK"}, "finish_reason": "stop"}]}
            elif self.path == "/v1/images/generations":
                outgoing = {"data": [{"b64_json": PNG_B64}]}
            elif self.path.startswith("/v1beta/models/"):
                image = incoming.get("generationConfig", {}).get("responseModalities")
                parts = [{"thought": True, "text": "omit me"},
                         {"inlineData": {"mimeType": "image/png", "data": PNG_B64}}
                         if image else {"text": "Gemini OK"}]
                outgoing = {"candidates": [{"content": {"parts": parts}, "finishReason": "STOP"}]}
            elif self.path == "/custom":
                outgoing = {"image_base64": PNG_B64} if incoming["task"] == "images" else {"text": "Custom OK"}
            else:
                status, outgoing = 404, {}
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            try:
                self.wfile.write(json.dumps(outgoing).encode("utf-8"))
            except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
                pass

    with ThreadingHTTPServer(("127.0.0.1", 0), LocalAdapterEndpoint) as server:
        worker = Thread(target=server.serve_forever, daemon=True)
        worker.start()
        try:
            yield f"http://127.0.0.1:{server.server_port}", LocalAdapterEndpoint.requests
        finally:
            server.shutdown()
            worker.join()


class ProviderTests(unittest.TestCase):
    def setUp(self):
        self.directory = self.enterContext(providers.temporary_workspace("kdp-provider-test-"))
        self.registry = providers.ProviderRegistry(self.directory)

    def test_agy_reads_an_image_artifact_only_from_its_own_conversation(self):
        current = "77cd88e1-9fd6-40fe-ad89-f1ed0200bc62"
        brain = self.directory / ".gemini" / "antigravity-cli" / "brain"
        artifact = brain / current
        artifact.mkdir(parents=True)
        other = brain / "77cd88e1-9fd6-40fe-ad89-f1ed0200bc63"
        other.mkdir()
        out = BytesIO()
        Image.new("L", (4, 4), 255).save(out, format="PNG")
        blob = out.getvalue()
        (other / "studio_illustration_1.png").write_bytes(blob)
        response = {"conversation_id": current, "response": str(other / "studio_illustration_1.png")}
        with patch.object(Path, "home", return_value=self.directory):
            with self.assertRaises(providers.ProviderError) as caught:
                providers._agy_image(response, self.directory)
            self.assertEqual(caught.exception.code, "missing_image")
            (artifact / "studio_illustration_2.png").write_bytes(blob)
            self.assertEqual(providers._agy_image(response, self.directory), blob)

    def test_explicit_demo_but_missing_route_reports_error(self):
        with self.assertRaises(providers.ProviderError) as caught:
            self.registry.generate("audit", "test", demo="sample")
        self.assertEqual(caught.exception.code, "no_provider")
        self.registry.route("audit", "demo")
        self.assertEqual(self.registry.generate("audit", "test", demo=lambda: "sample"), "sample")
        self.assertEqual(self.registry.test("demo", "audit")["state"], "demo")
        self.registry.route("audit", None)
        self.assertIsNone(self.registry.view()["routes"]["audit"])

    def test_openai_protocol_and_independent_routes(self):
        with endpoint() as (base, requests):
            entry = self.registry.save({"kind": "openai", "endpoint": base + "/v1"})
            self.registry.route("writing", entry["id"], "writing-model")
            self.registry.route("images", entry["id"], "picture-model")
            self.assertEqual(self.registry.generate("writing", "tekst ćwiczenia"), "OpenAI OK")
            self.assertEqual(self.registry.generate("images", "cover"), base64.b64decode(PNG_B64))
            self.assertIsNone(self.registry.view()["routes"]["audit"])
            self.assertEqual(requests[0][1]["model"], "writing-model")
            self.assertEqual(requests[0][1]["messages"][0]["content"], "tekst ćwiczenia")
            self.assertEqual(requests[1][1]["model"], "picture-model")
            status = self.registry.test(entry["id"], "images", "picture-model")
            self.assertEqual(status["state"], "verified")
        saved = providers.ProviderRegistry(self.directory)
        self.assertEqual(saved.selected("images")["model"], "picture-model")
        entry = next(item for item in saved.view()["providers"] if item["id"] == entry["id"])
        self.assertEqual(entry["status"]["images"]["state"], "verified")

    def test_custom_http_contract_errors_and_redirect(self):
        with endpoint() as (base, requests):
            config = {"kind": "custom", "default_models": dict.fromkeys(providers.TASKS, "local-model")}
            entry = self.registry.save({**config, "endpoint": base + "/custom"})
            self.assertEqual(self.registry.generate("audit", "audit", provider_id=entry["id"],
                                                    schema={"type": "object"}), "Custom OK")
            self.assertEqual(requests[0][1], {"task": "audit", "model": "local-model", "prompt": "audit",
                                             "schema": {"type": "object"}})
            self.assertEqual(self.registry.generate("images", "cover", provider_id=entry["id"]),
                             base64.b64decode(PNG_B64))
            for path, code in (("/bad-key", "auth_required"), ("/timeout", "timeout"),
                               ("/broken", "invalid_response"), ("/redirect", "bad_request")):
                current = self.registry.save({**config, "id": entry["id"], "endpoint": base + path,
                                              "timeout": 0.1})
                self.assertEqual(current["status"]["writing"]["state"], "unverified")
                status = self.registry.test(entry["id"], "writing")
                self.assertEqual(status["state"], "error", status)
                self.assertEqual(status["code"], code, status)
            self.assertEqual(sum(call[0] == "/custom" for call in requests), 2)

    @unittest.skipUnless(os.name == "nt", "Windows DPAPI")
    def test_gemini_protocol_dpapi_and_secret_filtering(self):
        key = "test-dpapi-not-a-real-api-key"
        with endpoint() as (base, requests), patch.object(providers, "GEMINI_ENDPOINT", base + "/v1beta"):
            record = self.registry.save({"kind": "gemini", "api_key": key})
            self.assertTrue(record["has_key"])
            self.registry.route("writing", record["id"])
            self.registry.route("images", record["id"])
            schema = {"type": "object", "properties": {"title": {"type": "string"}}}
            self.assertEqual(self.registry.generate("writing", "Gemini", schema=schema), "Gemini OK")
            self.assertEqual(self.registry.generate("images", "Gemini"), base64.b64decode(PNG_B64))
            self.assertEqual(requests[0][2]["x-goog-api-key"], key)
            self.assertEqual(requests[0][1]["generationConfig"]["responseJsonSchema"], schema)
            self.assertTrue(requests[1][0].endswith("gemini-3.1-flash-image:generateContent"))
            self.assertEqual(requests[1][1]["generationConfig"]["responseModalities"], ["TEXT", "IMAGE"])
            local = self.registry.save({"kind": "custom", "endpoint": base + "/bad-key",
                                        "default_models": {"writing": "local"}}, key)
            rejection = self.registry.test(local["id"], "writing")
            self.assertEqual(rejection["code"], "auth_required")
            self.assertNotIn(key, json.dumps(rejection))
            self.assertEqual(requests[-1][2]["Authorization"], f"Bearer {key}")
            changed = self.registry.save({"id": local["id"], "endpoint": base + "/custom"})
            self.assertFalse(changed["has_key"])
            self.assertEqual(self.registry.test(local["id"], "writing")["state"], "verified")
            self.assertNotIn("Authorization", requests[-1][2])
        self.assertNotIn(key, json.dumps(self.registry.view()))
        self.assertNotIn(key, (self.directory / "providers.json").read_text(encoding="utf-8"))
        encrypted = (self.directory / "credentials" / f"{record['id']}.dpapi").read_bytes()
        self.assertNotIn(key.encode(), encrypted)
        self.assertEqual(providers.ProviderRegistry(self.directory)._credentials.get(record["id"]), key)

    def test_agy_headless_flags_schema_auth_status_and_timeout(self):
        fake = self.directory / "agy.exe"
        fake.touch()
        self.registry.save({"id": "agy", "executable": str(fake), "timeout": 1})
        self.registry.route("audit", "agy", "my-model")
        prompt = "żółć" * 10000

        def simulated_cli(command, **options):
            self.assertEqual(command[0], str(fake))
            self.assertFalse(options["shell"])
            self.assertNotIn("--dangerously-skip-permissions", command)
            self.assertIn("--sandbox", command)
            self.assertIn("--disable-slash-commands", command)
            self.assertEqual(options["env"]["AGY_CLI_NONINTERACTIVE_HEADLESS"], "1")
            self.assertNotIn("AGY_CLI_INTERACTIVE_HEADLESS", options["env"])
            self.assertEqual(command[command.index("--model") + 1], "my-model")
            self.assertEqual(command[command.index("--output-format") + 1], "stream-json")
            session = json.loads(Path(command[command.index("--settings") + 1]).read_text())
            self.assertEqual(session["toolPermission"], "strict")
            self.assertIn("command(*)", session["permissions"]["deny"])
            self.assertEqual(options["cwd"].parent, self.directory.parent)
            self.assertIn(prompt, json.loads(options["input"])["message"]["content"])
            output = {"event": "result", "result": {"status": "SUCCESS", "structured_output": {"ok": True}}}
            return subprocess.CompletedProcess(command, 0, json.dumps(output), "")

        with patch.object(providers.subprocess, "run", side_effect=simulated_cli):
            self.assertEqual(json.loads(self.registry.generate("audit", prompt, schema={"type": "object"})),
                             {"ok": True})

        cases = [
            (subprocess.CompletedProcess([], 1, "", "authentication required"), "auth_required"),
            (subprocess.CompletedProcess([], 0, '{"event":"result","result":{"status":"WAITING"}}', ""),
             "cli_status"),
            (subprocess.TimeoutExpired("agy", 1), "timeout"),
        ]
        for result, code in cases:
            options = {"side_effect": result} if isinstance(result, Exception) else {"return_value": result}
            with patch.object(providers.subprocess, "run", **options):
                self.assertEqual(self.registry.test("agy", "audit", "my-model")["code"], code)

    def test_agy_failed_token_refresh_is_a_network_error(self):
        fake = self.directory / "agy.exe"
        fake.touch()
        self.registry.save({"id": "agy", "executable": str(fake)})

        def oauth_after_network_error(command, **options):
            (options["cwd"] / "agy.log").write_text(
                "keyringAuth: token validation failed due to network error: proxyconnect tcp\n",
                encoding="utf-8",
            )
            return subprocess.CompletedProcess(command, 1, "", "Authentication required. https://example.invalid/?code=sensitive")

        with patch.object(providers.subprocess, "run", side_effect=oauth_after_network_error):
            status = self.registry.test("agy", "writing")
        self.assertEqual(status["code"], "network")
        self.assertNotIn("sensitive", json.dumps(self.registry.view()))

    def test_agy_live_catalog_keeps_saved_model_route(self):
        executable = self.directory / "agy.exe"
        executable.touch()
        self.registry.save({"id": "agy", "executable": str(executable)})
        self.registry.route("writing", "agy")

        def fake_models(command, **options):
            self.assertEqual(command[1:], ["models"])
            self.assertEqual(options["env"]["AGY_CLI_NONINTERACTIVE_HEADLESS"], "1")
            self.assertFalse(options["shell"])
            return subprocess.CompletedProcess(command, 0, "Fetching available models...\nmodel-a\tModel A\nmodel-b\tModel B\n", "")

        with patch.object(providers.subprocess, "run", side_effect=fake_models):
            catalog = self.registry.catalog("agy", "writing")
        self.assertEqual(catalog["test"]["state"], "verified")
        self.assertEqual([model["id"] for model in catalog["models"]], ["model-a", "model-b"])
        self.assertEqual(self.registry.selected("writing")["model"], "")

    def test_temporary_workspace_retries_windows_file_lock(self):
        cleanup = providers.shutil.rmtree
        attempts = 0

        def transient_lock(path):
            nonlocal attempts
            attempts += 1
            if attempts == 1:
                raise PermissionError("Temporary directory is still in use.")
            cleanup(path)

        with patch.object(providers.shutil, "rmtree", side_effect=transient_lock):
            with providers.temporary_workspace("kdp-provider-retry-") as directory:
                self.assertTrue(directory.is_dir())
        self.assertEqual(attempts, 2)
        self.assertFalse(directory.exists())


if __name__ == "__main__":
    unittest.main()
