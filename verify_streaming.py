"""Streaming boundaries, interrupted legal generations, authorization and resume."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import json

import main
import model_stream
import job_runner
from verify_support import fixture


def verify():
    with TemporaryDirectory() as tmp:
        main.DB = Path(tmp) / "qa.sqlite"
        clients = fixture()
        owner, legal = clients["owner"], clients["reviewer"]
        c = owner.get("/api/contracts/HT-DEMO-001").json()
        owner.post("/api/contracts/"+c["id"]+"/command", json=dict(role="owner",action="submit",rev=c["rev"]))
        calls = []

        def model(_, data):
            calls.append(data["targets"])
            for row in data["context"]:
                if row["id"] not in data["targets"]:
                    continue
                if row["id"]=="2" and len(calls)<=2:
                    yield '{"clause":"2","quote":"absent","issue":"issue","text":"change"}\n'
                    continue
                line = json.dumps(dict(clause=row["id"],quote=row["text"][:5],issue="测试风险",text=row["text"]+"补充建议。"),ensure_ascii=False)
                yield line[:line.index("测试风险")+2]
                yield line[line.index("测试风险")+2:]+"\n"

        with patch.object(model_stream, "completion", side_effect=model):
            assert job_runner.run_once()
            job = legal.get("/api/workbench").json()["jobs"][0]
            assert job["status"]=="failed" and calls[-1]==["2"]
            url = "/api/jobs/"+job["id"]
            entries = legal.get(url+"/stream").text
            assert '"completed": 4' in entries and '"status": "failed"' in entries
            assert owner.get(url+"/stream").status_code==404
            assert legal.post(url+"/retry").is_success
            assert job_runner.run_once()
            assert calls[-1]==["2"]
            assert legal.get("/api/workbench").json()["jobs"][0]["status"]=="done"

        def intake(_, __):
            yield '{"title":"测试'
            yield '稿","party":"甲公司","kind":"generic","missing":[],"text":"第1条 范围\\n合同测试。"}'
        with patch.object(main.agent, "modes", return_value={"online":True}), patch.object(model_stream, "completion",side_effect=intake):
            response=owner.post("/api/contracts/intake/stream",json={"brief":"甲公司测试"})
            messages=[json.loads(s) for s in response.text.splitlines()]
            assert any("测试" in m.get("preview","") for m in messages[:-1]),messages
            assert messages[-1]["result"]["title"]=="测试稿"
            assert legal.post("/api/contracts/intake/stream",json={"brief":"甲公司测试"}).status_code==403
    print("PASS: live request previews, protected job stream, verified partial results and retry only missing clause")


if __name__=="__main__":
    verify()
