"""Exercise version-bound issue decisions and dated fulfillment on disposable contracts."""
from datetime import date, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
import json

import accounts
import main
import workflow
import legal_stream


def verify():
    from fulfillment import quoted_terms
    quote = "甲方不迟于2027年2月8日支付人民币12,000元。"
    assert quoted_terms(quote+"乙方另开票。",quote,"一期付款") == ("12,000","2027-02-08","")
    quote = "验收通过后30日内支付。"
    prior = "甲方应付人民币48,000元。"
    assert quoted_terms(prior+quote,quote,"支付服务费") == ("48,000","",prior)
    assert quoted_terms("合同总额为人民币48,000元。"+quote,quote,"尾款") == ("","","")
    quote = "支付合同总价人民币48,000元的30%。"
    assert quoted_terms(quote,quote,"一期付款") == ("","","")
    with TemporaryDirectory() as directory:
        main.DB = Path(directory) / "handoff.sqlite3"
        with main.database(True) as conn:
            people = {r:accounts.create_user(conn,r,r,"测试",r,"test-handoff-password") for r in accounts.ROLES}
            rows = main.clause_rows([("1","服务期限","1"),("2","付款","甲方在验收通过并收到等额发票后30个自然日内付款。")])
            contract = main.new_contract("case","运维","测试方","service",rows)
            main.store(conn,contract)
            main.assign_contract(conn,contract,people)

        def act(role,action,expected=200,**values):
            accounts.identity.set(dict(id=people[role],role=role,org="测试",name=role))
            current = main.get_contract("case")
            try:
                result = main.command("case", main.Command(role=role,action=action,rev=current["rev"],value=values))
                assert expected==200, (action,expected)
                return result
            except main.HTTPException as exc:
                assert exc.status_code==expected,(action,exc)
            finally:
                accounts.identity.set(None)

        def finish_job(kind,result):
            with main.database(True) as conn:
                key, = conn.execute("SELECT id FROM agent_jobs WHERE kind=? ORDER BY version DESC LIMIT 1",(kind,)).fetchone()
                conn.execute("UPDATE agent_jobs SET status='done',result=? WHERE id=?",(json.dumps(result),key))
                return key

        act("owner","submit")
        report = dict(changes=[dict(clause="1",reviews=["f1"],text="服务期间为【待确认】。")],
                      issues=[dict(id="f1",clause="1",issue="请补充服务起止日期")])
        legal = finish_job("review",report)
        returned = act("reviewer","handoff_suggestions",version=1,id=legal,kind="review",clauses=["1"],business=["1"])
        issue = returned["reviews"][-1]["id"]
        with main.database() as conn:
            revision = workflow.workbench(conn,{"id":people["owner"]})["jobs"][0]["id"]
        act("owner","accept_return",422,id=revision)
        act("owner","accept_return",id=revision,business_texts={"1":"服务期限为12个月。"})
        current = act("owner","submit")
        def review_model(prompt, materials):
            assert materials["prior_issues"][0]["id"]==issue
            for clause in current["versions"][-1]["clauses"]:
                yield json.dumps(dict(clause=clause["id"],quote=clause["text"],issue="",text="",
                    rechecks=[dict(id=issue,assessment="部分解决",quote="12个月")]))+"\n"
        result,error = legal_stream.review({},current,current["versions"][-1],review_model)
        assert not error and result["rechecks"][issue]["assessment"]=="部分解决"
        act("reviewer","check_previous_issue",version=2,id=issue,state="partial")
        act("reviewer","review",version=2,decision="pass")
        act("approver","approve",409,version=2)
        decision = act("approver","approve",version=2,accept_exceptions=True)
        assert decision["approvals"][-1]["accepted_exceptions"][0]["issue"]=="请补充服务起止日期"

        # Start again at the signed handoff, with no extraction rows chosen.
        with main.database(True) as conn:
            decision.update(status="signed",signature={"version":2},agent_obligations_imported=True)
            main.store(conn,decision)
        act("operator","archive",409)
        act("operator","confirm_empty_plan",version=2)
        added=act("operator","add_obligation",clause="1",kind="每周巡检")
        weekly=added["obligations"][-1]["id"]
        assert not added.get("empty_plan")
        today=date.today()
        previous=(today-timedelta(days=7)).isoformat()
        act("operator","activate",id=weekly,mode="weekly",first_due=previous,service_end=today.isoformat())
        first=act("operator","complete",id=weekly)["obligations"][-1]
        assert first["status"]=="active" and first["next_due"]==today.isoformat()
        act("operator","archive",409)
        act("operator","complete",id=weekly)
        ids={}
        for name in ("验收","收票","付款","工单响应"):
            ids[name]=act("operator","add_obligation",clause="2",kind=name)["obligations"][-1]["id"]
        for name in ("验收","收票"):
            act("operator","activate",id=ids[name])
        act("operator","activate",422,id=ids["付款"],after=ids["验收"])
        act("operator","activate",id=ids["付款"],after=ids["验收"],additional_parents=[ids["收票"]],offset_days=30)
        act("operator","complete",id=ids["验收"])
        act("operator","complete",409,id=ids["付款"])
        c=act("operator","complete",id=ids["收票"])
        assert main.deadline(c["obligations"][-2],c["obligations"])==(today+timedelta(days=30)).isoformat()
        act("operator","complete",id=ids["付款"])
        act("operator","activate",id=ids["工单响应"],mode="ticket",service_end=today.isoformat())
        day=previous
        event=dict(id=ids["工单响应"],ticket="OPS-01",received=day+"T10:00:00+08:00",responded=day+"T10:40:00+08:00")
        logged=act("operator","record_ticket",**event)["obligations"][-1]
        assert logged["status"]=="active" and logged["history"][-1]["minutes"]==40
        act("operator","record_ticket",422,**event)
        act("operator","complete",id=ids["工单响应"])
        assert act("operator","archive")["status"]=="archived"


if __name__=="__main__":
    verify()
    print("PASS: owner facts, versioned recheck, approval exception, empty archive, weekly and event tasks, joint payment triggers")
