"""Verify production identity, assignments, workflow tasks, and persisted jobs."""

from pathlib import Path
from tempfile import TemporaryDirectory

from fastapi.testclient import TestClient

import main
from job_runner import run_once
from verify_support import fixture


def verify():
    with TemporaryDirectory(prefix="contract-account-test-") as directory:
        main.DB = Path(directory) / "test.sqlite3"
        users = fixture()
        owner, legal, approver, operator, outsider = (users[k] for k in ("owner", "reviewer", "approver", "operator", "outsider"))

        def work(client):
            result = client.get("/api/workbench")
            assert result.is_success, result.text
            return result.json()

        assert TestClient(main.app).get("/api/contracts").status_code == 401
        assert outsider.get("/api/contracts").json() == []
        assert outsider.get("/api/contracts/HT-DEMO-001").status_code == 404
        assert outsider.get("/api/contracts/HT-DEMO-001/analysis").status_code == 404
        assert legal.post("/api/contracts", json={"title": "测试", "party": "甲方", "kind": "generic",
                                                "clauses": [{"id": "1", "heading": "期限", "text": "一年"}]}).status_code == 403
        template = owner.get("/api/contracts/HT-DEMO-001").json()
        result = owner.post("/api/contracts", json={"title": "正式录入验收", "party": template["party"], "kind": "service",
            "clauses": template["versions"][0]["clauses"], "attachments": template["versions"][0]["attachments"]})
        assert result.is_success, result.text
        item = result.json()
        contract = item["id"]
        assert item["demo"] is False

        def act(client, role, action, status=200, **value):
            nonlocal item
            response = client.post(f"/api/contracts/{contract}/command",
                                   json={"role": role, "action": action, "rev": item["rev"], "value": value})
            assert response.status_code == status, (action, response.text)
            if status == 200:
                item = response.json()

        act(owner, "reviewer", "review", 403, decision="pass")
        act(owner, "owner", "submit")
        assert not any(row["contract"] == contract for row in work(owner)["tasks"])
        assert any(row["contract"] == contract and row["version"] == 1 for row in work(legal)["tasks"])
        job = work(legal)["jobs"][0]
        assert job["kind"] == "review" and job["status"] == "queued"
        assert run_once(lambda job, contract: (None, "测试错误"))
        assert work(legal)["jobs"][0]["status"] == "failed"
        assert owner.post(f"/api/jobs/{job['id']}/retry").status_code == 409
        assert legal.post(f"/api/jobs/{job['id']}/retry").is_success
        assert run_once(lambda job, contract: ({"summary": "测试回执"}, ""))
        assert work(legal)["jobs"][0]["result"]["summary"] == "测试回执"
        act(legal, "reviewer", "review", decision="pass", text="已核对")
        assert any(row["contract"] == contract for row in work(approver)["tasks"])
        assert work(approver)["jobs"][0]["kind"] == "approval"
        act(approver, "approver", "return_approval", clause="1", text="补充服务范围")
        assert work(approver)["jobs"][0]["status"] == "stale"
        assert any(row["stage"] == "returned" and row["contract"] == contract for row in work(owner)["tasks"])
        batch = item["return_batches"][-1]
        original = next(c["text"] for c in item["versions"][0]["clauses"] if c["id"] == "1")
        assert batch["owner_edit"] and not any(j["kind"] == "revision" and j["version"] == 1 for j in work(owner)["jobs"])
        act(owner, "owner", "accept_return", 422, id=batch["id"], business_texts={"1":original})
        act(owner, "owner", "accept_return", id=batch["id"], business_texts={"1":"乙方提供实施与两次培训，总价人民币48,000元。"})
        assert item["versions"][-1]["return_job"] == batch["id"] and len(item["versions"]) == 2
        act(owner, "owner", "submit")
        act(legal, "reviewer", "review", decision="pass")
        act(approver, "approver", "approve", text="同意签署")
        signing_url = f"/api/contracts/{contract}/sign-links"
        def signing_request(path, **fields):
            nonlocal item
            response = owner.post(signing_url+path, json={"rev":item["rev"], "version":2, **fields})
            item = owner.get(f"/api/contracts/{contract}").json()
            return response
        links = signing_request("", names=["甲方代表","乙方旧代表"]).json()["links"]
        room = TestClient(main.app)
        data = room.post("/api/sign-room/read",json={"token":links["0"]}).json()
        signature = dict(token=links["0"],digest=data["digest"],name=data["name"],consent=True,strokes=[[(5,8),(16,20)]])
        assert room.post("/api/sign-room/sign",json=signature).json() == {"complete":False}
        item = owner.get(f"/api/contracts/{contract}").json()
        assert signing_request("/cancel").status_code == 422
        assert signing_request("/cancel",reason="对方更换代表").is_success
        assert room.post("/api/sign-room/read",json={"token":links["1"]}).status_code == 410
        assert item["events"][-1]["reason"] == "对方更换代表" and not item.get("signature")
        links = signing_request("", names=["甲方代表","乙方新代表"]).json()["links"]
        for side,name in enumerate(["甲方代表","乙方新代表"]):
            assert room.post("/api/sign-room/read",json={"token":links[str(side)]}).json()["name"] == name
        assert signing_request("/cancel").is_success
        act(owner, "owner", "sign", version=2, proof="SIGN-VERIFY")
        assert work(operator)["jobs"][0]["version"] == 2
        assert any(row["version"] == 2 and row["contract"] == contract for row in work(operator)["tasks"])
        assert item["events"][-1]["user_id"] == owner.get("/api/auth/me").json()["id"]
        cookie = owner.cookies.get("contract_session")
        assert owner.post("/api/auth/logout").is_success
        assert TestClient(main.app, cookies={"contract_session": cookie}).get("/api/auth/me").status_code == 401
    print("PASS: real sessions, contract isolation, persisted tasks, AI retry and version invalidation")


if __name__ == "__main__":
    verify()
