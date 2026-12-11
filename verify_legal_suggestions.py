"""Verify legal review -> exact accepted wording -> owner's V2 in temporary SQLite."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import main
import job_runner
from verify_support import fixture


def verify():
    with TemporaryDirectory() as tmp:
        main.DB = Path(tmp) / "legal.sqlite3"
        users = fixture()
        for index, legacy in enumerate((False, True), 1):
            url = f"/api/contracts/HT-DEMO-{index:03}"

            def command(role, action, expected=200, **value):
                rev = users["owner"].get(url).json()["rev"]
                response = users[role].post(url + "/command", json=dict(role=role, rev=rev, action=action, value=value))
                assert response.status_code == expected, response.text
                return response.json()

            c = command("owner", "submit")
            if legacy:
                command("reviewer", "review", decision="return", clause="1", text="旧退回意见")
                # Simulates the old owner-side preparation job already finishing.
                job_runner.run_once(lambda *_: (dict(summary="旧结果"), ""))
            assert users["owner"].post(url + "/legal-preparation").status_code == 403
            assert users["reviewer"].post(url + "/legal-preparation").is_success

            def generate(_prompt, data):
                for item in data["context"]:
                    key = item["id"]
                    if key not in data["targets"]:
                        continue
                    change = {"1": "经核对的第一条拟改正文。", "2": "双方签署验收单。"}.get(key,"")
                    yield json.dumps(dict(clause=key, quote=item["text"][:12],
                                          issue="待明确" if change else "", text=change))+"\n"
            with patch.object(job_runner.model_stream, "completion", side_effect=generate):
                assert job_runner.run_once()
            jobs = users["reviewer"].get("/api/workbench").json()["jobs"]
            j = next(j for j in jobs if j["contract"]==c["id"] and j["status"]=="done" and "changes" in j["result"])
            params=dict(id=j["id"], kind=j["kind"], version=1)
            command("owner", "handoff_suggestions", 403, **params, clauses=["2"])
            command("reviewer", "handoff_suggestions", 422, **params, clauses=["8"])
            command("reviewer", "handoff_suggestions", 422, **params, clauses=["2"], edits={"1":"越界"})
            wording = "双方签署验收单。" if legacy else "双方核对结果后，由授权代表签署验收单。"
            overrides = {} if legacy else {"2":wording}
            reason = "原条款与双方约定一致" if legacy else ""
            res=command("reviewer", "handoff_suggestions", **params, clauses=["2"], edits=overrides, retained={"1":reason})
            assert res["return_batches"][-1]["retained"] == [dict(clause="1",issue="待明确",reason=reason)]
            assert len(res["versions"])==1 and res["status"]=="returned"
            command("reviewer", "handoff_suggestions", 409, **params, clauses=["2"])
            jobs=users["owner"].get("/api/workbench").json()["jobs"]
            ready=next(j for j in jobs if j["contract"]==c["id"] and j["kind"]=="revision")
            assert ready["status"]=="done" and len(ready["result"]["changes"])==1
            assert ready["result"]["changes"][0]["text"]==wording
            saved=command("owner", "accept_return", id=ready["id"])
            v1,v2=saved["versions"]
            assert v2["clauses"][0]==v1["clauses"][0] and v2["clauses"][1]["text"]==wording
            if not legacy:
                command("owner","submit")
                with patch.object(job_runner.model_stream,"completion",side_effect=generate):
                    assert job_runner.run_once()
                report = next(j for j in users["reviewer"].get("/api/workbench").json()["jobs"]
                              if j["contract"]==c["id"] and j["version"]==2 and j["status"]=="done")
                approved=command("reviewer","review",version=2,decision="pass",kind=report["kind"],
                                 id=report["id"],retained={"1":"", "2":"   "})
                assert approved["status"]=="approval"
                assert [r["reason"] for r in approved["review_conclusions"][-1]["retained"]]==["",""]
                # Finish the queued summary so the next fixture claims its own review job.
                assert job_runner.run_once(lambda *_: (dict(summary="测试摘要"), ""))
    print("PASS: new submission and legacy return, no manual input, selected subset, identical owner wording, atomic version and permissions")


def verify_clause_resume():
    with TemporaryDirectory() as tmp:
        main.DB = Path(tmp) / "clause.sqlite3"
        users = fixture()
        url = "/api/contracts/HT-DEMO-001"

        def command(role, action, expected=200, **value):
            rev = users["owner"].get(url).json()["rev"]
            response = users[role].post(url+"/command",json=dict(role=role,rev=rev,action=action,value=value))
            assert response.status_code==expected,response.text
            return response.json()

        def job():
            return next(r for r in users["reviewer"].get("/api/workbench").json()["jobs"] if r["contract"]=="HT-DEMO-001")

        sent = command("owner","submit")
        rows = sent["versions"][0]["clauses"]
        first, target = rows[:2]
        new = "双方应在部署完成后共同签署交付确认单。"
        def interrupted(_, data):
            if first["id"] in data["targets"]:
                yield json.dumps(dict(clause=first["id"],quote=first["text"][:8],issue="需确认范围",text=first["text"]+"双方书面确认。"))+"\n"
            raise ValueError("模拟中断")
        with patch.object(job_runner.model_stream,"completion",side_effect=interrupted):
            assert job_runner.run_once()
        task=job()
        assert task["status"]=="failed"
        val=dict(id=task["id"],version=1,clause=target["id"],text=new)
        command("owner","save_review_clause",403,**val)
        command("reviewer","save_review_clause",409,**dict(val,version=2))
        saved=command("reviewer","save_review_clause",**val)
        assert saved["versions"]==sent["versions"] and saved["status"]=="review" and not saved["reviews"]
        assert job()["status"]=="queued"
        def resumed(_,data):
            assert set(data["targets"])=={r["id"] for r in rows[2:]}
            assert data["legal_edits"]==[dict(clause=target["id"],text=new)]
            for r in rows[2:]:
                yield json.dumps(dict(clause=r["id"],quote=r["text"][:8],issue="",text=""))+"\n"
        with patch.object(job_runner.model_stream,"completion",side_effect=resumed):
            assert job_runner.run_once()
        result=job()
        assert result["status"]=="done" and [c["clause"] for c in result["result"]["changes"]]==[first["id"],target["id"]]
        final_text=new+"双方各执一份。"
        command("reviewer","save_review_clause",**dict(val,text=final_text))
        assert job()["status"]=="done"
        command("reviewer","handoff_suggestions",id=task["id"],kind=task["kind"],version=1,clauses=[target["id"]],retained={first["id"]:""})
        revision=next(j for j in users["owner"].get("/api/workbench").json()["jobs"] if j["kind"]=="revision")
        accepted=command("owner","accept_return",id=revision["id"])
        assert accepted["versions"][0]==sent["versions"][0] and accepted["versions"][1]["clauses"][1]["text"]==final_text
    print("PASS: save one manual clause, resume pending AI items, preserve original and return only on final decision")


if __name__=="__main__":
    verify()
    verify_clause_resume()
