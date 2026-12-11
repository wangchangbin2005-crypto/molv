"""Task-scoped stdio MCP server. Each invocation receives one authorized snapshot."""
import json
import re
import sys
from pathlib import Path

source = Path(sys.argv[1])
task = json.loads(source.read_text(encoding="utf-8"))
version = task["version"]
dialogue = task.get("purpose") == "dialogue"
review = task["context"] if dialogue else task["review"]
clause = None if dialogue else next(row for row in version["clauses"] if row["id"] == review["clause"])
calls = []
schema = {"type": "object", "properties": {}, "additionalProperties": False}
tools = [
    {"name": "read_review", "description": "读取本任务绑定的退回意见", "inputSchema": schema},
    {"name": "read_clause", "description": "读取已授权的合同版本和目标条款", "inputSchema": schema},
    {"name": "read_attachment", "description": "读取目标条款明确引用的附件", "inputSchema": {
        "type": "object", "properties": {"id": {"type": "string"}}, "required": ["id"], "additionalProperties": False}},
]
if dialogue:
    tools[0]["description"] = "读取本次任务上下文和用户需求，并取得允许读取的条款编号"
    tools[1]["inputSchema"] = {"type": "object", "properties": {"id": {"type": "string"}},
                              "required": ["id"], "additionalProperties": False}


def call(name, args):
    if name == "read_review" and not args:
        if dialogue:
            return dict(review, available_clauses=[{"id": row["id"], "heading": row["heading"]}
                         for row in version["clauses"]]), None
        return review, None
    if name == "read_clause":
        selected = next((row for row in version["clauses"] if row["id"] == args.get("id")), None) if dialogue else clause if not args else None
        if selected:
            return {"version": version["number"], **selected}, dict(
                kind="clause", id=selected["id"], title=selected["heading"], text=selected["text"])
    if name == "read_attachment" and set(args) == {"id"}:
        selected = str(args["id"]).casefold()
        sources = [entry["evidence"]["text"] for entry in calls if entry.get("evidence") and entry["evidence"]["kind"] == "clause"] if dialogue else [clause["text"]]
        refs = {ref.casefold() for text in sources for ref in re.findall(r"附件\s*([A-Za-z0-9]+)", text)}
        if selected in refs:
            for row in version["attachments"]:
                if row["id"].casefold() == selected:
                    return row, dict(kind="attachment", id=row["id"], title=row["heading"], text=row["text"])
    raise ValueError("请求不属于当前任务的已授权资料")


for line in sys.stdin:
    request = json.loads(line)
    if "id" not in request:
        continue
    method, args = request.get("method"), request.get("params", {})
    response = {"jsonrpc": "2.0", "id": request["id"]}
    if method == "initialize":
        response["result"] = {"protocolVersion": args["protocolVersion"], "capabilities": {"tools": {"listChanged": False}},
                              "serverInfo": {"name": "contract-workbench", "version": "1.0.0"}}
    elif method == "tools/list":
        response["result"] = {"tools": tools}
    elif method == "tools/call":
        name = str(args.get("name", ""))
        entry = dict(tool=name, ok=False)
        try:
            if len(calls) >= 8:
                raise ValueError("本任务已达到工具调用上限")
            value, evidence = call(name, args.get("arguments", {}))
            entry.update(ok=True, outcome="成功", evidence=evidence)
        except (ValueError, TypeError) as exc:
            value = {"error": str(exc)}
            entry["outcome"] = str(exc)
        if len(calls) < 9:
            calls.append(entry)
            source.with_name("calls.json").write_text(json.dumps(calls, ensure_ascii=False), encoding="utf-8")
        response["result"] = {"isError": not entry["ok"], "content": [{"type": "text", "text": json.dumps(value, ensure_ascii=False)}]}
    else:
        response["error"] = {"code": -32601, "message": "Method not found"}
    print(json.dumps(response, ensure_ascii=True), flush=True)
