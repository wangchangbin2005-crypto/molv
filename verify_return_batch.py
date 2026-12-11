"""Exercise whole-version returns against an isolated SQLite database."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import main
import assistant_engine
from job_runner import run_once
from verify_support import fixture


def verify():
    with TemporaryDirectory() as temp:
        main.DB = Path(temp) / "batch.sqlite3"
        clients = fixture()

        def command(role, action, code=200, **value):
            reply = clients[role].post(url + "/command", json=dict(
                role=role, rev=clients["owner"].get(url).json()["rev"], action=action, value=value))
            assert reply.status_code == code, (action, code, reply.text)
            return reply.json()

        for legacy in (False, True):
            url = "/api/contracts/HT-DEMO-00" + ("2" if legacy else "1")
            sent = command("owner", "submit")
            version = sent["versions"][0]
            a, b = [c["id"] for c in version["clauses"][:2]]
            run_once(lambda *_: (dict(issues=[], evidence=[], calls=[]), ""))
            if legacy:
                command("reviewer", "review", decision="return", clause=a, text="既有法务意见")
            action = "complete_return" if legacy else "review"
            items = [dict(clause=a, text="核实交付范围"), dict(clause=a, text="明确交付形式"),
                     dict(clause="", text="请核对第二条中的时限")]
            command("reviewer", action, 422, decision="return", version=1, items=items+[dict(clause="invalid", text="x")])
            result = command("reviewer", action, decision="return", version=1, items=items)
            assert len(result["return_batches"]) == 1 and len(result["reviews"]) == 3+legacy
            desk = clients["owner"].get("/api/workbench").json()
            assert sum(t["contract"]==sent["id"] and t["stage"]=="returned" for t in desk["tasks"])==1
            job = next(j["id"] for j in desk["jobs"] if j["contract"]==sent["id"] and j["kind"]=="revision")

            def model(purpose, inputs, validate):
                assert purpose=="batch_revision"
                groups=[dict(clause=c["id"], items=[i["id"] for i in inputs["items"] if (i["clause"] or b)==c["id"]],
                             text=c["text"]+"双方书面确认。") for c in version["clauses"][:2]]
                try:
                    validate(dict(changes=groups[:1]))
                except ValueError:
                    pass
                else:
                    raise AssertionError("unaddressed return note accepted")
                return validate(dict(changes=groups))
            with patch.object(assistant_engine, "run_intake_task", side_effect=model):
                assert run_once()
            command("reviewer", "accept_return", 403, id=job)
            command("owner", "accept", 409, id="single")
            command("owner", "submit", 409)
            revised=command("owner", "accept_return", id=job)
            assert revised["versions"][0]==version
            v2=revised["versions"][1]
            assert v2["clauses"][2:]==version["clauses"][2:] and v2["attachments"]==version["attachments"]
            assert all(c["text"].endswith("双方书面确认。") for c in v2["clauses"][:2])
            assert len(command("owner", "accept_return", id=job)["versions"])==2
            assert command("owner", "submit")["submitted"]==2
            run_once(lambda *_: (dict(issues=[], evidence=[], calls=[]), ""))
    print("PASS: whole-version return, supplement legacy return, full coverage, permissions, atomic V2 and resubmission")


if __name__=="__main__":
    verify()
