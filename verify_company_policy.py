"""Verify real retrieval and citation boundaries against a temporary company library."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import accounts
import assistant_engine
import company_policy
import job_runner
import main
import model_stream
import workflow


def verify():
    with TemporaryDirectory() as temp:
        main.DB = Path(temp) / "company.sqlite3"
        with main.database(True) as conn:
            users = {r:accounts.create_user(conn,r,r,"组织甲",r,"contract-test-password") for r in accounts.ROLES}
        def role(r):
            accounts.identity.set(dict(id=users[r],role=r,org="组织甲",name=r))
        role("reviewer")
        entry = main.PolicyEntry(title="软件采购办法",version="V1",section="第六条 续约",body="续约须书面批准，未获批准的许可到期终止。")
        key = main.publish_policy(entry)["id"]
        with main.database(True) as conn:
            foreign = company_policy.publish(conn,"组织乙",entry.title,"V3",entry.section,"所有软件许可自动续约。")
            assert not company_policy.retrieve(conn,"组织甲","货物冷藏")
            hits=company_policy.retrieve(conn,"组织甲","软件续约")
            assert [p["id"] for p in hits]==[key]
            c=main.new_contract("QA","许可","测试方","license",main.clause_rows([("1","续约","软件许可到期自动续约。")]))
            main.store(conn,c);main.assign_contract(conn,c,users)

        def model(prompt, data):
            sources=data["company_policies"]
            if "targets" in data:
                assert sources["1"][0]["id"]==key
                yield json.dumps(dict(clause="1",quote="自动续约",issue="自动续约与制度冲突",text="续约须书面批准。",policy_ids=[key]))+"\n"
            elif "issue" in data:
                assert sources[0]["id"]==key
                yield json.dumps(dict(question="",clause="1",before="自动续约",after="须书面批准后续约",policy_ids=[key]))
            else:
                assert sources[0]["id"]==key
                yield json.dumps(dict(title="测试许可",party="测试方",kind="license",text="第1条 续约\n续约须书面批准。",missing=[],policy_ids=[key]))
        role("owner")
        token=model_stream.listener.set(lambda _:None)
        try:
            with patch.object(model_stream,"completion",side_effect=model), patch.object(assistant_engine,"modes",return_value={"online":True}):
                draft=main.intake_contract(main.IntakeRequest(brief="测试方软件许可续约"))
                assert draft["policy_sources"][0]["body"]==entry.body
                refined=main.refine_intake(main.RefineIntakeRequest(issue="软件续约",clauses=c["versions"][0]["clauses"]))
                assert refined["policy_sources"][0]["id"]==key
                main.command(c["id"],main.Command(role="owner",action="submit",rev=c["rev"]))
                accounts.identity.set(None)
                assert job_runner.run_once()
        finally:
            model_stream.listener.reset(token)
        with main.database() as conn:
            report=workflow.workbench(conn,{"id":users["reviewer"]})["jobs"][0]["result"]
            assert report["changes"][0]["policy_sources"][0]["body"]==entry.body
        role("reviewer")
        main.publish_policy(entry.model_copy(update={"version":"V2","body":"续约须另签补充协议。"}))
        with main.database() as conn:
            assert [x["version"] for x in company_policy.retrieve(conn,"组织甲","续约")]==["V2"]
        with main.database() as conn:
            current=main.load(conn,c["id"])
            job=workflow.workbench(conn,{"id":users["reviewer"]})["jobs"][0]
        main.command(c["id"],main.Command(role="reviewer",action="review",rev=current["rev"],
                     value=dict(decision="pass",id=job["id"],retained={"1":""},escalated=["1"])))
        role("approver")
        item=main.get_contract(c["id"])
        source=item["versions"][0]["exceptions"][0]["policy_sources"][0]
        assert source["version"]=="V1" and source["body"]==entry.body
        for invalid in [foreign,999999]:
            try: company_policy.references({"policy_ids":[invalid]},hits)
            except ValueError: pass
            else: raise AssertionError("Foreign or invented policy accepted")
        role("owner")
        try: main.publish_policy(entry)
        except main.HTTPException as exc: assert exc.status_code==403
        else: raise AssertionError("Owner published a policy")
        accounts.identity.set(None)
    print("PASS: owner draft/refine, legal batch, citation snapshots, organization isolation, no hit, superseded rules, role enforcement")


if __name__=="__main__":
    verify()
