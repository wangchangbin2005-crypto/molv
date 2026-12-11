"""Verify the agent workflow with deterministic model results and a temporary database."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import main
from job_runner import run_once
from verify_support import fixture


def verify():
    draft = """第1条 交付
乙方提交部署报告。

第2条 验收
收到部署报告即视为通过。

第3条 付款
甲方在验收通过后30日内支付人民币 10,000 元。乙方另行提交结算资料。"""
    generated = {"title": "技术服务合同", "party": "甲公司", "kind": "service", "text": draft, "missing": []}
    with TemporaryDirectory() as directory:
        main.DB = Path(directory) / "workflow.sqlite3"
        users = fixture()
        owner, legal, approver, operator = (users[role] for role in ("owner", "reviewer", "approver", "operator"))
        with patch.object(main.agent, "modes", return_value={"online": True}), patch.object(main.agent, "intake", return_value=generated):
            response = owner.post("/api/contracts/intake", json={"brief": "与甲公司签订技术服务合同"})
            assert response.is_success, response.text
            parsed = response.json()
            response = owner.post("/api/contracts/intake", json={"source": draft.replace("10,000", "20,000")})
            assert "20,000" in response.json()["clauses"][-1]["text"]
        item = owner.post("/api/contracts", json=dict(parsed, agent_intake=True)).json()
        key = item["id"]
        base = f"/api/contracts/{key}"

        def act(role, action, status=200, **value):
            nonlocal item
            response = users[role].post(base + "/command",
                json={"role":role, "action":action, "rev":item["rev"], "value":value})
            assert response.status_code == status, (action, response.text)
            if response.is_success:
                item = response.json()

        def result_for(role, kind):
            return next(job for job in users[role].get("/api/workbench").json()["jobs"]
                        if job["kind"] == kind and job["contract"] == key and job["status"] == "done")

        def result(job, contract):
            version = contract["versions"][-1]
            ending = "甲方测试并签署书面验收报告后，方视为验收通过。"
            evidence = [{"kind":"clause", "id":c["id"], "title":c["heading"], "text":c["text"]} for c in version["clauses"]]
            base = {"status":"done", "summary":"测试结果", "evidence":evidence, "calls":[], "issues":[], "obligations":[]}
            if job["kind"] == "revision":
                review = contract["reviews"][-1]
                base.update(target="2", review=review["id"], proposal=ending)
                if "guidance" not in review:
                    base.update(status="waiting", proposal="")
            if job["kind"] == "obligations":
                names = {"交付":"成果交付","验收":"里程碑验收","付款":"分期付款"}
                base.update(extracted=[{"kind":names[c["heading"]],"clause":c["id"],"quote":c["text"].split("。")[0]+"。"} for c in version["clauses"]])
            return base, ""

        assert not run_once(result)
        act("owner", "submit")
        assert run_once(result)
        act("reviewer", "review", decision="return", clause="2", text="验收条件不明确")
        assert run_once(result)
        revision = result_for("owner", "revision")["id"]
        act("owner", "open_prepared_revision", id=revision)
        waiting = item["runs"][-1]["id"]
        act("reviewer", "resolve_source", id=waiting, kind="clause", source="2")
        assert run_once(result)
        act("owner", "open_prepared_revision", id=revision)
        act("owner", "accept", id=item["runs"][-1]["id"])
        assert len(item["versions"]) == 2
        act("owner", "submit")
        assert run_once(result)
        act("reviewer", "review", decision="pass")
        assert run_once(result)
        act("approver", "approve")
        act("owner", "sign", 422, version=2, proof="fake number")
        signed = owner.post(base + "/proof-files?filename=signed.pdf", content=b"signed evidence").json()
        act("owner", "sign", version=2, file_id=signed["id"])
        assert not item["obligations"] and run_once(result)
        assert operator.get(base + "/proof-files/" + signed["id"]).content == b"signed evidence"
        assert users["outsider"].get(base + "/proof-files/" + signed["id"]).status_code == 404
        job = result_for("operator", "obligations")
        act("operator", "import_obligations", id=job["id"])
        by_kind = {x["kind"]: x for x in item["obligations"]}
        assert by_kind["分期付款"]["amount"] == "10,000" and by_kind["分期付款"]["after"] == by_kind["里程碑验收"]["id"]
        for name in ("成果交付", "里程碑验收", "分期付款"):
            act("operator", "activate", id=by_kind[name]["id"])
        act("operator", "complete", 409, id=by_kind["分期付款"]["id"])
        for name in ("成果交付", "里程碑验收", "分期付款"):
            attached = operator.post(base + "/proof-files?filename=evidence.pdf", content=name.encode()).json()
            act("operator", "complete", id=by_kind[name]["id"], file_id=attached["id"])
        act("operator", "archive")
        assert item["status"] == "archived"
        from uuid import uuid4
        submission = dict(parsed, agent_intake=True, request_id=str(uuid4()), missing=["核对开票信息"])
        first = owner.post("/api/contracts/submit", json=submission)
        assert first.is_success, first.text
        sent = first.json()
        assert sent["status"] == "review" and sent["submitted"] == 1
        assert sent["versions"][0]["intake_missing"] == ["核对开票信息"]
        assert owner.post("/api/contracts/submit", json=submission).json()["id"] == sent["id"]
        assert legal.post("/api/contracts/submit", json=submission).status_code == 403
        desk = legal.get("/api/workbench").json()
        assert len([task for task in desk["tasks"] if task["contract"] == sent["id"] and task["version"] == 1]) == 1
        assert len([job for job in desk["jobs"] if job["contract"] == sent["id"] and job["kind"] == "review"]) == 1
    print("PASS: direct legal submission, legacy drafts, retry, role boundary, V2, signing and fulfillment")


if __name__ == "__main__":
    verify()
