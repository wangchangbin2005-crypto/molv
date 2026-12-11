"""Persistent role tasks and leased background jobs."""

import json
import time
from uuid import uuid4

STAGES = {
    "draft": ("owner", "完善草稿"),
    "returned": ("owner", "处理退回并重新送审"),
    "review": ("reviewer", "法务审查"),
    "approval": ("approver", "审批决策"),
    "approved": ("owner", "登记签署"),
    "signed": ("operator", "确认并跟进履约"),
}
JOBS = {"review": ("reviewer", "review"), "returned": ("owner", "revision"), "approval": ("approver", "approval"),
        "signed": ("operator", "obligations")}


def schema(conn):
    conn.execute("""CREATE TABLE IF NOT EXISTS work_items (
        id TEXT PRIMARY KEY, contract TEXT NOT NULL REFERENCES contracts(id), version INTEGER NOT NULL,
        stage TEXT NOT NULL, user_id TEXT NOT NULL REFERENCES users(id), label TEXT NOT NULL,
        created INTEGER NOT NULL, closed INTEGER)""")
    conn.execute("CREATE INDEX IF NOT EXISTS work_items_user ON work_items(user_id,closed)")
    conn.execute("""CREATE TABLE IF NOT EXISTS agent_jobs (
        id TEXT PRIMARY KEY, contract TEXT NOT NULL REFERENCES contracts(id), version INTEGER NOT NULL,
        kind TEXT NOT NULL, stage TEXT NOT NULL, user_id TEXT NOT NULL REFERENCES users(id),
        status TEXT NOT NULL, attempts INTEGER NOT NULL DEFAULT 0, lease INTEGER NOT NULL DEFAULT 0,
        result TEXT, error TEXT, created INTEGER NOT NULL, updated INTEGER NOT NULL,
        UNIQUE(contract,version,kind))""")
    conn.execute("""CREATE TABLE IF NOT EXISTS job_preview(
        job TEXT PRIMARY KEY REFERENCES agent_jobs(id), body TEXT NOT NULL)""")
    conn.execute("CREATE INDEX IF NOT EXISTS agent_jobs_claim ON agent_jobs(status, lease, created)")


def refresh(conn, contract):
    key, state, version = contract["id"], contract["status"], contract["versions"][-1]["number"]
    users = dict(conn.execute("SELECT role,user_id FROM assignments WHERE contract=?", (key,)))
    if not users:
        return
    desired = set()
    if state in STAGES:
        role, label = STAGES[state]
        desired.add((state, version, users[role], label))
    owner_edit = state == "returned" and any(b.get("owner_edit") and b["version"] == version for b in contract.get("return_batches", []))
    if state in {"draft", "returned"} and not owner_edit and any(
        run["version"] == version and run["status"] == "waiting" and run.get("purpose") != "assessment"
        for run in contract["runs"]
    ):
        desired.add(("clarify", version, users["reviewer"], "确认条款修改口径"))
    now = int(time.time())
    for item_id, stage, number, user, label in conn.execute(
        "SELECT id,stage,version,user_id,label FROM work_items WHERE contract=? AND closed IS NULL", (key,)
    ).fetchall():
        item = (stage, number, user, label)
        if item in desired:
            desired.remove(item)
        else:
            conn.execute("UPDATE work_items SET closed=? WHERE id=?", (now, item_id))
    for stage, number, user, label in desired:
        conn.execute("INSERT INTO work_items VALUES (?,?,?,?,?,?,?,NULL)",
                     (uuid4().hex, key, number, stage, user, label, now))
    if state in JOBS and not owner_edit and (state != "returned" or contract.get("submitted") == version):
        role, kind = JOBS[state]
        conn.execute("""INSERT INTO agent_jobs
            (id,contract,version,kind,stage,user_id,status,created,updated)
            VALUES (?,?,?,?,?,?,'queued',?,?) ON CONFLICT(contract,version,kind) DO NOTHING""",
                     (uuid4().hex, key, version, kind, state, users[role], now, now))
    conn.execute("""UPDATE agent_jobs SET status='stale',updated=?
                    WHERE contract=? AND (version!=? OR stage!=?) AND status IN ('queued','running','failed')""",
                 (now, key, version, state))


def workbench(conn, user, contract=None):
    tasks = conn.execute("""SELECT id,contract,version,stage,label,created FROM work_items
        WHERE user_id=? AND closed IS NULL ORDER BY created DESC,id""", (user["id"],))
    query = """SELECT id,contract,version,kind,status,attempts,result,error,updated FROM agent_jobs WHERE user_id=?"""
    jobs = (conn.execute(query + " AND contract=? ORDER BY updated DESC,id", (user["id"], contract)) if contract
            else conn.execute(query + " ORDER BY updated DESC,id LIMIT 30", (user["id"],)))
    return {
        "tasks": [dict(zip(("id", "contract", "version", "stage", "label", "created"), row)) for row in tasks],
        "jobs": [dict(zip(("id", "contract", "version", "kind", "status", "attempts", "result", "error", "updated"),
                           (*row[:6], json.loads(row[6]) if row[6] else None, *row[7:]))) for row in jobs],
    }


def claim(conn):
    now = int(time.time())
    conn.execute("""UPDATE agent_jobs SET status='stale',updated=?
                    WHERE kind='preflight' AND status IN ('queued','running','failed')""", (now,))
    conn.execute("""UPDATE agent_jobs SET status='failed',error=?,updated=?
        WHERE status='running' AND lease<=? AND attempts>=3""", ("处理未完成，已达到自动尝试上限", now, now))
    row = conn.execute("""SELECT id,contract,version,kind,stage,user_id,attempts FROM agent_jobs
        WHERE status='queued' OR (status='running' AND lease<=?) ORDER BY created,id LIMIT 1""", (now,)).fetchone()
    if not row:
        return None
    conn.execute("""UPDATE agent_jobs SET status='running',attempts=attempts+1,lease=?,updated=?
        WHERE id=?""", (now + 300, now, row[0]))
    return dict(zip(("id", "contract", "version", "kind", "stage", "user_id", "attempt"), (*row[:6], row[6] + 1)))


def finish(conn, job, result, error=""):
    conn.execute("""UPDATE agent_jobs SET status=?,result=?,error=?,lease=0,updated=?
        WHERE id=? AND status='running' AND attempts=?""",
        ("failed" if error else "done", json.dumps(result, ensure_ascii=False) if result else None,
         error, int(time.time()), job["id"], job["attempt"]))
