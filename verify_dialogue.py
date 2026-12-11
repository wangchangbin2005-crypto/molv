"""Conversation and business state regression checks on an isolated database."""
from pathlib import Path
from tempfile import TemporaryDirectory

from fastapi.testclient import TestClient
import main
from verify_support import fixture


def verify():
    with TemporaryDirectory(prefix="qixing-dialogue-") as temp:
        main.DB = Path(temp) / "database.sqlite3"
        clients = fixture()
        with TestClient(main.app):
            client = clients["owner"]

            def post(path, payload, status=200, actor="owner"):
                resp = clients[actor].post("/api" + path, json=payload)
                assert resp.status_code == status, (path, resp.status_code, resp.text)
                return resp.json()

            def session(contract, version):
                return "/agent/sessions/" + post("/agent/sessions", dict(contract=contract, version=version, role="owner"))["id"]

            def turn(key, message):
                return post(key + "/turns", dict(role="owner", mode="demo", message=message))["turns"][-1]

            def command(key, role, action, **value):
                contract = client.get(f"/api/contracts/{key}").json()
                return post(f"/contracts/{key}/command", dict(role=role, action=action, rev=contract["rev"], value=value), actor=role)

            key = "HT-DEMO-001"
            first = session(key, 1)
            review = turn(first, "帮我审一下这份合同，重点看验收和付款")
            assert review["task"] == "review" and review["issues"] and any(x["id"] == "A" for x in review["evidence"])
            followup = turn(first, "这条风险依据是什么？把正文与附件里的约定并排给我看。")
            assert followup["task"] == "answer" and followup["version"] == 1
            assert {x["kind"] for x in followup["evidence"]} == {"clause", "attachment"}
            full = turn(first, "请对当前版本做送审前预审，检查主要商务条款、风险和待补充材料，并引用原文依据。")
            assert full["task"] == "review"
            contract = client.get(f"/api/contracts/{key}").json()
            assert {x["id"] for x in full["evidence"] if x["kind"] == "clause"} == {
                row["id"] for row in contract["versions"][0]["clauses"]}
            denied = clients["reviewer"].get("/api" + first)
            assert denied.status_code == 404
            missing = turn(first, "请找一下第 999 条的原文")
            assert not missing["evidence"] and missing["status"] == "waiting" and not missing["model_attempted"]
            draft = turn(first, "按法务确认的口径，只改验收条款，给我看 Diff")
            assert draft["run"] and draft["status"] == "waiting"
            dec = first + "/decision"
            post(dec, dict(role="owner", turn=draft["id"]), 409)
            post(dec, dict(role="operator", turn=draft["id"], proposal="test"), 403)
            command(key, "reviewer", "resolve", id=draft["run"],
                    proposal="甲方收到部署报告后完成测试并签署验收报告，方视为通过。")
            post(dec, dict(role="owner", turn=draft["id"]))
            applied = post(dec, dict(role="owner", turn=draft["id"]))
            assert len(applied["versions"]) == 2
            assert turn(first, "请修订第 3 条")["status"] == "stale"
            command(key, "owner", "submit")
            command(key, "reviewer", "review", decision="pass")
            command(key, "approver", "approve")
            command(key, "owner", "sign", version=2, proof="CHAT-DEMO-SIGN")
            assert not turn(first, "从签署版本提取履约义务")["obligations"]
            second = session(key, 2)
            result = turn(second, "根据已签署版本，整理交付、验收和付款待办")
            assert {row["kind"] for row in result["obligations"]} == {"交付", "验收", "付款"}
            payment = next(row for row in result["obligations"] if row["kind"] == "付款")
            assert payment["version"] == 2 and payment["after"]
            command(key, "operator", "activate", id=payment["id"])
            current = client.get(f"/api/contracts/{key}").json()
            post(f"/contracts/{key}/command", dict(role="operator", action="complete", rev=current["rev"],
                                                   value=dict(id=payment["id"], proof="too-early")), 409, actor="operator")
            license_key = session("HT-DEMO-003", 1)
            license_answer = turn(license_key, "这份合同的授权范围和续约条件是什么？")
            assert {"1", "3"}.issubset({row["id"] for row in license_answer["evidence"]})
            assert "80,000" not in str(license_answer)
            assert len(client.get("/api/agent/sessions").json()) == 3
    print("PASS: multi-turn V1 evidence, isolated history, legal confirmation, idempotent V2, signed obligations and software-license scope")


if __name__ == "__main__":
    verify()
