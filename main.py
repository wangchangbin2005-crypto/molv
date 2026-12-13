import asyncio
import json
import model_stream
import legal_stream
import os
import re
import secrets
import sqlite3
import subprocess
import time
from contextlib import asynccontextmanager, closing, contextmanager
from datetime import date, datetime, timedelta, timezone
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from threading import Event, Thread
from uuid import UUID, uuid4
from urllib.parse import quote

from fastapi import Body, FastAPI, HTTPException, Request, Response
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from starlette.concurrency import run_in_threadpool

from catalog import CATALOG, CONFIG_VERSION, SAMPLES
import assistant_engine as agent
import accounts
import company_policy
import contract_skills
from approval_brief import business_facts
import model_settings
import workflow
import fulfillment
import online_signing
import input_guard
import rule_checker

ROOT = Path(__file__).parent
DB = Path(os.environ.get("CONTRACT_DB", ROOT / "data" / "contracts.sqlite3"))
ROLES = accounts.ROLES


@contextmanager
def background_worker():
    from job_runner import run_worker
    stop = Event()
    thread = Thread(target=run_worker, args=(stop,), daemon=True, name="contract-jobs")
    thread.start()
    try:
        yield
    finally:
        stop.set()
        thread.join(timeout=2)


@asynccontextmanager
async def lifespan(_app):
    with background_worker():
        yield


app = FastAPI(title="墨律 · 智能合同风控中枢", lifespan=lifespan)


@app.middleware("http")
async def sync_locale_middleware(request: Request, call_next):
    lang = request.headers.get("x-molv-locale")
    if lang in ("zh", "en"):
        model_stream.set_active_locale(lang)
    return await call_next(request)


def require(condition, message, status=409):
    if not condition:
        raise HTTPException(status, message)


def stamp():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def uid():
    return uuid4().hex


def new_contract(key, title, party, kind, clauses, attachments=(), demo=False, our_role="", deal_context="", source_file=None, input_alerts=(), skill_id="", skill_name=""):
    return dict(id=key, title=title, party=party, kind=kind, our_role=our_role, deal_context=deal_context,
                skill_id=skill_id, skill_name=skill_name,
                source_file=source_file, input_alerts=list(input_alerts), config=CONFIG_VERSION,
                demo=demo, status="draft", rev=1, versions=[dict(number=1, clauses=clauses,
                attachments=list(attachments), actor="owner", at=stamp())], submitted=None,
                reviews=[], approvals=[], signature=None, runs=[], obligations=[], events=[],
                custom_checks=[], created=stamp())


@contextmanager
def database(write=False):
    DB.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(DB, timeout=15)) as conn, conn:
        conn.execute("PRAGMA foreign_keys=ON")
        if write:
            conn.execute("BEGIN IMMEDIATE")
        conn.execute("CREATE TABLE IF NOT EXISTS contracts (id TEXT PRIMARY KEY, body TEXT NOT NULL)")
        conn.execute("CREATE TABLE IF NOT EXISTS agent_sessions (id TEXT PRIMARY KEY, workspace TEXT NOT NULL, body TEXT NOT NULL)")
        conn.execute("""CREATE TABLE IF NOT EXISTS proof_files (id TEXT PRIMARY KEY, contract TEXT NOT NULL,
            version INTEGER NOT NULL, actor TEXT NOT NULL, name TEXT NOT NULL, content BLOB NOT NULL,
            digest TEXT NOT NULL, created TEXT NOT NULL)""")
        conn.execute("""CREATE TABLE IF NOT EXISTS source_files (id TEXT PRIMARY KEY, org TEXT NOT NULL,
            actor TEXT NOT NULL, name TEXT NOT NULL, content BLOB NOT NULL, digest TEXT NOT NULL,
            alerts TEXT NOT NULL, created TEXT NOT NULL)""")
        accounts.schema(conn)
        workflow.schema(conn)
        company_policy.schema(conn)
        yield conn


def load(conn, key):
    user = accounts.identity.get()
    if user:
        require(conn.execute("SELECT 1 FROM assignments WHERE contract=? AND user_id=?",
                             (key, user["id"])).fetchone(), "合同不存在或未分配给当前账号", 404)
    row = conn.execute("SELECT body FROM contracts WHERE id=?", (key,)).fetchone()
    require(row, "合同不存在", 404)
    contract = json.loads(row[0])
    # Older approval returns may have only a review and no batch.
    if contract["status"] == "returned":
        v = contract.get("submitted")
        review = next((r for r in reversed(contract["reviews"]) if r["version"] == v), None)
        if (review and review.get("source") == "approval" and review.get("target_kind","clause") == "clause"
                and not any(b["version"] == v for b in contract.get("return_batches", []))):
            contract.setdefault("return_batches", []).append(approval_return_batch(review))
    for task in contract.get("obligations", []):
        if task["status"] == "active" and fulfillment.obligation_type(task["kind"]) == "验收":
            last_decision = next((entry["event"] for entry in reversed(task.get("history", []))
                                  if entry["event"] in {"验收退回","提交复验","复验通过","确认完成","完成本期巡检"}), None)
            if last_decision == "验收退回":
                task["status"] = "rectifying"
    return contract


def approval_return_batch(review):
    return dict(id=review["id"], version=review["version"], reviews=[review["id"]],
                owner_edit=True, at=review["at"])


def store(conn, contract):
    conn.execute("INSERT INTO contracts VALUES (?, ?) ON CONFLICT(id) DO UPDATE SET body=excluded.body",
                 (contract["id"], json.dumps(contract, ensure_ascii=False)))
    workflow.refresh(conn, contract)


def latest(contract):
    return contract["versions"][-1]


def audit(contract, role, event, **details):
    user = accounts.identity.get()
    contract["events"].append(dict(role=role, event=event, at=stamp(),
                                   user_id=user["id"] if user else None, name=user["name"] if user else None, **details))


def clause_rows(rows):
    return [dict(id=i, heading=h, text=t) for i, h, t in rows]


@app.get("/api/health")
def health():
    with database() as conn:
        conn.execute("SELECT 1 FROM contracts LIMIT 1").fetchone()
    return {"status": "ok", "service": "contract-workbench", "database": "sqlite"}


@app.middleware("http")
async def authenticate(request: Request, call_next):
    path = request.url.path
    if not path.startswith("/api/") or path in {"/api/health", "/api/auth/login", "/api/auth/setup", "/api/auth/local-role", "/api/sign-room/read", "/api/sign-room/sign"}:
        return await call_next(request)
    def read_identity():
        local = local_roles_allowed(request)
        cookie = accounts.LOCAL_COOKIE if local else accounts.COOKIE
        with database() as conn:
            return accounts.session_user(conn, request.cookies.get(cookie), local)

    user = await run_in_threadpool(read_identity)
    if user is None:
        return JSONResponse({"detail": "请先登录"}, status_code=401)
    token = accounts.identity.set(user)
    try:
        return await call_next(request)
    finally:
        accounts.identity.reset(token)


class Login(BaseModel):
    username: str = Field(min_length=1, max_length=100)
    password: str = Field(min_length=1, max_length=256)


def setup_allowed(request):
    origin = os.getenv("CONTRACT_SETUP_ORIGIN")
    return bool(origin and request.client and request.client.host in {"127.0.0.1", "::1"}
                and request.headers.get("host") == origin.removeprefix("http://")
                and request.headers.get("origin", origin) == origin)


def local_roles_allowed(request):
    return os.getenv("CONTRACT_LOCAL_ROLES") == "1" and setup_allowed(request)


@app.get("/api/auth/local-role")
def local_role_status(request: Request):
    return {"enabled": local_roles_allowed(request)}


class LocalRole(BaseModel):
    role: str


@app.post("/api/auth/local-role")
def change_local_role(request: Request, response: Response, payload: LocalRole):
    require(local_roles_allowed(request) and request.headers.get("origin"), "此入口仅限本机角色切换", 403)
    require(payload.role in ROLES, "无效角色", 422)
    with database(True) as conn:
        user_id = accounts.local_role_user(conn, payload.role)
        if previous := request.cookies.get(accounts.LOCAL_COOKIE):
            conn.execute("DELETE FROM auth_sessions WHERE token=?", (accounts.fingerprint(previous, local=True),))
        token = accounts.start_session(conn, user_id, local=True)
        user = accounts.session_user(conn, token, local=True)
    response.headers["Cache-Control"] = "no-store"
    accounts.set_cookie(response, token, local=True)
    return user


class Setup(BaseModel):
    org: str = Field(min_length=1, max_length=100)
    password: str = Field(min_length=12, max_length=256)


@app.get("/api/auth/setup")
def setup_status(request: Request):
    if not setup_allowed(request) or local_roles_allowed(request):
        return {"available": False}
    with database() as conn:
        return {"available": conn.execute("SELECT 1 FROM users LIMIT 1").fetchone() is None}


@app.post("/api/auth/setup")
def setup_accounts(request: Request, response: Response, payload: Setup):
    require(setup_allowed(request) and not local_roles_allowed(request) and request.headers.get("origin"),
            "当前入口未开放初始化", 403)
    org = payload.org.strip()
    require(org, "请输入组织名称", 422)
    credentials = []
    with database(True) as conn:
        require(not conn.execute("SELECT 1 FROM users LIMIT 1").fetchone(), "组织已初始化，请登录", 409)
        for role, name in ROLES.items():
            password = payload.password if role == "owner" else secrets.token_urlsafe(18)
            accounts.create_user(conn, role, name, org, role, password)
            if role != "owner":
                credentials.append({"username": role, "name": name, "password": password})
        token = accounts.login(conn, "owner", payload.password)
        user = accounts.session_user(conn, token)
    response.headers["Cache-Control"] = "no-store"
    accounts.set_cookie(response, token)
    return {"user": user, "credentials": credentials}


@app.post("/api/auth/login")
def sign_in(payload: Login, response: Response):
    with database(True) as conn:
        token = accounts.login(conn, payload.username.strip(), payload.password)
        require(token, "账号或密码错误", 401)
        user = accounts.session_user(conn, token)
    accounts.set_cookie(response, token)
    return user


@app.post("/api/auth/logout")
def sign_out(request: Request, response: Response):
    local = local_roles_allowed(request)
    cookie = accounts.LOCAL_COOKIE if local else accounts.COOKIE
    if token := request.cookies.get(cookie):
        with database(True) as conn:
            conn.execute("DELETE FROM auth_sessions WHERE token=?", (accounts.fingerprint(token, local),))
    response.delete_cookie(cookie)
    return {"ok": True}


@app.get("/api/auth/me")
def me():
    return accounts.identity.get()


def authorize(role):
    current_role = me()["role"]
    allowed = current_role in role if isinstance(role, (tuple, list, set)) else role == current_role
    require(allowed, "当前账号无权以该角色操作", 403)


def model_status():
    p = model_settings.active_provider()
    providers, active_id = model_settings.list_providers_public()
    return {
        "configured": bool(p["api_key"]) or p["preset"] == "ollama",
        "model": p["model"],
        "source": p["source"],
        "provider_name": p["name"],
        "base_url": p["base_url"],
        "active_id": active_id,
        "providers": providers,
        "runtime_installed": model_settings.sdk_available(),
        "online": agent.modes()["online"] or p["preset"] == "ollama",
    }


@app.get("/api/model/summary")
def get_model_summary():
    authorize(("owner", "reviewer", "approver", "operator"))
    p = model_settings.active_provider()
    return {
        "online": bool(p["api_key"]) or agent.modes()["online"] or p["preset"] == "ollama",
        "provider_name": p["name"],
        "model": p["model"],
    }


@app.get("/api/model")
def get_model_status():
    authorize("owner")
    return model_status()


@app.post("/api/model/providers")
async def save_model_provider(request: Request):
    authorize("owner")
    require(setup_allowed(request) and request.headers.get("origin"), "请通过本机工作台配置模型", 403)
    body = await request.json()
    try:
        saved_id = model_settings.upsert_provider(
            provider_id=str(body.get("id") or ""),
            name=str(body.get("name") or ""),
            preset=str(body.get("preset") or "custom"),
            base_url=str(body.get("base_url") or ""),
            model=str(body.get("model") or ""),
            api_key=str(body.get("api_key") or ""),
            activate=bool(body.get("activate", True)),
        )
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    return dict(model_status(), saved_id=saved_id, message="模型配置已保存并加密存储。")


@app.post("/api/model/select")
async def select_model_provider(request: Request):
    authorize("owner")
    require(setup_allowed(request) and request.headers.get("origin"), "请通过本机工作台切换模型", 403)
    body = await request.json()
    try:
        chosen = model_settings.select_provider(str(body.get("id") or ""))
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    return dict(model_status(), message=f"已切换当前 AI 为「{chosen['name']}」（{chosen['model']}）。")


@app.delete("/api/model/providers/{provider_id}")
def delete_model_provider(provider_id: str, request: Request):
    authorize("owner")
    require(setup_allowed(request) and request.headers.get("origin"), "请通过本机工作台删除模型配置", 403)
    try:
        model_settings.delete_provider(provider_id)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    return dict(model_status(), message="已删除该模型配置。")


@app.post("/api/model/test")
async def test_model(request: Request):
    authorize("owner")
    require(setup_allowed(request) and request.headers.get("origin"), "请通过本机工作台测试模型", 403)
    try:
        body = await request.json()
    except Exception:
        body = {}
    target_id = str(body.get("id") or "") if isinstance(body, dict) else ""
    p = model_settings.get_provider(target_id) if target_id else model_settings.active_provider()
    require(p, "未找到指定的模型配置", 404)
    require(p["api_key"] or p["preset"] == "ollama", "请先为该配置填写 API Key", 422)
    ok, message = model_settings.check_key(p["api_key"], base_url=p["base_url"], model=p["model"], name=p["name"])
    require(ok, message, 422)
    return dict(model_status(), message=message)


@app.get("/api/auth/colleagues")
def get_colleagues():
    authorize("owner")
    with database() as conn:
        return accounts.colleagues(conn, me())


@app.get("/api/workbench")
def my_workbench(contract: str | None = None):
    with database() as conn:
        if contract:
            load(conn, contract)
        return workflow.workbench(conn, me(), contract)


@app.post("/api/jobs/{job_id}/retry")
def retry_job(job_id: str):
    with database(True) as conn:
        updated = conn.execute("""UPDATE agent_jobs SET status='queued',
            attempts=CASE WHEN kind IN ('review','legal_suggestions') THEN attempts ELSE 0 END,lease=0,error=NULL,updated=?
            WHERE id=? AND user_id=? AND status='failed'""", (int(time.time()), job_id, me()["id"]))
        require(updated.rowcount == 1, "任务不可重试或未分配给当前账号", 409)
    return {"ok": True}


@app.get("/api/jobs/{job_id}/stream")
async def job_stream(job_id: str, request: Request):
    from fastapi.responses import StreamingResponse
    user = me()["id"]
    def snapshot():
        with database() as conn:
            return conn.execute("""SELECT j.status,p.body FROM agent_jobs j
                JOIN assignments a ON a.contract=j.contract AND a.user_id=j.user_id
                LEFT JOIN job_preview p ON p.job=j.id WHERE j.id=? AND j.user_id=?""", (job_id,user)).fetchone()
    row = await run_in_threadpool(snapshot)
    require(row, "任务不存在或未分配", 404)
    async def events():
        previous = None
        while not await request.is_disconnected():
            row = await run_in_threadpool(snapshot)
            if not row:
                return
            if row != previous:
                payload = json.loads(row[1]) if row[1] else {}
                payload.pop("fulfillment_batches", None)
                yield "data: " + json.dumps(dict(payload, status=row[0]), ensure_ascii=False) + "\n\n"
                previous = row
            if row[0] not in {"queued","running"}:
                return
            await asyncio.sleep(.25)
    return StreamingResponse(events(), media_type="text/event-stream",
                             headers={"Cache-Control":"no-store","X-Accel-Buffering":"no"})


@app.get("/api/catalog")
def catalog():
    return {"types": CATALOG, "roles": ROLES, "version": CONFIG_VERSION}


def seed(conn, user, chosen):
    assigned = accounts.assignees(conn, user, chosen)
    for kind, title, party, clauses, attachments in SAMPLES:
        item = new_contract("HT-" + uid()[:10].upper(), title, party, kind, clause_rows(clauses), clause_rows(attachments), True)
        store(conn, item)
        assign_contract(conn, item, assigned)


@app.get("/api/contracts")
def list_contracts():
    with database() as conn:
        contracts = [json.loads(row[0]) for row in conn.execute("""SELECT c.body FROM contracts c JOIN assignments a
            ON a.contract=c.id WHERE a.user_id=? ORDER BY c.id""", (me()["id"],))]
        if me()["role"] == "operator":
            contracts = [c for c in contracts if c["status"] in {"signed", "archived"}]
            for c in contracts:
                describe_obligations(c)
        return contracts


def assign_contract(conn, item, assigned):
    conn.executemany("INSERT INTO assignments VALUES (?,?,?)",
                     [(item["id"], role, user_id) for role, user_id in assigned.items()])
    workflow.refresh(conn, item)


class Clause(BaseModel):
    id: str = Field(min_length=1, max_length=40)
    heading: str = Field(min_length=1, max_length=200)
    text: str = Field(min_length=1, max_length=100000)


class Create(BaseModel):
    title: str = Field(min_length=1, max_length=160)
    party: str = Field(min_length=1, max_length=160)
    kind: str
    our_role: str = Field(default="", max_length=40)
    deal_context: str = Field(default="", max_length=6000)
    skill_id: str = Field(default="", max_length=60)
    skill_name: str = Field(default="", max_length=80)
    source_file: dict | None = None
    input_alerts: list[dict] = Field(default_factory=list, max_length=25)
    clauses: list[Clause] = Field(min_length=1, max_length=300)
    attachments: list[Clause] = Field(default_factory=list, max_length=30)
    assignees: dict[str, str] = Field(default_factory=dict)
    agent_intake: bool = False
    missing: list[str] = Field(default_factory=list, max_length=15)


class PolicyEntry(BaseModel):
    applicability: str = Field(default="", max_length=600)
    title: str = Field(min_length=1, max_length=120)
    version: str = Field(min_length=1, max_length=60)
    section: str = Field(min_length=1, max_length=120)
    body: str = Field(min_length=1, max_length=2200)


@app.get("/api/company-policies")
def policy_list():
    require(me()["role"] in {"reviewer","owner","approver"}, "当前角色无权查看制度", 403)
    with database() as conn:
        rows = conn.execute("SELECT id,title,version,section,body,applicability FROM company_policies WHERE org=? AND active=1 ORDER BY id DESC", (me()["org"],))
        return [dict(zip(("id","title","version","section","body","applicability"), row)) for row in rows]


@app.post("/api/company-policies")
def publish_policy(payload: PolicyEntry):
    authorize("reviewer")
    fields = [value.strip() for value in (payload.title,payload.version,payload.section,payload.body)]
    require(all(fields), "请填写文件名称、版本、条号和制度原文", 422)
    try:
        with database(True) as conn:
            return {"id":company_policy.publish(conn,me()["org"],*fields, payload.applicability.strip())}
    except ValueError as exc:
        raise HTTPException(409,str(exc)) from exc


@app.post("/api/company-policies/{key}/retire")
def retire_policy(key: int):
    authorize("reviewer")
    with database(True) as conn:
        require(conn.execute("UPDATE company_policies SET active=0 WHERE id=? AND org=? AND active=1",
                (key,me()["org"])).rowcount, "未找到现行制度条目", 404)
    return {"ok":True}


class DraftRequest(BaseModel):
    kind: str
    title: str = Field(default="", max_length=160)
    party: str = Field(default="", max_length=160)
    brief: str = Field(min_length=1, max_length=6000)


@app.get("/api/skills")
def get_contract_skills():
    return contract_skills.list_skills()


class IntakeRequest(BaseModel):
    attachments: list[Clause] = Field(default_factory=list, max_length=30)
    brief: str = Field(default="", max_length=12000)
    source: str = Field(default="", max_length=100000)
    our_role: str = Field(default="", max_length=40)
    skill_id: str = Field(default="", max_length=60)


@app.post("/api/contracts/intake")
def intake_contract(payload: IntakeRequest):
    authorize("owner")
    source, brief, our_role = payload.source.strip(), payload.brief.strip(), payload.our_role.strip()
    require(bool(source) or bool(brief), "请上传合同，或描述一份合同的起草需求", 422)
    require(agent.modes()["online"], "请在后端 .env 配置 DeepSeek API", 503)
    try:
        skill = contract_skills.resolve_skill(payload.skill_id, (brief + "\n" + source))
        with database() as conn:
            hits = company_policy.retrieve(conn,me()["org"],(our_role + " " if our_role else "") + (skill["name"] + " " if skill else "") + (brief + "\n" + source if source and brief else (brief or source)))
        attachments = [a.model_dump() for a in payload.attachments]
        require(len({a["id"] for a in attachments}) == len(attachments) and
                sum(len(a["text"]) for a in attachments) + len(source) <= 200000, "附件编号重复或材料过长", 422)
        result = agent.intake("upload" if source else "draft", brief, source, hits, attachments, our_role=our_role, skill=skill)
        text = source or result["text"].strip()
        require(0 < len(text) <= 100000, "Agent 未返回有效的合同正文，请重试", 502)
        clauses = agent.split_contract(text)
        require(len(clauses) <= 300, "合同条款超过 300 条", 422)
        guard_data = "\n".join([source or brief, brief if source else "", *(a["text"] for a in attachments)])
        party = str(result["party"]).strip()[:160]
        if not party or party not in guard_data:
            party = "相对方待确认"
        kind = result["kind"] if isinstance(result["kind"], str) and result["kind"] in CATALOG else "generic"
        if kind == "generic" and skill and skill["kind"] in CATALOG:
            kind = skill["kind"]
        return dict(title=str(result["title"]).strip()[:160] or "合同草稿", party=party, kind=kind, our_role=our_role,
                    deal_context=brief[:6000], skill_used=contract_skills.summarize_skill(skill),
                    clauses=clauses, attachment_citations=result.get("attachment_citations", []), policy_sources=result.get("policy_sources",[]), missing=[str(x)[:300] for x in result["missing"][:15]])
    except agent.IntakeError as exc:
        raise HTTPException(exc.status, str(exc)) from exc
    except (OSError, ValueError, TypeError, KeyError, AttributeError, subprocess.SubprocessError) as exc:
        raise HTTPException(502, "Agent 未能处理合同，请检查模型连接后重试") from exc


class RefineIntakeRequest(BaseModel):
    issue: str = Field(min_length=1, max_length=300)
    facts: str = Field(default="", max_length=3000)
    brief: str = Field(default="", max_length=12000)
    our_role: str = Field(default="", max_length=40)
    clauses: list[Clause] = Field(min_length=1, max_length=300)
    attachments: list[Clause] = Field(default_factory=list, max_length=12)


@app.post("/api/contracts/intake/refine")
def refine_intake(payload: RefineIntakeRequest):
    authorize("owner")
    require(agent.modes()["online"], "请在后端配置 DeepSeek 模型", 503)
    require(len({c.id for c in payload.clauses}) == len(payload.clauses), "草稿条款编号重复", 422)
    require(sum(len(c.text) for c in payload.clauses + payload.attachments) <= 200000,
            "材料超过本次可处理长度，请缩短附件后重试", 422)
    try:
        with database() as conn:
            hits = company_policy.retrieve(conn,me()["org"],payload.issue+" "+payload.facts)
        return agent.refine_intake(dict(payload.model_dump(),company_policies=hits))
    except agent.IntakeError as exc:
        raise HTTPException(exc.status, str(exc)) from exc


def validate_contract_input(payload):
    require(payload.kind in CATALOG, "合同类型无效", 422)
    for rows in (payload.clauses, payload.attachments):
        require(len({c.id for c in rows}) == len(rows), "条款或附件编号重复", 422)
        require(all(c.id.strip() and c.heading.strip() and c.text.strip() for c in rows), "条款内容不能为空", 422)
    require(payload.title.strip() and payload.party.strip(), "合同名称和相对方不能为空", 422)


@app.post("/api/contracts/draft")
def generate_draft(payload: DraftRequest):
    authorize("owner")
    require(payload.kind in CATALOG and payload.brief.strip(), "请选择类型并填写起草要求", 422)
    require(agent.modes()["online"], "请配置 DeepSeek 线上模型，或继续手工起草", 503)
    try:
        return {"text": agent.draft_contract(CATALOG[payload.kind]["name"], payload.title, payload.party, payload.brief)}
    except (OSError, ValueError, TypeError, KeyError, AttributeError, subprocess.SubprocessError) as exc:
        raise HTTPException(502, "智能起草未完成，请重试或手工起草") from exc


@app.post("/api/contracts")
def create(payload: Create):
    return persist_new_contract(payload)


class SubmitNewContract(Create):
    request_id: UUID


@app.post("/api/contracts/submit")
def submit_new_contract(payload: SubmitNewContract):
    return persist_new_contract(payload, payload.request_id)


def persist_new_contract(payload, request_id=None):
    authorize("owner")
    validate_contract_input(payload)
    key = "HT-" + (sha256(f"{me()['id']}:{request_id}".encode()).hexdigest()[:24] if request_id else uid()[:10]).upper()
    src_meta = None
    if isinstance(payload.source_file, dict) and payload.source_file.get("id"):
        src_meta = {k: str(payload.source_file[k])[:200] for k in ("id", "name", "digest") if k in payload.source_file}
    item = new_contract(key, payload.title.strip(), payload.party.strip(), payload.kind,
                        [row.model_dump() for row in payload.clauses], [row.model_dump() for row in payload.attachments],
                        our_role=payload.our_role.strip(), deal_context=payload.deal_context.strip()[:6000],
                        source_file=src_meta, input_alerts=payload.input_alerts[:20],
                        skill_id=payload.skill_id.strip(), skill_name=payload.skill_name.strip())
    if payload.agent_intake:
        item["agent_intake"] = True
        item["versions"][0]["intake_missing"] = [s.strip()[:300] for s in payload.missing if s.strip()]
    with database(True) as conn:
        if request_id:
            previous = conn.execute("SELECT body FROM contracts WHERE id=?", (key,)).fetchone()
            if previous:
                return json.loads(previous[0])
        try:
            assigned = accounts.assignees(conn, me(), payload.assignees)
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
        audit(item, "owner", "create", version=1)
        if request_id:
            item.update(status="review", submitted=1)
            audit(item, "owner", "submit", version=1, before="draft", after="review")
        store(conn, item)
        assign_contract(conn, item, assigned)
    return item


@app.post("/api/parse")
def parse_document(filename: str, raw: bytes = Body(media_type="application/octet-stream")):
    require(me()["role"] in {"owner", "reviewer"}, "当前角色无权解析文件", 403)
    require(0 < len(raw) <= 5_000_000, "请选择不超过 5 MB 的文件", 413)
    safe_name = filename.replace("\\", "/").rsplit("/", 1)[-1].strip() or "contract.txt"
    try:
        content, alerts, digest = input_guard.parse_and_scan(safe_name, raw)
    except TypeError as exc:
        raise HTTPException(415, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(422, "文件解析失败，请检查文件格式后重新上传") from exc
    require(content.strip(), "文件无文本层，请完成 OCR 后重新上传", 422)
    require(len(content) <= 100000, "提取正文超过 10 万字，请拆分后导入", 422)
    actor = me()
    with database(True) as conn:
        existing = conn.execute("SELECT id FROM source_files WHERE org=? AND actor=? AND digest=? AND name=?",
                                (actor["org"], actor["id"], digest, safe_name[:200])).fetchone()
        if existing:
            file_id = existing[0]
        else:
            file_id = uid()
            conn.execute("INSERT INTO source_files VALUES(?,?,?,?,?,?,?,?)",
                         (file_id, actor["org"], actor["id"], safe_name[:200], raw, digest,
                          json.dumps(alerts, ensure_ascii=False), stamp()))
    return {"text": content, "alerts": alerts, "source_file": {"id": file_id, "name": safe_name[:200], "digest": digest}}


@app.get("/api/contracts/{key}/source-file")
def download_source_file(key: str):
    with database() as conn:
        c = load(conn, key)
        meta = c.get("source_file") or {}
        require(meta.get("id"), "该合同未关联上传原文件", 404)
        row = conn.execute("SELECT name, content FROM source_files WHERE id=? AND org=?",
                           (meta["id"], me()["org"])).fetchone()
        require(row, "原始文件不存在", 404)
    return Response(row[1], media_type="application/octet-stream", headers={
        "Content-Disposition": "attachment; filename*=UTF-8''" + quote(row[0], safe=""),
        "X-Content-Type-Options": "nosniff",
    })


@app.post("/api/contracts/{key}/proof-files")
def upload_proof(key: str, filename: str, raw: bytes = Body(media_type="application/octet-stream")):
    require(0 < len(raw) <= 10_000_000, "请选择不超过 10 MB 的凭证文件", 413)
    filename = filename.replace("\\", "/").rsplit("/", 1)[-1].strip()
    require(0 < len(filename) <= 200 and not any(ord(char) < 32 for char in filename), "凭证文件名无效", 422)
    actor = me()
    with database(True) as conn:
        contract = load(conn, key)
        allowed = {"owner": "approved", "operator": "signed"}
        require(allowed.get(actor["role"]) == contract["status"], "当前角色或阶段不能上传凭证", 403)
        version = latest(contract)["number"]
        digest = sha256(raw).hexdigest()
        row = conn.execute("""SELECT id FROM proof_files WHERE contract=? AND version=?
            AND actor=? AND digest=? AND name=?""", (key, version, actor["id"], digest, filename)).fetchone()
        if row:
            return {"id": row[0], "name": filename}
        proof_id = uid()
        conn.execute("INSERT INTO proof_files VALUES (?,?,?,?,?,?,?,?)",
                     (proof_id, key, version, actor["id"], filename, raw, digest, stamp()))
    return {"id": proof_id, "name": filename}


def proof_value(conn, contract, values, *, optional=False):
    if file_id := values.get("file_id"):
        row = conn.execute("""SELECT name FROM proof_files WHERE id=? AND contract=? AND version=? AND actor=?""",
                           (file_id, contract["id"], latest(contract)["number"], me()["id"])).fetchone()
        require(row, "凭证文件与当前合同、版本或操作者不匹配", 422)
        return row[0], file_id
    if optional and not values.get("proof"):
        return "", None
    require(not contract.get("agent_intake"), "请上传有效的原始凭证文件", 422)
    proof = str(values.get("proof", "")).strip()
    require(proof, "请提交有效凭证", 422)
    return proof[:500], None


@app.get("/api/contracts/{key}/proof-files/{file_id}")
def download_proof(key: str, file_id: str):
    with database() as conn:
        load(conn, key)
        row = conn.execute("SELECT name,content FROM proof_files WHERE id=? AND contract=?", (file_id, key)).fetchone()
        require(row, "凭证文件不存在", 404)
    return Response(row[1], media_type="application/octet-stream", headers={
        "Content-Disposition": "attachment; filename*=UTF-8''" + quote(row[0], safe=""),
        "X-Content-Type-Options": "nosniff",
    })


def result_for(conn, contract, job_id, kind):
    row = conn.execute("""SELECT result FROM agent_jobs WHERE id=? AND contract=? AND user_id=?
        AND version=? AND kind=? AND status='done'""",
        (job_id, contract["id"], me()["id"], latest(contract)["number"], kind)).fetchone()
    require(row, "Agent 结果不存在或已失效")
    return json.loads(row[0])


def legal_review_open(c):
    if latest(c)["number"] != c.get("submitted"):
        return False
    if c["status"] == "review":
        return True
    historical = [r for r in c["reviews"] if r["version"] == c["submitted"]]
    return (c["status"] == "returned" and bool(historical)
            and all(r.get("source") != "approval" for r in historical)
            and not any(b["version"] == c["submitted"] for b in c.get("return_batches", [])))


@app.post("/api/contracts/{key}/legal-preparation")
def ensure_legal_preparation(key: str):
    authorize("reviewer")
    with database(True) as conn:
        c = load(conn, key)
        if legal_review_open(c):
            args = (key, c["submitted"])
            row = conn.execute("""SELECT status,result FROM agent_jobs WHERE contract=? AND version=?
                AND kind='review'""", args).fetchone()
            # A first-time review already includes suggestions. Backfill old reports on demand.
            if not row or row[0] == "stale" or (row[0] == "done" and
                    ("changes" not in json.loads(row[1] or "{}") or c["status"] == "returned")):
                now = int(time.time())
                conn.execute("""INSERT INTO agent_jobs(id,contract,version,kind,stage,user_id,status,created,updated)
                    VALUES (?,?,?,'legal_suggestions',?,?,'queued',?,?)
                    ON CONFLICT(contract,version,kind) DO NOTHING""",
                    (uid(), *args, c["status"], me()["id"], now, now))
    return {"ok": True}


def save_review_clause(conn, contract, cmd):
    enforce(cmd, "reviewer", contract, "review")
    version, value = latest(contract), cmd.value
    require(value.get("version") == version["number"] == contract["submitted"], "送审版本已变更")
    row = select_item(version["clauses"], value.get("clause"))
    text = value.get("text")
    require(isinstance(text, str) and 0 < len(text.strip()) <= 100000, "请输入本条的完整正文", 422)
    job_id = value.get("id")
    job = conn.execute("""SELECT j.status,p.body,j.result FROM agent_jobs j LEFT JOIN job_preview p ON p.job=j.id
        WHERE j.id=? AND j.contract=? AND j.version=? AND j.user_id=? AND j.stage='review'
        AND j.kind IN ('review','legal_suggestions') AND j.status IN ('queued','running','failed','done')""",
        (job_id,contract["id"],version["number"],me()["id"])).fetchone()
    require(job, "本版审查任务已变更，请刷新")
    checkpoint = json.loads(job[1] or "{}").get("checkpoint", {})
    # Older completed reports may predate streamed checkpoints.
    if job[0] == "done" and not checkpoint:
        report = json.loads(job[2] or "{}")
        require("changes" in report, "请先加载本版条款审查任务")
        changes = {r["clause"]:r for r in report["changes"]}
        issues = {r["id"]:r["issue"] for r in report["issues"]}
        for source in report["evidence"]:
            key = source["id"]
            if source["kind"] == "clause" and key not in checkpoint:
                change = changes.get(key, {})
                checkpoint[key] = dict(quote=source["text"],issue="；".join(issues[i] for i in change.get("reviews",[])),
                    text=change.get("text",""),sources=change.get("sources",[]),policy_sources=change.get("policy_sources",[]))
    key = row["id"]
    previous = checkpoint.get(key, {})
    changed = text.strip() != row["text"].strip()
    require(changed or not previous.get("issue"), "如决定沿用原条款，请在审核列表选择保留原文", 422)
    checkpoint[key] = dict(previous,manual=True,quote=previous.get("quote") or row["text"][:80],
                           issue=(previous.get("issue") or "法务已修改本条措辞。") if changed else "",
                           text=text.strip() if changed else "")
    complete = all(c["id"] in checkpoint for c in version["clauses"])
    result = legal_stream.review_report(version,checkpoint) if complete else None
    preview = dict(text="",checkpoint=checkpoint,completed=len(checkpoint),total=len(version["clauses"]))
    conn.execute("INSERT OR REPLACE INTO job_preview VALUES(?,?)", (job_id,json.dumps(preview,ensure_ascii=False)))
    conn.execute("""UPDATE agent_jobs SET status=?,result=?,error=NULL,lease=0,updated=? WHERE id=?""",
                 ("done" if complete else "queued",json.dumps(result,ensure_ascii=False) if complete else None,int(time.time()),job_id))


def retained_findings(conn, contract, values):
    reasons = values.get("retained", {})
    require(isinstance(reasons, dict), "保留意见格式无效", 422)
    escalated = values.get("escalated", [])
    require(isinstance(escalated,list) and all(isinstance(x,str) and x in reasons for x in escalated), "请核对提请审批的条款",422)
    if not reasons:
        return []
    report = result_for(conn,contract,values.get("id"),values.get("kind","review"))
    issues = {item["clause"]:item["issue"] for item in report.get("issues",[]) if item.get("clause")}
    policy_by_clause = {change["clause"]:change.get("policy_sources", []) for change in report.get("changes", [])}
    saved = []
    for key,reason in reasons.items():
        require(key in issues and key not in values.get("clauses",[]) and isinstance(reason,str)
                and len(reason.strip()) <= 1500, "保留项须属于本版未采纳的建议，选填理由最多 1500 字",422)
        finding = dict(clause=key,issue=issues[key],reason=reason.strip())
        if policy_by_clause.get(key):
            finding["policy_sources"] = policy_by_clause[key]
        if key in escalated:
            finding["escalate"] = True
        saved.append(finding)
    return saved


def approval_exceptions(contract, number):
    items = []
    for report in [*contract.get("return_batches", []), *contract.get("review_conclusions", [])]:
        if report["version"] == number:
            items.extend(dict(clause=r["clause"], issue=r["issue"], kind="clause", policy_sources=r.get("policy_sources", []))
                         for r in report.get("retained",[]) if r.get("escalate"))
    for review in contract["reviews"]:
        if review["version"] >= number:
            continue
        checks = [(int(v), item["state"]) for v,item in review.get("checks",{}).items() if int(v)<=number]
        tracked = checks or review.get("source") in ("approval_referral","business_fact")
        if tracked and max(checks, default=(0,"open"))[1] != "resolved":
            items.append(dict(clause=review["clause"], issue=review["text"], kind=review.get("target_kind","clause")))
    version = next((v for v in contract["versions"] if v["number"]==number),None)
    for row in (version or {}).get("clauses", []):
        if ("期限" in row["heading"] and re.fullmatch(r"[0-9０-９.． ]+",row["text"].strip())
                and not any(i["clause"]==row["id"] and i["kind"]=="clause" for i in items)):
            items.append(dict(clause=row["id"],kind="clause",issue=f"「{row['heading']}」仅填写了「{row['text'].strip()}」，请确认计量单位及起算依据。"))
    return items


def manual_review(conn,c,cmd):
    enforce(cmd,"reviewer",c,"review")
    value,version = cmd.value,latest(c)
    require(value.get("version")==version["number"]==c["submitted"], "送审版本已变更")
    text = value.get("text")
    require(value.get("checked") is True and isinstance(text,str) and 0<len(text.strip())<=3000,
            "请确认完整复核并填写结论",422)
    edits = value.get("changes", {})
    require(isinstance(edits,dict), "人工修改格式无效",422)
    conclusion = dict(version=c["submitted"],user=me()["id"],at=stamp(),text=text.strip(),method="manual",
                      decision="return" if edits else "pass")
    if not edits:
        c.setdefault("review_conclusions",[]).append(conclusion)
        c["status"] = "approval"
        return
    clauses = {r["id"]:r["text"] for r in version["clauses"]}
    changes,notes = [],[]
    for key,proposal in edits.items():
        require(key in clauses and isinstance(proposal,str) and 0<len(proposal.strip())<=100000
                and proposal.strip()!=clauses[key].strip(),"请核对拟改条款和替换正文",422)
        note = dict(id=uid(),version=c["submitted"],clause=key,at=stamp(),text=text.strip(),source="legal_manual")
        notes.append(note)
        changes.append(dict(clause=key,text=proposal.strip(),reviews=[note["id"]]))
    batch = dict(id=uid(),version=c["submitted"],reviews=[n["id"] for n in notes],at=stamp(),user=me()["id"],manual=True)
    c["reviews"].extend(notes)
    c.setdefault("return_batches",[]).append(batch)
    c.setdefault("review_conclusions",[]).append(conclusion)
    c["status"]="returned"
    save_confirmed_revision(conn,c,batch,changes)


def save_confirmed_revision(conn,c,batch,changes):
    workflow.refresh(conn,c)
    result = dict(batch=batch["id"],changes=changes,issues=[],evidence=[],calls=[],obligations=[],
                  summary=f"法务已确认 {len(changes)} 条拟改正文。")
    conn.execute("""UPDATE agent_jobs SET status='done',result=?,error=NULL,lease=0,updated=?
        WHERE contract=? AND version=? AND kind='revision'""",
        (json.dumps(result,ensure_ascii=False),int(time.time()),c["id"],c["submitted"]))


def handoff_legal_suggestions(conn, c, cmd):
    enforce(cmd, "reviewer", c, "review", "returned")
    require(legal_review_open(c) and cmd.value.get("version") == c["submitted"], "该送审版本已处理")
    kind = cmd.value.get("kind")
    require(kind in ("review", "legal_suggestions"), "无效的审稿记录", 422)
    report = result_for(conn, c, cmd.value.get("id"), kind)
    selected = cmd.value.get("clauses")
    suggestions = {ch["clause"]: ch for ch in report.get("changes", [])}
    require(isinstance(selected, list) and bool(selected)
            and all(isinstance(k, str) and k in suggestions for k in selected)
            and len(set(selected)) == len(selected), "请选择本次审查生成的条款建议", 422)
    business = cmd.value.get("business", [])
    require(isinstance(business,list) and all(key in selected for key in business), "业务补充项须属于本轮退回条款", 422)
    edits = cmd.value.get("edits", {})
    originals = {row["id"]: row["text"] for row in latest(c)["clauses"]}
    require(isinstance(edits, dict) and all(
        key in selected and isinstance(text, str) and 0 < len(text.strip()) <= 100000
        and text.strip() != originals[key].strip() for key, text in edits.items()
    ), "调整的正文必须属于已采纳的建议，且与原文不同", 422)
    findings = {issue["id"]: issue for issue in report["issues"]}
    notes, changes = [], []
    for clause in selected:
        suggestion = suggestions[clause]
        reasons = [findings[ref] for ref in suggestion["reviews"]]
        note = dict(id=uid(), version=c["submitted"], clause=clause, at=stamp(),
                    text="\n".join(r["issue"] for r in reasons), source="legal_manual" if suggestion.get("manual") else "legal_ai")
        if clause in edits:
            note["reviewer_text"] = edits[clause].strip()
        note["sources"] = suggestion.get("sources",[])
        if clause in business:
            note["source"] = "business_fact"
        notes.append(note)
        proposed = originals[clause] if clause in business else note.get("reviewer_text", suggestion["text"])
        changes.append(dict(clause=clause, text=proposed, reviews=[note["id"]]))
    batch = dict(id=uid(), version=c["submitted"], reviews=[n["id"] for n in notes],
                 user=me()["id"], at=stamp(), review_job=cmd.value["id"], selected=selected, retained=retained_findings(conn,c,cmd.value))
    c["reviews"].extend(notes)
    for retained in batch["retained"]:
        if retained.get("escalate"):
            c["reviews"].append(dict(id=uid(), version=c["submitted"], clause=retained["clause"], at=stamp(),
                                     source="approval_referral", text=retained["issue"]))
    c.setdefault("return_batches", []).append(batch)
    c["status"] = "returned"
    for run in c["runs"]:
        if run["version"] == c["submitted"] and run["status"] in {"ready", "waiting"}:
            run["status"] = "stale"
    save_confirmed_revision(conn,c,batch,changes)


class Command(BaseModel):
    role: str
    action: str
    rev: int
    value: dict = Field(default_factory=dict)


def enforce(command, actor, contract, *states):
    require(command.role == actor, "当前角色没有此操作权限", 403)
    require(contract["status"] in states, "当前合同状态不允许此操作")


def select_item(rows, key, field="id"):
    result = next((row for row in rows if row[field] == key), None)
    require(result is not None, "指定记录不存在", 404)
    return result


def check_contract(contract):
    checks = CATALOG[contract["kind"]]["checks"] + contract["custom_checks"]
    items = []
    for check in checks:
        hints = re.findall(r"[\u4e00-\u9fff]{2}", check)
        sources = [row for row in latest(contract)["clauses"]
                   if any(hint in row["heading"] or hint in row["text"] for hint in hints)]
        items.append(dict(check=check, version=latest(contract)["number"], status="待人工核实",
                          sources=[dict(id=row["id"], heading=row["heading"], excerpt=row["text"][:180]) for row in sources[:3]]))
    return items


def extract_fields(contract):
    fields = CATALOG[contract["kind"]]["fields"]
    clauses = latest(contract)["clauses"]
    output = []
    for field in fields:
        hints = re.findall(r"[\u4e00-\u9fff]{2}", field)
        source = next((row for row in clauses if field in row["heading"]), None)
        if not source:
            source = next((row for row in clauses if any(hint in row["heading"] for hint in hints)), None)
        output.append(dict(name=field, clause=source["id"] if source else None,
                           value=source["text"] if source else None))
    return output


def execution(contract, value, role="owner"):
    version = latest(contract)
    is_assessment = role == "reviewer"
    if is_assessment:
        target = select_item(version["clauses"], value.get("clause"))
        checks = CATALOG[contract["kind"]]["checks"] + contract["custom_checks"]
        review = dict(id=None, version=version["number"], clause=target["id"],
                      text="对本条款做风险初筛，适用检查项：" + "、".join(checks))
    else:
        review = select_item(contract["reviews"], value.get("review"))
    require(review["version"] == version["number"], "审查意见属于旧版本")
    clause = select_item(version["clauses"], review["clause"])
    mode = value.get("mode", "demo")
    require(mode in {"fixed", "demo", "harness"}, "运行模式无效", 422)
    require(mode != "demo" or contract["demo"], "模拟查证仅供模拟合同使用", 422)
    run = dict(id=uid(), version=version["number"], review=review["id"], clause=clause["id"],
               status="waiting", mode=mode, actor=role, events=[], evidence=[], proposal="",
               purpose="assessment" if is_assessment else "revision",
               at=stamp(), config=contract["config"], error="")
    source = dict(kind="clause", id=clause["id"], title=clause["heading"], text=clause["text"])
    run["evidence"].append(source)
    selected = re.search(r"附件\s*([A-Za-z0-9]+)", clause["text"])
    evidence = []
    if selected:
        evidence = [a for a in version["attachments"] if a["id"].casefold() == selected[1].casefold()]
    if mode == "harness":
        from harness_bridge import run_harness
        return run_harness(run, version, review)
    if mode == "fixed":
        run["proposal"] = str(value.get("proposal", "")).strip()
        require(len(run["proposal"]) <= 100000, "修订内容超过 10 万字", 422)
        run["status"] = "ready" if run["proposal"] else "failed"
        run["error"] = "" if run["proposal"] else "修订内容为空，请重新输入"
        run["events"] = [dict(tool="固定流程：定位条款", outcome=f"读取 V{version['number']} · 第 {clause['id']} 条")]
        return run
    run["events"] = [dict(tool="读取审查意见", outcome="已定位退回意见"),
                     dict(tool="读取指定版本", outcome=f"V{version['number']} · 第 {clause['id']} 条")]
    if selected:
        run["events"].append(dict(tool="读取关联附件", outcome=f"附件 {selected[1]}" if evidence else "未找到引用附件"))
    for attachment in evidence:
        run["evidence"].append(dict(kind="attachment", id=attachment["id"], title=attachment["heading"], text=attachment["text"]))
    run["error"] = "正文与附件的验收口径需要法务确认" if evidence else "现有材料不足以确定改写内容"
    return run


def deadline(item, obligations):
    if item.get("mode")=="weekly" and item.get("next_due"):
        return item["next_due"]
    if item.get("amended_due"):
        return item["amended_due"]
    due = item.get("due") or ""
    if item.get("offset") is not None and item.get("after"):
        keys = fulfillment.parent_ids(item)
        dates = [x["completed_at"] for x in obligations if x["id"] in keys and x.get("completed_at")]
        if len(dates) != len(keys):
            return ""
        last = max(datetime.fromisoformat(at).astimezone().date() for at in dates)
        due = (last + timedelta(days=item["offset"])).isoformat()
    return due


def due_status(item, obligations):
    if item["status"] != "active":
        return item["status"]
    finished = {x["id"] for x in obligations if x["status"]=="done"}
    if any(key not in finished for key in fulfillment.parent_ids(item)):
        return "blocked"
    due = deadline(item, obligations)
    return "overdue" if due and due < date.today().isoformat() else "ready"


def candidates(contract):
    created = []
    for clause in latest(contract)["clauses"]:
        name, body = clause["heading"], clause["text"]
        kind = None
        if any(key in name for key in ("付款", "结算", "费用")) and re.search(r"付[款费]|支付", body):
            kind = "付款"
        elif "验收" in name and "验收" in body:
            kind = "验收"
        elif any(key in name for key in ("交付", "里程碑")) and re.search(r"交付|提交", body):
            kind = "交付"
        elif contract["kind"] == "license" and "期限" in name and "到期" in body:
            kind = "到期提醒"
        if not kind:
            continue
        match = re.search(r"(20\d{2})年(\d{1,2})月(\d{1,2})日", body)
        due = ""
        if match:
            try:
                due = date(*map(int, match.groups())).isoformat()
            except ValueError:
                pass
        amount = re.search(r"(?:人民币|[¥￥])\s*([0-9,.]+)\s*元", body) if kind == "付款" else None
        created.append(dict(id=uid(), kind=kind, clause=clause["id"], source=body, version=latest(contract)["number"],
                            owner="operator", status="candidate", due=due, after="", amount=amount[1] if amount else "",
                            offset=None, proof="", history=[], config=contract["config"]))
    bind_dependencies(created)
    return created


def bind_receipt_terms(item):
    if fulfillment.obligation_type(item["kind"]) != "付款" or not re.search(r"验收|终验|初验|复验", item["source"]):
        return
    match = re.search(r"(?:收到|收取|收齐)[^，。；]{0,16}发票后\s*([0-9]{1,4})\s*(?:个)?自然日", item["source"])
    if match:
        item.update(receipt_terms=True, offset=int(match[1]))


def bind_dependencies(items, additions=None):
    for item in items if additions is None else additions:
        source = item["source"]
        dependency = None
        bind_receipt_terms(item)
        if fulfillment.obligation_type(item["kind"]) == "付款" and re.search(r"(?:验收|终验|初验|复验).{0,20}后", source):
            dependency = "验收"
            offset = re.search(r"(?:验收|终验|初验|复验)(?:合格|通过|完成)?(?:之日)?后\s*(\d{1,4})\s*(?:个?自然)?日内", source)
            item["offset"] = int(offset[1]) if offset else item.get("offset")
        if fulfillment.obligation_type(item["kind"]) == "验收" and re.search(r"交付|部署报告", source):
            dependency = "交付"
        if dependency:
            item["dependency_kind"] = dependency
            peers = [x for x in items if fulfillment.obligation_type(x["kind"]) == dependency and x["id"] != item["id"]]
            item["after"] = peers[0]["id"] if len(peers) == 1 else ""
            item["needs_dependency"] = len(peers) != 1


@app.post("/api/contracts/{key}/command")
def command(key: str, cmd: Command):
    authorize(cmd.role)
    value, action = cmd.value, cmd.action
    if (action == "run" and value.get("mode") == "harness") or action == "assess":
        with database() as conn:
            original = load(conn, key)
        if action == "assess":
            enforce(cmd, "reviewer", original, "review")
            value = dict(value, mode="harness")
        else:
            enforce(cmd, "owner", original, "returned")
            require(not any(b["version"] == original.get("submitted") for b in original.get("return_batches", [])),
                    "请在整版对比中办理本轮退回意见")
        require(cmd.rev == original["rev"], "记录已更新，请刷新后再试")
        result = execution(original, value, cmd.role)
    with database(True) as conn:
        c = load(conn, key)
        before = c["status"]
        if action == "accept" and cmd.role == "owner":
            previous = next((r for r in c["runs"] if r["id"] == value.get("id") and r["status"] == "accepted"), None)
            if previous:
                return c
        if action == "accept_return" and cmd.role == "owner":
            if any(v.get("return_job") == value.get("id") for v in c["versions"] if v.get("return_job")):
                return c
        require(cmd.rev == c["rev"], "记录已更新，请刷新后再试")
        version = latest(c)
        batch = next((b for b in c.get("return_batches", []) if b["version"] == c.get("submitted")), None)
        if batch and before == "returned":
            require(action not in {"run", "accept", "open_prepared_revision"}, "请在整版对比中确认本轮法务意见")
        if c.get("agent_intake"):
            require(action != "resolve"
                    and (action != "run" or value.get("mode") == "harness"),
                    "该合同请通过 Agent 生成候选结果后确认", 409)
        if action == "save_draft":
            enforce(cmd, "owner", c, "draft", "returned")
            require(before == "draft" or version["number"] > (c.get("submitted") or 0), "请先采纳本轮修订，再继续编辑新版本")
            try:
                draft = Create.model_validate(value)
            except ValueError as exc:
                raise HTTPException(422, "请填写有效的合同名称、相对方和正文") from exc
            validate_contract_input(draft)
            clauses = [row.model_dump() for row in draft.clauses]
            attachments = [row.model_dump() for row in draft.attachments]
            if clauses != version["clauses"] or attachments != version["attachments"]:
                if before == "returned":
                    version["clauses"] = clauses
                    version["attachments"] = attachments
                    version["at"] = stamp()
                    version["actor"] = cmd.role
                else:
                    c["versions"].append(dict(number=version["number"] + 1, actor=cmd.role, at=stamp(),
                                              clauses=clauses, attachments=attachments))
                for run in c["runs"]:
                    if run["status"] in {"ready", "waiting"}:
                        run["status"] = "stale"
            c.update(title=draft.title.strip(), party=draft.party.strip(), kind=draft.kind, our_role=draft.our_role.strip())
        elif action == "classify":
            enforce(cmd, "owner", c, "draft")
            require(value.get("kind") in CATALOG, "合同类型无效", 422)
            c["kind"] = value["kind"]
            if "our_role" in value:
                c["our_role"] = str(value.get("our_role") or "").strip()[:40]
            c["custom_checks"] = [str(x).strip()[:180] for x in value.get("checks", [])[:20] if str(x).strip()]
        elif action == "submit":
            enforce(cmd, "owner", c, "draft", "returned")
            require(before != "returned" or version["number"] > c["submitted"], "请先确认修订并生成新版本")
            c.update(status="review", submitted=version["number"])
        elif action == "withdraw":
            enforce(cmd, "owner", c, "review")
            require(value.get("version", c["submitted"]) == c["submitted"] == version["number"], "送审版本已变更")
            c["status"] = "draft"
        elif action == "reopen_approved":
            enforce(cmd, "owner", c, "approved")
            require(not c.get("online_signing"), "请先撤销线上签署邀请，再退回修订")
            require(value.get("version", c["submitted"]) == c["submitted"] == version["number"], "获批版本已变更")
            row = select_item(version["clauses"], value.get("clause"))
            note = str(value.get("text", "")).strip()[:3000]
            require(note, "请填写签前退回修订原因", 422)
            review = dict(id=uid(), version=c["submitted"], clause=row["id"], target_kind="clause",
                          text=note, at=stamp(), source="owner_reopen")
            c["reviews"].append(review)
            c.setdefault("return_batches", []).append(approval_return_batch(review))
            c["status"] = "returned"
        elif action == "void_contract":
            enforce(cmd, "owner", c, "draft", "returned", "approved")
            require(not c.get("online_signing"), "请先撤销线上签署邀请，再作废合同")
            reason = str(value.get("text", "")).strip()[:500]
            require(reason, "请填写合同作废原因", 422)
            c["voided"] = dict(reason=reason, user=me()["id"], at=stamp(), from_status=before)
            c["status"] = "voided"
        elif action == "check_previous_issue":
            enforce(cmd, "reviewer", c, "review")
            require(value.get("version") == version["number"] == c["submitted"], "送审版本已更新")
            issue = select_item(c["reviews"], value.get("id"))
            require(issue["version"] < c["submitted"] and value.get("state") in ("resolved","partial","open"),
                    "请选择上轮问题和复核结果", 422)
            issue.setdefault("checks", {})[str(c["submitted"])] = dict(state=value["state"], user=me()["id"], at=stamp())
        elif action == "save_review_clause":
            save_review_clause(conn,c,cmd)
        elif action == "manual_review":
            manual_review(conn,c,cmd)
        elif action == "handoff_suggestions":
            handoff_legal_suggestions(conn, c, cmd)
        elif action in {"review", "complete_return"}:
            if action == "complete_return":
                enforce(cmd, "reviewer", c, "returned")
                require(not batch and value.get("decision") == "return" and "items" in value
                        and any(r["version"] == c["submitted"] and r.get("source") != "approval" for r in c["reviews"])
                        and not any(r["version"] == c["submitted"] and r.get("source") == "approval" for r in c["reviews"]),
                        "本轮退回意见已归集或不属于法务")
            else:
                enforce(cmd, "reviewer", c, "review")
            require(value.get("version",c["submitted"]) == c["submitted"] == version["number"], "送审版本已失效")
            if value.get("decision") == "return" and "items" in value:
                rows = value["items"]
                require(value.get("version") == version["number"], "请重新打开当前送审版")
                require(isinstance(rows, list) and 0 < len(rows) <= 100, "请选择 1 至 100 项退回意见", 422)
                notes = []
                for entry in rows:
                    require(isinstance(entry, dict), "退回意见格式有误", 422)
                    target, note = entry.get("clause", ""), entry.get("text")
                    require(isinstance(note, str) and 0 < len(note.strip()) <= 3000, "请核对每项退回意见", 422)
                    require(target == "" or any(x["id"] == target for x in version["clauses"]), "引用条款不属于送审版", 422)
                    notes.append(dict(id=uid(), version=c["submitted"], clause=target, text=note.strip(), at=stamp()))
                existing = [r for r in c["reviews"] if r["version"] == c["submitted"]] if action == "complete_return" else []
                if existing:
                    def identity(note):
                        return note["clause"], "".join(note["text"].split()).replace("。。", "。")
                    seen = {identity(note) for note in existing}
                    notes = [note for note in notes if identity(note) not in seen]
                    for run in c["runs"]:
                        if run["version"] == c["submitted"] and run["status"] in {"ready", "waiting"}:
                            run["status"] = "stale"
                    conn.execute("""UPDATE agent_jobs SET status='queued', lease=0, result=NULL, error=NULL, updated=?
                        WHERE contract=? AND version=? AND kind='revision'""", (int(time.time()), key, c["submitted"]))
                c["reviews"].extend(notes)
                c.setdefault("return_batches", []).append(dict(id=uid(), version=c["submitted"],
                    reviews=[note["id"] for note in existing + notes], user=me()["id"], at=stamp()))
                c["status"] = "returned"
            elif value.get("decision") == "return":
                row = select_item(version["clauses"], value.get("clause"))
                note = str(value.get("text", "")).strip()
                require(note, "请填写退回理由", 422)
                c["reviews"].append(dict(id=uid(), version=c["submitted"], clause=row["id"], text=note[:3000], at=stamp()))
                c["status"] = "returned"
            else:
                require(value.get("decision") == "pass", "审查动作无效", 422)
                c.setdefault("review_conclusions", []).append(dict(version=c["submitted"], user=me()["id"],
                    text=str(value.get("text", "")).strip()[:3000], at=stamp(),
                    method="manual" if value.get("manual") else "standard", retained=retained_findings(conn,c,value)))
                c["status"] = "approval"
        elif action in {"run", "assess"}:
            if action == "assess":
                enforce(cmd, "reviewer", c, "review")
            else:
                enforce(cmd, "owner", c, "returned")
            run = result if value.get("mode") == "harness" else execution(c, value)
            c["runs"].append(run)
        elif action == "queue_revision":
            enforce(cmd, "owner", c, "returned")
            require(c["submitted"] == version["number"], "已有修订版本，请重新送审")
        elif action == "accept_return":
            enforce(cmd, "owner", c, "returned")
            require(batch and batch["version"] == version["number"], "退回版本已更新")
            group = "attachments" if batch.get("attachment") else "clauses"
            if batch.get("owner_edit"):
                require(value.get("id") == batch["id"], "请核对本轮审批退回记录")
                replacements = {}
            else:
                result = result_for(conn, c, value.get("id"), "revision")
                require(result.get("batch") == batch["id"] and result.get("changes"), "整版修订尚未准备完成")
                if group == "attachments":
                    require(all(ch["clause"]==batch["attachment"] and ch.get("target_kind")=="attachment" for ch in result["changes"]), "附件修订目标不匹配")
                replacements = {change["clause"]: change["text"] for change in result["changes"]}
            facts = value.get("business_texts", {})
            expected = {r["clause"] for r in c["reviews"] if r["id"] in batch["reviews"] and (batch.get("owner_edit") or r.get("source") == "business_fact")}
            require(isinstance(facts,dict) and set(facts)==expected, "请补全本轮指定的业务条款", 422)
            for clause_key, body in facts.items():
                original = select_item(version[group], clause_key)["text"]
                require(isinstance(body,str) and 0 < len(body.strip()) <= 100000 and body.strip()!=original.strip(),
                        "请填写已核实的完整条款", 422)
                replacements[clause_key] = body.strip()
            extra_edits = value.get("edits", {})
            require(isinstance(extra_edits, dict), "条款修改格式无效", 422)
            for clause_key, body in extra_edits.items():
                select_item(version[group], clause_key)
                require(isinstance(body, str) and 0 < len(body.strip()) <= 100000, "条款内容不能为空", 422)
                replacements[clause_key] = body.strip()
            c["versions"].append(dict(version, number=version["number"] + 1, at=stamp(), actor=cmd.role,
                return_job=value["id"], **{group:[dict(row, text=replacements.get(row["id"], row["text"])) for row in version[group]]}))
            for run in c["runs"]:
                if run["status"] in {"ready", "waiting"}:
                    run["status"] = "stale"
        elif action == "open_prepared_revision":
            enforce(cmd, "owner", c, "returned")
            prepared = result_for(conn, c, value.get("id"), "revision")
            clause = select_item(version["clauses"], prepared.get("target"))
            review = select_item(c["reviews"], prepared.get("review"))
            require(review["version"] == version["number"] and review["clause"] == clause["id"], "退回意见已失效")
            if any(run.get("job") == value["id"] and run["status"] in {"waiting", "ready"} for run in c["runs"]):
                return c
            ready = prepared["status"] == "done" and bool(prepared["proposal"].strip())
            c["runs"].append(dict(id=uid(), job=value["id"], purpose="revision", actor=cmd.role,
                at=stamp(), version=version["number"], clause=clause["id"], mode="harness", review=review["id"],
                proposal=prepared["proposal"] if ready else "", status="ready" if ready else "waiting",
                error="" if ready else "需要法务明确修改口径", evidence=prepared["evidence"], events=prepared["calls"]))
        elif action == "resolve_source":
            enforce(cmd, "reviewer", c, "returned")
            run = select_item(c["runs"], value.get("id"))
            require(run["status"] == "waiting" and run["version"] == version["number"] and run.get("job"),
                    "只能确认当前版本的 Agent 修订依据")
            evidence = next((item for item in run["evidence"] if item["kind"] == value.get("kind")
                             and item["id"] == value.get("source")), None)
            require(evidence, "请选择 Agent 已验证的依据", 422)
            review = select_item(c["reviews"], run["review"])
            review["guidance"] = {field: evidence[field] for field in ("kind", "id", "title")}
            run["status"] = "stale"
            conn.execute("""UPDATE agent_jobs SET status='queued', result=NULL, error=NULL, attempts=0, lease=0, updated=?
                WHERE id=? AND contract=? AND version=? AND kind='revision' AND status='done'""",
                (int(time.time()), run["job"], key, version["number"]))
        elif action == "resolve":
            enforce(cmd, "reviewer", c, "returned", "draft")
            run = select_item(c["runs"], value.get("id"))
            require(run.get("purpose", "revision") == "revision" and run["version"] == version["number"] and run["status"] == "waiting", "该任务无法补充意见")
            require(str(value.get("proposal", "")).strip(), "请填写法务确认文本", 422)
            run.update(proposal=str(value["proposal"]).strip()[:100000], status="ready", error="", resolution_at=stamp())
        elif action in {"accept", "reject"}:
            enforce(cmd, "owner", c, "returned", "draft")
            run = select_item(c["runs"], value.get("id"))
            require(run.get("purpose", "revision") == "revision" and run["version"] == version["number"] and run["status"] in {"waiting", "ready"}, "该任务已失效")
            if action == "reject":
                run["status"] = "rejected"
                if run.get("job"):
                    conn.execute("""UPDATE agent_jobs SET status='queued', result=NULL, error=NULL, attempts=0, lease=0, updated=?
                        WHERE id=? AND contract=? AND version=? AND kind='revision' AND status='done'""",
                        (int(time.time()), run["job"], key, version["number"]))
            else:
                require(run["status"] == "ready" and run["proposal"].strip(), "修订内容尚未确认")
                proposal = run["proposal"].strip()
                row = select_item(version["clauses"], run["clause"])
                require(proposal != row["text"].strip(), "修订内容没有变化")
                c["versions"].append(dict(number=version["number"] + 1, at=stamp(), actor=cmd.role,
                     attachments=version["attachments"], clauses=[dict(x, text=proposal) if x["id"] == row["id"] else x for x in version["clauses"]]))
                run["status"] = "accepted"
                for other in c["runs"]:
                    if other["status"] in {"waiting", "ready"}:
                        other["status"] = "stale"
        elif action in {"approve", "return_approval"}:
            exceptions = approval_exceptions(c, version["number"])
            enforce(cmd, "approver", c, "approval")
            require(value.get("version", c["submitted"]) == c["submitted"] == version["number"], "送审版本已失效")
            note = str(value.get("text", "")).strip()[:3000]
            if action == "return_approval":
                kind = value.get("target_kind", "clause")
                require(kind in ("clause","attachment"), "退回材料类型无效", 422)
                row = select_item(version["attachments" if kind=="attachment" else "clauses"], value.get("clause"))
                require(note, "请填写审批退回意见", 422)
                review = dict(id=uid(), version=c["submitted"], clause=row["id"], target_kind=kind,
                              text=note, at=stamp(), source="approval")
                c["reviews"].append(review)
                if kind=="attachment":
                    c.setdefault("return_batches", []).append(dict(id=uid(),version=c["submitted"],reviews=[review["id"]],
                        attachment=row["id"],user=me()["id"],at=stamp()))
                else:
                    c.setdefault("return_batches", []).append(approval_return_batch(review))
            if action == "approve" and exceptions:
                require(value.get("accept_exceptions") is True, "请确认本版待决定事项，或退回修订")
            c["approvals"].append(dict(version=c["submitted"], at=stamp(), actor=cmd.role,
                                      accepted_exceptions=exceptions if action=="approve" else [],
                                      user=me()["id"], name=me()["name"], text=note, decision=action))
            c["status"] = "approved" if action == "approve" else "returned"
        elif action == "sign":
            enforce(cmd, "owner", c, "approved")
            require(not c.get("online_signing"), "本版已发起线上签署，请由双方完成签署")
            proof, proof_id = proof_value(conn, c, value)
            require(bool(c["approvals"]) and c["approvals"][-1].get("decision","approve") == "approve"
                    and value.get("version") == c["submitted"] == version["number"] == c["approvals"][-1]["version"], "签署版本与审批版本不符")
            c["signature"] = dict(version=version["number"], proof=proof, proof_id=proof_id, at=stamp())
            c["obligations"] = [] if c.get("agent_intake") else candidates(c)
            c["status"] = "signed"
        elif action == "import_obligations":
            enforce(cmd, "operator", c, "signed")
            require(not c.get("agent_obligations_imported"), "本版候选结果已核对")
            prepared = result_for(conn, c, value.get("id"), "obligations")
            rows = prepared.get("extracted")
            require(isinstance(rows, list) and prepared["status"] == "done", "履约提取尚未完成")
            selected = value.get("selected", list(range(len(rows))))
            require(isinstance(selected, list) and all(type(i) is int and 0 <= i < len(rows) for i in selected),
                    "候选义务选择无效", 422)
            additions = []
            existing = c["obligations"]
            for index in dict.fromkeys(selected):
                row = rows[index]
                source_kind = row.get("source_kind", "clause")
                material = select_item(version["attachments" if source_kind == "attachment" else "clauses"], row["clause"])
                quote, name = row["quote"], row["kind"]
                require(quote and quote in material["text"] and source_kind in {"clause", "attachment"}, "签署版引用无效")
                if any(x.get("source_kind", "clause") == source_kind and x["clause"] == row["clause"]
                       and x["kind"] == name and quote in x["source"] for x in existing):
                    continue
                amount, due, extra = fulfillment.quoted_terms(material["text"],quote,name)
                item = dict(id=uid(), kind=name, clause=row["clause"], source=quote, source_kind=source_kind,
                            version=version["number"], owner="operator", status="candidate", due=due,
                            after="", offset=None, amount=amount, amount_source=extra or (quote if amount else ""), proof="", history=[], config=c["config"])
                additions.append(item)
                existing.append(item)
            bind_dependencies(existing, additions)
            if value.get("quick_enable") is True:
                for item in additions:
                    if (not item.get("after") and not item.get("needs_dependency")
                            and not re.search(r"日|时|周|月|期限|工单|验收|付款|发票|收到|完成后|通过后|待确认|约定", item["source"])):
                        item["status"] = "active"
                        item["history"].append(dict(event="核对并启用",proof="",at=stamp()))
            c["agent_obligations_imported"] = True
        elif action == "confirm_empty_plan":
            enforce(cmd, "operator", c, "signed")
            require(value.get("version")==c["signature"]["version"] and not c["obligations"], "请重新核对签署版任务清单")
            c["empty_plan"] = dict(version=value["version"], user=me()["id"], at=stamp())
            c["manual_plan_checked"] = True
        elif action == "confirm_manual_plan":
            enforce(cmd, "operator", c, "signed")
            require(not c.get("manual_plan_checked"), "本版已完成人工核对")
            require(value.get("version") == c["signature"]["version"], "请核对当前签署版")
            c["manual_plan_checked"] = True
        elif action == "exclude_obligation":
            enforce(cmd, "operator", c, "signed")
            item = select_item(c["obligations"], value.get("id"))
            require(item["status"] == "candidate", "只能排除尚未启用的候选义务")
            require(not any(item["id"] in fulfillment.parent_ids(x) for x in c["obligations"]), "仍有任务依赖此项，请先核对前置关系")
            reason = str(value.get("proof", "")).strip()
            require(bool(reason), "请注明排除原因", 422)
            c.setdefault("excluded_obligations", []).append(dict(item, reason=reason[:500], at=stamp()))
            c["obligations"].remove(item)
        elif action == "record_ticket":
            enforce(cmd,"operator",c,"signed")
            item = select_item(c["obligations"],value.get("id"))
            require(item.get("mode")=="ticket" and due_status(item,c["obligations"]) in ("ready","overdue"),"当前任务不能登记工单")
            try:
                item["history"].append(dict(fulfillment.record_ticket(item,value),at=stamp()))
            except ValueError as exc:
                raise HTTPException(422,str(exc)) from exc
        elif action in {"add_obligation", "activate", "complete", "return_proof", "submit_rectification", "amend_due"}:
            enforce(cmd, "operator", c, "signed")
            if action == "add_obligation":
                source_kind = value.get("source_kind", "clause")
                require(source_kind in {"attachment", "clause"}, "材料类型无效", 422)
                clause = select_item(version["attachments" if source_kind == "attachment" else "clauses"], value.get("clause"))
                name = str(value.get("kind", "")).strip()
                require(name, "请填写义务名称", 422)
                due = str(value.get("due", ""))
                if due:
                    try:
                        date.fromisoformat(due)
                    except ValueError as exc:
                        raise HTTPException(422, "到期日期格式无效") from exc
                after = str(value.get("after", ""))
                if after:
                    select_item(c["obligations"], after)
                c["obligations"].append(dict(id=uid(), kind=name[:100], clause=clause["id"], source=clause["text"], source_kind=source_kind, version=version["number"],
                       owner="operator", status="candidate", due=due, after=after, offset=None, proof="", history=[], config=c["config"]))
                new_item = c["obligations"][-1]
                bind_dependencies(c["obligations"], [new_item])
                if after:
                    new_item["after"] = after
            else:
                item = select_item(c["obligations"], value.get("id"))
                if action == "activate":
                    require(item["status"] == "candidate", "任务已确认")
                    bind_receipt_terms(item)
                    parent_id = value.get("after", item.get("after", ""))
                    inferred_parent = item.get("needs_dependency") or item.get("dependency_kind") or (
                        not item.get("receipt_terms") and item.get("after") and item.get("offset") is not None
                    )
                    if inferred_parent:
                        require(parent_id, "请先关联约定的前置任务")
                    if parent_id:
                        parent = select_item(c["obligations"], parent_id)
                        if inferred_parent:
                            require(fulfillment.obligation_type(parent["kind"]) == (item.get("dependency_kind") or ("验收" if fulfillment.obligation_type(item["kind"]) == "付款" else "交付")), "前置任务类型不匹配")
                        require(fulfillment.validate_parent(c["obligations"], item["id"], parent_id), "前置关系不能形成循环")
                    extra = value.get("additional_parents",[])
                    require(isinstance(extra,list) and all(isinstance(k,str) and k and k!=parent_id
                            and fulfillment.validate_parent(c["obligations"],item["id"],k) for k in extra)
                            and len(set(extra))==len(extra) and (not extra or parent_id), "请核对前置任务，不能重复或形成循环",422)
                    if item.get("receipt_terms"):
                        parents = [x for x in c["obligations"] if x["id"] in [parent_id,*extra]]
                        require(any(fulfillment.obligation_type(x["kind"]) == "验收" for x in parents) and any("票" in x["kind"] and fulfillment.obligation_type(x["kind"]) != "验收" for x in parents)
                                and len(parents)>=2, "本条付款同时以验收和收票为前提，请关联两个任务，缺项可先补录", 422)
                    item.update(after=parent_id, additional_parents=extra, needs_dependency=False)
                    days = value.get("offset_days")
                    if days is not None and item.get("receipt_terms"):
                        require(days==item["offset"], "付款天数应与签署条款一致", 422)
                    if days is not None:
                        require(parent_id and type(days) is int and 0<=days<=3650, "请核对前置任务及自然日天数",422)
                        item["offset"] = days
                        item["due"] = ""
                    try:
                        item.update(fulfillment.plan_dates(value,value.get("mode","once")))
                    except ValueError as exc:
                        raise HTTPException(422,str(exc)) from exc
                    if "due" in value and value["due"] != (item.get("due") or ""):
                        require(not item.get("amended_due") and item.get("offset") is None, "期限已由补充协议或前置条件确定")
                        try:
                            confirmed_due = date.fromisoformat(value["due"]).isoformat() if value["due"] else ""
                        except (ValueError, TypeError) as exc:
                            raise HTTPException(422, "到期日期格式无效") from exc
                        item["history"].append(dict(event="核对约定日期", proof="依据签署材料确认", old_due=item.get("due",""), new_due=confirmed_due, at=stamp()))
                        item["due"] = confirmed_due
                    item["status"] = "active"
                elif action == "complete":
                    require(due_status(item, c["obligations"]) in {"ready", "overdue", "rechecking"}, "任务尚未确认、整改未提交或前置条件未满足")
                    rechecked = item["status"] == "rechecking"
                    proof, proof_id = proof_value(conn, c, value, optional=True)
                    weekly = item.get("mode")=="weekly"
                    if weekly:
                        scheduled = date.fromisoformat(item["next_due"])
                        following = scheduled + timedelta(days=7)
                        item["history"].append(dict(event="完成本期巡检",period=scheduled.isoformat(),proof=proof,proof_id=proof_id,at=stamp()))
                        item["status"] = "active"
                        item["next_due"] = following.isoformat() if following<=date.fromisoformat(item["service_end"]) else ""
                    if not weekly or not item["next_due"]:
                        if item.get("mode")=="ticket":
                            require(date.today()>=date.fromisoformat(item["service_end"]),"服务期结束后才能关闭工单跟踪")
                        item.update(status="done",proof=proof,proof_id=proof_id,completed_at=stamp())
                        item["history"].append(dict(event="复验通过" if rechecked else "确认完成",proof=proof,at=stamp()))
                elif action == "return_proof":
                    require(fulfillment.obligation_type(item["kind"]) == "验收" and due_status(item, c["obligations"]) in {"ready", "overdue","rechecking"}, "只有可处理的验收任务可退回")
                    reason = str(value.get("proof", "")).strip()
                    require(reason, "请填写退回原因", 422)
                    item["status"] = "rectifying"
                    item["history"].append(dict(event="验收退回", proof=reason[:500], at=stamp()))
                elif action == "submit_rectification":
                    require(item["status"] == "rectifying", "仅待整改任务可提交复验")
                    note = str(value.get("proof","")).strip()
                    require(note, "请填写整改说明",422)
                    item.update(status="rechecking")
                    item["history"].append(dict(event="提交复验", proof=note[:500], at=stamp()))
                else:
                    require(item.get("mode","once")=="once", "周期或工单办理请核对服务期")
                    require(item["status"] != "done", "已完成的履约记录应保留，不可重设期限")
                    proof = str(value.get("proof", "")).strip()
                    require(proof, "请提供补充协议编号与对应条款", 422)
                    old_due = deadline(item, c["obligations"])
                    try:
                        new_due = date.fromisoformat(str(value.get("due", ""))).isoformat()
                    except ValueError as exc:
                        raise HTTPException(422, "请填写新的到期日期") from exc
                    item["amended_due"] = new_due
                    item["history"].append(dict(event="补充协议变更期限", proof=proof[:500],
                                               old_due=old_due, new_due=new_due, at=stamp()))
        elif action == "archive":
            enforce(cmd, "operator", c, "signed")
            require(not c.get("agent_intake") or c.get("agent_obligations_imported") or c.get("manual_plan_checked"), "请先核对 AI 候选义务或确认已人工核对签署版")
            require(c["obligations"] or (c.get("empty_plan") or {}).get("version")==c["signature"]["version"],
                    "当前没有履约任务，请核对签署版并明确确认本版无需跟踪义务")
            require(all(x["status"] == "done" for x in c["obligations"]), "仍有履约事项未完成")
            require(all(not x.get("service_end") or x["service_end"]<=date.today().isoformat() for x in c["obligations"]),
                    "持续义务尚在服务期内")
            c["status"] = "archived"
        else:
            raise HTTPException(422, "操作无效")
        if c["obligations"]:
            c.pop("empty_plan", None)
        c["rev"] += 1
        audit(c, cmd.role, action, version=latest(c)["number"], before=before, after=c["status"])
        store(conn, c)
    return c


@app.get("/api/contracts/{key}/analysis")
def analysis(key: str):
    with database() as conn:
        c = load(conn, key)
    return {"config": c["config"], "mode": "checklist", "version": latest(c)["number"],
            "fields": extract_fields(c), "items": check_contract(c)}


@app.get("/api/contracts/{key}/export-docx")
def export_docx(key: str, version: int | None = None):
    with database() as conn:
        c = load(conn, key)
    target = select_item(c["versions"], version, "number") if version is not None else latest(c)
    from docx_formatter import build_formal_contract_docx
    raw_docx = build_formal_contract_docx(c, target)
    safe_title = re.sub(r'[\\/:*?"<>|]+', "_", c["title"]).strip() or c["id"]
    filename = f"{safe_title}-V{target['number']}.docx"
    return Response(raw_docx, media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document", headers={
        "Content-Disposition": "attachment; filename*=UTF-8''" + quote(filename, safe=""),
        "X-Content-Type-Options": "nosniff",
    })


class CompareExternalRequest(BaseModel):
    text: str = Field(min_length=1, max_length=100000)
    version: int | None = None


def _text_diff_spans(old_text: str, new_text: str):
    start = 0
    end = 0
    shorter = min(len(old_text), len(new_text))
    while start < shorter and old_text[start] == new_text[start]:
        start += 1
    while end < shorter - start and old_text[len(old_text) - 1 - end] == new_text[len(new_text) - 1 - end]:
        end += 1
    return dict(
        prefix=old_text[:start],
        removed=old_text[start:len(old_text) - end],
        added=new_text[start:len(new_text) - end],
        suffix=old_text[len(old_text) - end:] if end else "",
    )


@app.post("/api/contracts/{key}/compare-external")
def compare_external(key: str, payload: CompareExternalRequest):
    require(me()["role"] in {"owner", "reviewer"}, "当前角色无权执行外部版本比对", 403)
    with database() as conn:
        c = load(conn, key)
    base = select_item(c["versions"], payload.version, "number") if payload.version is not None else latest(c)
    base_clauses = base["clauses"]
    external = agent.split_contract(payload.text.strip())
    require(len(external) <= 300, "外部文件条款超过 300 条", 422)
    def norm(h):
        return re.sub(r"\s+", "", h or "")
    used_ext = set()
    matched = {}
    for bi, a in enumerate(base_clauses):
        ah = norm(a["heading"])
        if not ah:
            continue
        for ei, b in enumerate(external):
            if ei not in used_ext and norm(b["heading"]) == ah:
                matched[bi] = ei
                used_ext.add(ei)
                break
    for bi, a in enumerate(base_clauses):
        if bi in matched:
            continue
        ah = set(norm(a["heading"]))
        for ei, b in enumerate(external):
            if ei not in used_ext and a["id"] == b["id"] and len(ah & set(norm(b["heading"]))) >= 2:
                matched[bi] = ei
                used_ext.add(ei)
                break
    rows = []
    counts = dict(modified=0, added=0, removed=0, same=0)
    for bi, a in enumerate(base_clauses):
        ei = matched.get(bi)
        b = external[ei] if ei is not None else None
        if not b:
            status_tag = "removed"
            diff = _text_diff_spans(a["text"], "")
            heading = a["heading"]
        elif a["text"].strip() == b["text"].strip() and a["heading"].strip() == b["heading"].strip():
            status_tag = "same"
            diff = dict(prefix=a["text"], removed="", added="", suffix="")
            heading = a["heading"]
        else:
            status_tag = "modified"
            diff = _text_diff_spans(a["text"], b["text"])
            heading = b["heading"] or a["heading"]
        counts[status_tag] += 1
        rows.append(dict(id=a["id"], heading=heading, status=status_tag,
                         base_heading=a["heading"], ext_heading=b["heading"] if b else "",
                         base_text=a["text"], ext_text=b["text"] if b else "", **diff))
    for ei, b in enumerate(external):
        if ei in used_ext:
            continue
        counts["added"] += 1
        diff = _text_diff_spans("", b["text"])
        rows.append(dict(id=f"+{b['id']}", heading=b["heading"], status="added",
                         base_heading="", ext_heading=b["heading"],
                         base_text="", ext_text=b["text"], **diff))
    return dict(base_version=base["number"], summary=dict(total=len(rows), **counts),
                clauses=rows, parsed_clauses=external)


@app.get("/api/contracts/{key}")
def get_contract(key: str):
    with database() as conn:
        c = load(conn, key)
        for version in c["versions"]:
            version["rule_alerts"] = rule_checker.scan_version(version)
        if me()["role"] == "approver":
            for version in c["versions"]:
                version["business_facts"] = business_facts(version)
                version["exceptions"] = approval_exceptions(c, version["number"])
            for approval in c["approvals"]:
                if not approval.get("name") and approval.get("user"):
                    person = conn.execute("SELECT name FROM users WHERE id=?", (approval["user"],)).fetchone()
                    approval["name"] = person[0] if person else None
        c["participants"] = dict(conn.execute("""SELECT a.role,u.name FROM assignments a
            JOIN users u ON a.user_id=u.id WHERE a.contract=?""", (key,)))
    describe_obligations(c)
    return c


@app.get("/api/legal/retrospective")
def legal_retrospective():
    authorize("reviewer")
    with database() as conn:
        contracts = [json.loads(r[0]) for r in conn.execute(
            """SELECT c.body FROM contracts c JOIN assignments a ON a.contract=c.id
               WHERE a.user_id=? AND a.role='reviewer'""", (me()["id"],))]
        jobs = conn.execute(
            """SELECT contract, version, result FROM agent_jobs
               WHERE user_id=? AND kind IN ('review','legal_suggestions') AND status='done' AND result IS NOT NULL""",
            (me()["id"],)).fetchall()
    ai_total = direct_accept = legal_edited = legal_retained = manual_added = input_alert_count = 0
    rule_counts: dict[str, int] = {}
    samples = []
    models_seen = set()
    for cid, ver, raw_res in jobs:
        res = json.loads(raw_res)
        ai_total += len(res.get("changes", []))
        if meta := res.get("audit_meta"):
            if meta.get("model"):
                models_seen.add(meta["model"])
    for c in contracts:
        input_alert_count += len(c.get("input_alerts", []))
        latest_v = c["versions"][-1]
        for alert in rule_checker.scan_version(latest_v):
            rule_counts[alert["rule"]] = rule_counts.get(alert["rule"], 0) + 1
        by_id = {r["id"]: r for r in c.get("reviews", [])}
        for batch in c.get("return_batches", []):
            for rid in batch.get("reviews", []):
                r = by_id.get(rid)
                if not r:
                    continue
                src = r.get("source")
                if src == "legal_ai":
                    if r.get("reviewer_text"):
                        legal_edited += 1
                        samples.append(dict(kind="edited", contract=c["id"], title=c["title"], version=r.get("version", 1),
                                            clause=r.get("clause", ""), issue=r.get("text", ""), detail=r["reviewer_text"], at=r.get("at", "")))
                    else:
                        direct_accept += 1
                elif src == "legal_manual":
                    manual_added += 1
                    samples.append(dict(kind="manual", contract=c["id"], title=c["title"], version=r.get("version", 1),
                                        clause=r.get("clause", ""), issue=r.get("text", ""), detail=r.get("reviewer_text", ""), at=r.get("at", "")))
            for ret in batch.get("retained", []):
                legal_retained += 1
                samples.append(dict(kind="retained", contract=c["id"], title=c["title"], version=batch.get("version", 1),
                                    clause=ret.get("clause", ""), issue=ret.get("issue", ""), detail=ret.get("reason", ""), at=batch.get("at", "")))
        for conc in c.get("review_conclusions", []):
            for ret in conc.get("retained", []):
                legal_retained += 1
                samples.append(dict(kind="retained", contract=c["id"], title=c["title"], version=conc.get("version", 1),
                                    clause=ret.get("clause", ""), issue=ret.get("issue", ""), detail=ret.get("reason", ""), at=conc.get("at", "")))
    samples.sort(key=lambda x: x.get("at", ""), reverse=True)
    handled = direct_accept + legal_edited + legal_retained
    return dict(
        contracts_count=len(contracts),
        reviewed_jobs=len(jobs),
        ai_suggestions=ai_total,
        direct_accept=direct_accept,
        legal_edited=legal_edited,
        legal_retained=legal_retained,
        manual_added=manual_added,
        accept_rate=round(direct_accept * 100 / handled, 1) if handled else 0,
        edit_rate=round(legal_edited * 100 / handled, 1) if handled else 0,
        retain_rate=round(legal_retained * 100 / handled, 1) if handled else 0,
        input_alerts=input_alert_count,
        models=sorted(models_seen),
        top_rules=[dict(rule=k, count=v) for k, v in sorted(rule_counts.items(), key=lambda kv: -kv[1])[:8]],
        samples=samples[:20],
    )


def describe_obligations(c):
    for item in c["obligations"]:
        item["display_status"] = due_status(item, c["obligations"])
        item["deadline"] = deadline(item, c["obligations"])


class SessionRequest(BaseModel):
    contract: str
    version: int
    role: str


class TurnRequest(BaseModel):
    message: str = Field(min_length=1, max_length=6000)
    role: str
    mode: str = "demo"
    task: str | None = None


class DecisionRequest(BaseModel):
    role: str
    turn: str
    proposal: str = Field(default="", max_length=100000)


def agent_session(conn, key):
    row = conn.execute("SELECT body FROM agent_sessions WHERE id=? AND workspace=?", (key, me()["id"])).fetchone()
    require(row, "会话不存在或不属于当前工作区", 404)
    session = json.loads(row[0])
    load(conn, session["contract"])
    return session


def save_session(conn, session):
    conn.execute("INSERT INTO agent_sessions VALUES (?, ?, ?) ON CONFLICT(id) DO UPDATE SET body=excluded.body",
                 (session["id"], me()["id"], json.dumps(session, ensure_ascii=False)))


@app.get("/api/agent/modes")
def agent_modes():
    return agent.modes()


@app.get("/api/agent/sessions")
def get_sessions():
    with database() as conn:
        rows = conn.execute("SELECT body FROM agent_sessions WHERE workspace=? ORDER BY rowid DESC", (me()["id"],))
        permitted = {r[0] for r in conn.execute("SELECT contract FROM assignments WHERE user_id=?", (me()["id"],))}
        sessions = [json.loads(row[0]) for row in rows]
        return [{k: v for k, v in item.items() if k != "turns"} for item in sessions if item["contract"] in permitted]


@app.post("/api/agent/sessions")
def start_session(payload: SessionRequest):
    authorize(payload.role)
    with database(True) as conn:
        contract = load(conn, payload.contract)
        select_item(contract["versions"], payload.version, "number")
        session = dict(id=uid(), contract=contract["id"], title=contract["title"], version=payload.version,
                       actor=payload.role, created=stamp(), turns=[])
        save_session(conn, session)
    return session


@app.get("/api/agent/sessions/{key}")
def open_session(key: str):
    with database() as conn:
        return agent_session(conn, key)


@app.post("/api/agent/sessions/{key}/turns")
def post_turn(key: str, payload: TurnRequest):
    started = time.perf_counter()
    message = payload.message.strip()
    require(message, "请输入合同任务", 422)
    authorize(payload.role)
    require(payload.task in {None, "answer", "review", "revision", "obligations"}, "不支持此任务", 422)
    require(payload.mode in {"demo", "online", "fixture"}, "运行模式无效", 422)
    with database() as conn:
        session = agent_session(conn, key)
        contract = load(conn, session["contract"])
    require(not contract.get("agent_intake") or payload.mode != "demo", "请通过后端配置的模型运行此任务", 422)
    require(len(session["turns"]) < 80, "当前会话已达 80 轮，请新建会话")
    bound = select_item(contract["versions"], session["version"], "number")
    plan = agent.prepare(contract, bound, session, message, payload.task, payload.role)
    if plan["task"] == "revision" and contract["status"] == "returned":
        require(not any(b["version"] == bound["number"] for b in contract.get("return_batches", [])),
                "请到合同审查与修改中处理本轮退回意见")
    signed = contract["signature"] and contract["signature"]["version"] == bound["number"]
    result = agent.offline(plan, signed, contract["obligations"], CATALOG[contract["kind"]]["checks"] + contract["custom_checks"])
    model_attempted = bool(payload.mode != "demo" and plan["rows"] and (plan["task"] != "obligations" or signed))
    if model_attempted:
        result = agent.with_harness(plan, bound, session, result, payload.mode)
    turn = dict(result, id=uid(), task=plan["task"], message=message, version=bound["number"],
                contract=contract["id"], actor=payload.role, mode=payload.mode, model_attempted=model_attempted, at=stamp(),
                duration_ms=round((time.perf_counter()-started)*1000), run=None)
    with database(True) as conn:
        current = agent_session(conn, key)
        require(len(current["turns"]) == len(session["turns"]), "会话已有新消息，请刷新")
        contract = load(conn, contract["id"])
        if plan["task"] == "revision" and plan["target"] and turn["status"] != "failed":
            if payload.role != "owner":
                turn.update(summary="请将修改请求交给该合同的经办人。", status="waiting")
            elif (latest(contract)["number"] != bound["number"] or contract["status"] not in {"draft", "returned"}
                  or any(b["version"] == bound["number"] for b in contract.get("return_batches", []))):
                turn.update(summary="当前版本或业务状态不再允许生成可采纳草稿。请重新选择可修订版本。", status="stale")
            else:
                run = dict(id=uid(), purpose="revision", actor=payload.role, at=stamp(), version=bound["number"],
                           clause=plan["target"]["id"], mode="harness" if payload.mode != "demo" else "demo",
                           proposal=turn["proposal"], status="ready" if turn["proposal"] and turn["status"] == "done" else "waiting",
                           error="" if turn["proposal"] and turn["status"] == "done" else "需要法务明确修改口径",
                           evidence=turn["evidence"], events=turn["calls"], review=None)
                contract["runs"].append(run)
                contract["rev"] += 1
                audit(contract, payload.role, "agent_draft", version=bound["number"], session=key)
                store(conn, contract)
                turn["run"] = run["id"]
        current["turns"].append(turn)
        save_session(conn, current)
    return current


@app.post("/api/agent/sessions/{key}/decision")
def agent_decision(key: str, payload: DecisionRequest):
    authorize(payload.role)
    with database() as conn:
        session = agent_session(conn, key)
        turn = select_item(session["turns"], payload.turn)
        require(turn["run"], "当前答复没有待确认草稿")
        contract = load(conn, session["contract"])
    if payload.proposal:
        return command(contract["id"], Command(role=payload.role, action="resolve", rev=contract["rev"],
                                               value={"id": turn["run"], "proposal": payload.proposal}))
    return command(contract["id"], Command(role=payload.role, action="accept", rev=contract["rev"],
                                           value={"id": turn["run"]}))


@app.post("/api/contracts/intake/stream")
def intake_stream(payload: IntakeRequest):
    authorize("owner")
    return model_stream.streaming_request(intake_contract, payload)


@app.post("/api/contracts/intake/refine/stream")
def refine_stream(payload: RefineIntakeRequest):
    authorize("owner")
    return model_stream.streaming_request(refine_intake, payload)


@app.post("/api/agent/sessions/{key}/turns/stream")
def turn_stream(key: str, payload: TurnRequest):
    authorize(payload.role)
    return model_stream.streaming_request(post_turn, key, payload)


online_signing.register(app,database,load,authorize,me,store,stamp,uid,candidates)

if (ROOT / "dist").is_dir():
    app.mount("/", StaticFiles(directory=ROOT / "dist", html=True), name="web")
