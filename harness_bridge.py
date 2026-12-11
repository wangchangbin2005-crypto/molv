"""Run DeepSeek Harness in an isolated subprocess with read-only contract tools."""
import json
import re
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
import model_settings


def run_harness(run, version, review):
    if not model_settings.configuration()[0] or not model_settings.sdk_available():
        return dict(run, status="failed", error="真实 Harness 需要安装 SDK 并设置 DEEPSEEK_API_KEY")
    root = Path(__file__).resolve().parent
    with TemporaryDirectory(prefix="contract-dsh-") as directory:
        sandbox = Path(directory)
        input_path = sandbox / "input.json"
        input_path.write_text(json.dumps({"version": version, "review": review, "id": run["id"],
                                         "purpose": run.get("purpose", "revision")}, ensure_ascii=False), encoding="utf-8")
        try:
            result = subprocess.run([sys.executable, str(root / "harness_worker.py"), str(input_path)],
                                    cwd=sandbox, env=model_settings.runtime_environment(), capture_output=True,
                                    check=True, timeout=90, encoding="utf-8")
            response = json.loads(result.stdout)
            calls = json.loads((sandbox / "calls.json").read_text(encoding="utf-8"))
            run["events"] = [dict(tool=call["tool"], outcome=call["outcome"]) for call in calls]
            run["session"] = response["session"]
            required = {"read_review", "read_clause"}
            if not required.issubset({call["tool"] for call in calls if call["ok"]}):
                raise ValueError("missing contract tool calls")
            if response["finish"] != "stop" and response["finish"] not in {"completed", "end_turn", None}:
                raise ValueError("runtime did not complete")
            output = json.loads(re.sub(r"^\s*```(?:json)?\s*|\s*```\s*$", "", response["text"]))
            if output.get("clause") != review["clause"]:
                raise ValueError("wrong clause")
            # Evidence is derived from successful host-side reads, never from model-supplied quotes.
            seen = set()
            for call in calls:
                hit = call.get("evidence")
                if hit and (hit["kind"], hit["id"]) not in seen:
                    if not any(e["kind"] == hit["kind"] and e["id"] == hit["id"] for e in run["evidence"]):
                        run["evidence"].append(hit)
                    seen.add((hit["kind"], hit["id"]))
            proposal = output.get("proposal")
            if not isinstance(proposal, str) or len(proposal) > 100000:
                raise ValueError("invalid proposal")
            run["proposal"] = proposal.strip()
            needs_review = bool(output.get("needs_review")) or not run["proposal"]
            if re.search(r"附件\s*[A-Za-z0-9]+", run["evidence"][0]["text"]):
                if not any(x["kind"] == "attachment" for x in run["evidence"]):
                    needs_review = True
            run["status"] = "waiting" if needs_review else "ready"
            run["error"] = "请法务核实证据和改写口径" if needs_review else ""
        except (OSError, subprocess.SubprocessError, ValueError, TypeError, KeyError, AttributeError):
            run.update(status="failed", error="Harness 执行失败、超时或未返回可核对的工具证据，请重试或转人工")
    return run
