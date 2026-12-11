import json
import os
import sys
from pathlib import Path

from deepseek_harness import DeepSeekHarness

source = Path(sys.argv[1]).resolve()
task = json.loads(source.read_text(encoding="utf-8"))
root = source.parent
workspace = root / "workspace"
workspace.mkdir()
patch = root / "contract.patch.yml"
# JSON is valid YAML. The MCP section follows the upstream Python runtime smoke.
patch.write_text(json.dumps([
    *({"id": row, "disabled": True} for row in (
        "persistent-pwsh", "persistent-bash", "tool-fs", "tool-working-directory", "mcp-resources",
    )),
    *([] if task.get("purpose") in {"draft", "intake", "refine", "batch_revision"} else [{"insert": [{"id": "contract-mcp", "name": "@deepseek-ai/dsh-mcp-client", "config": {
        "serverName": "contract", "transport": "stdio", "command": sys.executable,
        "args": [str(Path(__file__).with_name("contract_mcp.py")), str(source)],
        "failOnStartupError": True, "reconnect": {"enabled": False},
    }}]}]),
]), encoding="utf-8")

from contract_prompt import build
prompt_file = Path(__file__).with_name("agent_system.md")
prompt_input = build(task)
profile_settings = []
if task.get("purpose") == "dialogue":
    profile_settings.append({"id": "system-prompt", "config": {
        "includeHarnessIdentity": False, "includeRuntimeContext": False,
        "personaPrefix": prompt_file.read_text(encoding="utf-8"),
    }})
    patch.write_text(json.dumps(json.loads(patch.read_text(encoding="utf-8")) + profile_settings), encoding="utf-8")
with DeepSeekHarness(
    dsh_home=str(root / "home"), cwd=str(workspace), profile="sdk-minimal",
    patches=(str(patch),), provider="deepseek-official",
    model=os.environ.get("DSH_MODEL") or "deepseek-v4-flash",
    max_tokens=8192 if task.get("purpose") in {"intake", "batch_revision"} else 4096,
) as harness:
    result = harness.run(prompt_input, session_id=task["id"])
print(json.dumps({"text": result.final_response, "session": result.session_id, "finish": result.finish_reason}, ensure_ascii=True))
