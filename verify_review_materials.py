"""Evidence, human takeover and attachment-only revision against an isolated database."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import approval_brief
import assistant_engine
import job_runner
import legal_stream
import main
from verify_support import fixture


def verify():
    with TemporaryDirectory() as tmp:
        main.DB = Path(tmp) / "materials.sqlite3"
        clients = fixture()
        base = "/api/contracts/HT-DEMO-001"

        def command(role, action, expected=200, **value):
            rev = clients["owner"].get(base).json()["rev"]
            response = clients[role].post(base + "/command", json=dict(role=role, rev=rev, action=action, value=value))
            assert response.status_code == expected, (action, response.text)
            return response.json()

        def latest_revision():
            jobs = clients["owner"].get("/api/workbench").json()["jobs"]
            return max((j for j in jobs if j["contract"]=="HT-DEMO-001" and j["kind"]=="revision"), key=lambda j:j["version"])

        quote = "甲方在验收后30日内向乙方支付人民币8000元。"
        attachment = dict(id="A", heading="报价单", text=quote)
        def draft_model(purpose, materials, validate):
            assert purpose == "intake" and materials["attachments"] == [attachment]
            result = dict(title="测试合同", party="乙方", kind="service", text="第1条 付款\n"+quote, missing=[])
            for bad in ([{"id":"A","quote":"3日内"}], [{"id":"B","quote":quote}]):
                try:
                    validate(dict(result, attachment_citations=bad))
                except ValueError:
                    continue
                raise AssertionError("invalid attachment quote accepted")
            return validate(dict(result, attachment_citations=[dict(id="A",quote=quote)]))
        with patch.object(assistant_engine, "modes", return_value={"online":True}), patch.object(assistant_engine, "run_intake_task", side_effect=draft_model):
            response = clients["owner"].post("/api/contracts/intake", json=dict(brief="根据报价单起草",attachments=[attachment]))
            assert response.is_success and response.json()["attachment_citations"][0]["quote"] == quote, response.text

        sent = command("owner","submit")
        v1 = sent["versions"][0]
        def review_model(_, inputs):
            for row in inputs["context"]:
                if row["id"] in inputs["targets"]:
                    issue = row["id"] == "3"
                    yield json.dumps(dict(clause=row["id"],quote=row["text"][:8],issue="附件与正文冲突" if issue else "",
                        text="以签署验收报告为准。" if issue else "", sources=[dict(kind="attachment",id="A",quote="甲方验收组完成测试")] if issue else []))+"\n"
        report, error = legal_stream.review({}, sent, v1, generate=review_model)
        assert not error and report["changes"][0]["sources"][0]["kind"] == "attachment"
        assert job_runner.run_once(lambda *_:(None, "模拟模型中断"))
        cmd = dict(version=1, text="核对原件后修订验收约定", checked=True, changes={"3":"由双方签署验收报告。"})
        command("owner","manual_review",403, **cmd)
        command("reviewer","manual_review",422, **dict(cmd,checked=False))
        command("reviewer","manual_review",409, **dict(cmd,version=2))
        returned = command("reviewer","manual_review", **cmd)
        assert returned["review_conclusions"][-1]["decision"] == "return"
        job = latest_revision()
        assert job["status"] == "done"
        revised = command("owner","accept_return",id=job["id"])
        assert revised["versions"][0] == v1 and revised["versions"][1]["clauses"][2]["text"] == cmd["changes"]["3"]
        command("owner","submit")
        command("reviewer","manual_review",version=2,checked=True,text="已核对送审原件")
        record = command("approver","return_approval",version=2,target_kind="attachment",clause="A",text="明确验收人员")
        assert record["approvals"][-1]["name"] and record["reviews"][-1]["target_kind"]=="attachment"
        replacement = "由甲方项目负责人和乙方项目负责人签署验收报告。"
        def attachment_model(_, materials, validate):
            assert materials["editable_attachment"]=="A" and materials["clauses"]==record["versions"][1]["clauses"]
            return validate({"changes":[dict(clause="A",items=["1"],text=replacement)]})
        with patch.object(assistant_engine,"run_intake_task",side_effect=attachment_model):
            assert job_runner.run_once()
        job = latest_revision()
        assert job["status"]=="done" and job["result"]["changes"][0]["target_kind"]=="attachment", job
        revised = command("owner","accept_return",id=job["id"])
        v2,v3 = revised["versions"][-2:]
        assert v3["clauses"]==v2["clauses"] and v2["attachments"]==v1["attachments"] and v3["attachments"][0]["text"]==replacement
        command("owner","submit")
        command("reviewer","manual_review",version=3,checked=True,text="已核对附件")
        entry = command("approver","approve",version=3)["approvals"][-1]
        assert entry["version"]==3 and entry["name"]
        material = dict(number=1,clauses=[],attachments=[attachment])
        ref = dict(kind="attachment",id="A",quote=quote)
        def flawed_brief(*_):
            yield json.dumps(dict(summary="甲方应在3日内付款。",citations=[ref],issues=[dict(ref,issue="3日内付款",impact="影响现金流",advice="请复核原约定")]))
        brief,error = approval_brief.prepare({},material,flawed_brief)
        assert not error and brief["summary"]==quote and brief["summary_unverified"] and brief["issues"][0]["needs_check"]
        assert brief["summary_kind"] == "excerpt" and brief["summary_sources"][0]["text"] == quote
        concise = "付款与验收结果挂钩。"
        brief,error = approval_brief.prepare({},material,lambda *_:[json.dumps(dict(summary=concise,citations=[ref],issues=[]))])
        assert not error and brief["summary"] == concise and brief["summary_kind"] == "model"
        assert len(brief["business_facts"][0]["labels"])==3
    print("PASS: first-draft attachment, cross-source finding, interrupted legal review, V1-V3 handoffs, verified payment terms and approval identity")


if __name__=="__main__":
    verify()
