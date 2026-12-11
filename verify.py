"""Run with python verify.py. Uses a disposable SQLite database."""
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import subprocess
import sys

from fastapi.testclient import TestClient

import main
from verify_support import fixture


def verify_mcp(directory, contract):
    source = Path(directory) / "mcp-input.json"
    source.write_text(json.dumps({"version": main.latest(contract), "review": contract["reviews"][0]},
                                 ensure_ascii=False), encoding="utf-8")
    requests = [
        {"method": "initialize", "params": {"protocolVersion": "2024-11-05"}},
        {"method": "tools/list"},
        {"method": "tools/call", "params": {"name": "read_review"}},
        {"method": "tools/call", "params": {"name": "read_clause"}},
        {"method": "tools/call", "params": {"name": "read_attachment", "arguments": {"id": "A"}}},
        {"method": "tools/call", "params": {"name": "read_attachment", "arguments": {"id": "B"}}},
    ]
    stdin = "\n".join(json.dumps(dict(request, jsonrpc="2.0", id=i))
                       for i, request in enumerate(requests, 1)) + "\n"
    completed = subprocess.run([sys.executable, str(main.ROOT / "contract_mcp.py"), str(source)],
                               input=stdin, text=True, capture_output=True, check=True, timeout=10)
    replies = [json.loads(row)["result"] for row in completed.stdout.splitlines()]
    assert len(replies[1]["tools"]) == 3
    assert not replies[4]["isError"] and replies[5]["isError"]


def verify():
    with TemporaryDirectory(prefix="contract-verification-") as directory:
        main.DB = Path(directory) / "verification.sqlite3"
        users = fixture()
        with TestClient(main.app) as client:
            client = users["owner"]
            def get(key):
                response = client.get(f"/api/contracts/{key}")
                assert response.status_code == 200, response.text
                return response.json()

            def act(item, role, action, status=200, **values):
                response = users[role].post(f"/api/contracts/{item['id']}/command",
                                       json={"rev": item["rev"], "role": role, "action": action, "value": values})
                assert response.status_code == status, (action, response.status_code, response.text)
                return response.json()

            assert client.get("/api/health").json()["status"] == "ok"
            assert len(client.get("/api/contracts").json()) == 4
            service = get("HT-DEMO-001")
            service = act(service, "owner", "submit")
            service = act(service, "reviewer", "review", decision="return", clause="3", text="请核对正文和附件的验收口径")
            verify_mcp(directory, service)
            review = service["reviews"][0]["id"]
            act(service, "operator", "run", 403, mode="demo", review=review)
            service = act(service, "owner", "run", mode="fixed", review=review, proposal="")
            assert service["runs"][-1]["status"] == "failed" and len(service["versions"]) == 1
            service = act(service, "owner", "run", mode="demo", review=review)
            run = service["runs"][-1]
            assert run["status"] == "waiting" and run["evidence"][-1]["id"] == "A"
            act(service, "owner", "accept", 409, id=run["id"])
            service = act(service, "owner", "run", mode="fixed", review=review, proposal="备选")
            stale = service["runs"][-1]["id"]
            service = act(service, "reviewer", "resolve", id=run["id"],
                          proposal="甲方完成测试并签署验收报告后，方视为验收通过。")
            previous = service
            service = act(service, "owner", "accept", id=run["id"])
            assert len(service["versions"]) == 2 and act(previous, "owner", "accept", id=run["id"])["rev"] == service["rev"]
            act(service, "owner", "accept", 409, id=stale)
            service = act(service, "owner", "submit")
            service = act(service, "reviewer", "review", decision="pass")
            service = act(service, "approver", "approve")
            assert service["approvals"][0]["version"] == 2
            act(service, "owner", "sign", 409, version=1, proof="WRONG")
            service = act(service, "owner", "sign", version=2, proof="SIGN-DEMO")
            assert service["signature"]["version"] == 2
            by_kind = {o["kind"]: o for o in service["obligations"]}
            assert set(by_kind) == {"交付", "验收", "付款"}
            for item in by_kind.values():
                service = act(service, "operator", "activate", id=item["id"])
            service = act(service, "operator", "amend_due", id=by_kind["交付"]["id"], due="2027-02-01", proof="SUP-001 第 2 条")
            amended = next(o for o in get(service["id"])["obligations"] if o["id"] == by_kind["交付"]["id"])
            assert amended["deadline"] == "2027-02-01" and amended["history"][0]["old_due"] == "2027-01-15"
            payment = by_kind["付款"]["id"]
            act(service, "operator", "complete", 409, id=payment, proof="EARLY")
            service = act(service, "operator", "complete", id=by_kind["交付"]["id"], proof="DELIVERY")
            service = act(service, "operator", "return_proof", id=by_kind["验收"]["id"], proof="缺签字")
            act(service, "operator", "complete", 409, id=payment, proof="EARLY")
            acceptance = by_kind["验收"]["id"]
            act(service, "operator", "complete", 409, id=acceptance)
            act(service, "operator", "submit_rectification", 422, id=acceptance)
            service = act(service, "operator", "submit_rectification", id=acceptance, proof="已补齐签字并重新提交")
            act(service, "operator", "complete", 409, id=payment)
            service = act(service, "operator", "complete", id=acceptance)
            history = next(o["history"] for o in service["obligations"] if o["id"] == acceptance)
            assert [entry["event"] for entry in history[-3:]] == ["验收退回","提交复验","复验通过"]
            ready = next(o for o in get(service["id"])["obligations"] if o["id"] == payment)
            assert ready["display_status"] == "ready" and ready["deadline"] and ready["amount"] == "80,000"
            service = act(service, "operator", "complete", id=payment, proof="PAYMENT")
            assert act(service, "operator", "archive")["status"] == "archived"

            keys = {"HT-DEMO-002": ("标的", {"交付", "验收", "付款"}),
                    "HT-DEMO-003": ("授权", {"到期提醒", "付款"}),
                    "HT-DEMO-004": ("主体", set())}
            for key, (field, kinds) in keys.items():
                contract = get(key)
                data = client.get(f"/api/contracts/{key}/analysis").json()
                assert any(field in row["name"] for row in data["fields"])
                assert {row["kind"] for row in main.candidates(contract)} == kinds
            generic = act(get("HT-DEMO-004"), "owner", "classify", kind="generic", checks=["补充通知期限"])
            assert generic["custom_checks"] == ["补充通知期限"]
            assert client.post("/api/parse?filename=sample.txt", content="合同正文".encode(),
                               headers={"content-type": "application/octet-stream"}).json()["text"] == "合同正文"
    print("PASS: 技术服务端到端、类型配置、版本与权限、验收阻塞、补充协议、文本导入、MCP 读取与范围限制")


if __name__ == "__main__":
    verify()
