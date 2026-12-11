"""Exercise the real Harness runtime and MCP tools with a loopback model fixture."""
import json
import os
import subprocess
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
from unittest.mock import patch

from catalog import SAMPLES
from harness_bridge import run_harness


class ModelFixture(BaseHTTPRequestHandler):
    calls = []
    dialogue = False
    intake = False

    def do_POST(self):
        if not self.path.endswith("/messages"):
            self.send_error(404)
            return
        request = json.loads(self.rfile.read(int(self.headers["content-length"])))
        step = len(self.calls)
        names = {item["name"] for item in request.get("tools", [])}
        if step == 0 and not self.intake:
            allowed = ("read_review", "read_clause", "read_attachment")
            if len(names) != len(allowed) or any(not name.endswith(allowed) for name in names):
                self.send_error(400, "unexpected tool roster: " + ",".join(sorted(names)))
                return
            system_parts = [request.get("system")] + [item.get("content") for item in request.get("messages", [])
                                                       if item.get("role") == "system"]
            if self.dialogue and "你是契行合同智能体" not in json.dumps(system_parts, ensure_ascii=False):
                print("Local fixture prompt shape:", list(request), str(system_parts)[:350], file=sys.stderr)
                self.send_error(400, "contract system prompt missing")
                return
        sequence = [] if self.intake else ["read_review", "read_clause", "read_attachment"]
        if step == 2 and not self.intake:
            messages = json.dumps(request.get("messages"), ensure_ascii=False)
            if "附件 A" not in messages:
                self.send_error(400, "clause output did not include the attachment reference")
                return
        if step < len(sequence):
            name = next((n for n in names if n.endswith(sequence[step])), None)
            if not name:
                self.send_error(400, "contract tool was not advertised")
                return
            block = {"type": "tool_use", "id": f"contract-smoke-{step}", "name": name, "input": {}}
            args = {"id": "A"} if step == 2 else {"id": "3"} if step == 1 and self.dialogue else {}
            delta = {"type": "input_json_delta", "partial_json": json.dumps(args)}
            stop = "tool_use"
        else:
            if not self.intake and "方视为验收通过" not in json.dumps(request.get("messages"), ensure_ascii=False):
                self.send_error(400, "attachment evidence missing")
                return
            block = {"type": "text", "text": ""}
            answer = {"summary": "验收口径冲突，需人工确认", "citations": [{"kind": "clause", "id": "3"}, {"kind": "attachment", "id": "A"}],
                      "issues": [], "replacement": "", "needs_review": True, "missing": []} if self.dialogue else {
                          "clause": "3", "proposal": "", "needs_review": True}
            if self.intake:
                if names or "技术服务" not in json.dumps(request.get("messages"), ensure_ascii=False):
                    self.send_error(400, "intake should have the business request and no tools")
                    return
                answer = {"title": "技术服务合同", "party": "甲公司", "kind": "service", "missing": [],
                          "text": "第1条 范围\n应按要求完成系统部署。"}
            delta = {"type": "text_delta", "text": json.dumps(answer)}
            stop = "end_turn"
        self.calls.append(step)
        events = [
            {"type": "message_start", "message": {"id": f"msg-{step}", "type": "message", "role": "assistant",
             "model": "deepseek-v4-flash", "content": [], "stop_reason": None,
             "usage": {"input_tokens": 1, "output_tokens": 0}}},
            {"type": "content_block_start", "index": 0, "content_block": block},
            {"type": "content_block_delta", "index": 0, "delta": delta},
            {"type": "content_block_stop", "index": 0},
            {"type": "message_delta", "delta": {"stop_reason": stop}, "usage": {"output_tokens": 1}},
            {"type": "message_stop"},
        ]
        body = "".join(f"event: {event['type']}\ndata: {json.dumps(event)}\n\n" for event in events).encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def run():
    base = Path(__file__).resolve().parent
    _, _, _, clauses, attachments = SAMPLES[0]
    rows = lambda values: [dict(id=i, heading=h, text=t) for i, h, t in values]
    payload = {"id": "contract-smoke", "version": {"number": 1, "clauses": rows(clauses),
               "attachments": rows(attachments)}, "review": {"clause": "3", "text": "核对正文与验收附件"}}
    with TemporaryDirectory(prefix="contract-sdk-check-") as directory:
        with ThreadingHTTPServer(("127.0.0.1", 0), ModelFixture) as server:
            thread = Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                path = Path(directory) / "input.json"
                path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
                env = dict(os.environ, DEEPSEEK_API_KEY="loopback-fixture",
                           DEEPSEEK_BASE_URL=f"http://127.0.0.1:{server.server_port}",
                           DSH_MODEL="deepseek-v4-flash", PYTHONUTF8="1")
                result = subprocess.run([sys.executable, str(base / "harness_worker.py"), str(path)],
                                        env=env, cwd=directory, text=True, encoding="utf-8",
                                        capture_output=True, timeout=90)
                if result.returncode:
                    raise RuntimeError(result.stderr[-3500:])
                response = json.loads(result.stdout)
                calls_path = path.with_name("calls.json")
                assert calls_path.exists(), (response, result.stderr[-2000:])
                calls = json.loads(calls_path.read_text(encoding="utf-8"))
                assert [x["tool"] for x in calls if x["ok"]] == ["read_review", "read_clause", "read_attachment"]
                assert ModelFixture.calls == [0, 1, 2, 3]
                assert json.loads(response["text"])["needs_review"]
                ModelFixture.calls.clear()
                with patch.dict(os.environ, {key: env[key] for key in ("DEEPSEEK_API_KEY", "DEEPSEEK_BASE_URL", "DSH_MODEL")}):
                    run_state = {"id": "business-smoke", "evidence": [], "events": [], "proposal": "", "error": ""}
                    result = run_harness(run_state, payload["version"], payload["review"])
                assert result["status"] == "waiting" and result["session"] == "business-smoke", result
                assert [item["kind"] for item in result["evidence"]] == ["clause", "attachment"], result
                ModelFixture.calls.clear()
                ModelFixture.dialogue = True
                from assistant_engine import intake, offline, with_harness
                version = payload["version"]
                plan = dict(task="review", actor="owner", message="审查验收", rows=[version["clauses"][2]],
                            attachments=version["attachments"], missing=[], target=None, agreed="", explicit="")
                with patch.dict(os.environ, {key: env[key] for key in ("DEEPSEEK_API_KEY", "DEEPSEEK_BASE_URL", "DSH_MODEL")}):
                    response = with_harness(plan, version, {"id": "chat-smoke", "contract": "demo", "turns": []},
                                            offline(plan, False, [], ["验收"]), "fixture")
                assert response["status"] == "waiting", (response, ModelFixture.calls)
                assert [item["kind"] for item in response["evidence"]] == ["clause", "attachment"]
                ModelFixture.calls.clear()
                ModelFixture.intake = True
                with patch.dict(os.environ, {key: env[key] for key in ("DEEPSEEK_API_KEY", "DEEPSEEK_BASE_URL", "DSH_MODEL")}):
                    prepared = intake("draft", "与甲公司签技术服务合同", "")
                assert prepared["kind"] == "service" and len(ModelFixture.calls) == 1
                print("PASS: real Harness intake, LangGPT system prompt, MCP tool calls and version-bound citations")
            finally:
                server.shutdown()
                thread.join(timeout=5)


if __name__ == "__main__":
    run()
