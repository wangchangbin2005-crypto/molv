"""Version-bound two-party invitations and a printable signing receipt."""
import json
import secrets
import time
from hashlib import sha256
from html import escape

from fastapi import HTTPException, Response
from pydantic import BaseModel, Field


class Issue(BaseModel):
    version: int
    rev: int
    names: list[str] = Field(default_factory=list, max_length=2)


class Cancel(BaseModel):
    version: int
    rev: int
    reason: str = Field(default="", max_length=500)


class Ticket(BaseModel):
    token: str = Field(min_length=42, max_length=64)


class Sign(Ticket):
    digest: str = Field(min_length=64,max_length=64)
    name: str = Field(min_length=1, max_length=80)
    consent: bool
    strokes: list[list[tuple[int,int]]] = Field(min_length=1,max_length=120)


def document(c):
    v = c["versions"][-1]
    return dict(contract=c["id"], title=c["title"], party=c["party"], version=v["number"],
                clauses=v["clauses"], attachments=v["attachments"])


def digest(doc):
    return sha256(json.dumps(doc,ensure_ascii=False,sort_keys=True,separators=(",",":")).encode()).hexdigest()


def check(c):
    doc = document(c)
    last = (c["approvals"] or [{}])[-1]
    if c["status"] != "approved" or c["submitted"] != doc["version"] or last.get("version") != doc["version"] or last.get("decision","approve") != "approve":
        raise HTTPException(409,"当前版本已结束签署或尚未获批")
    return doc


def schema(conn):
    conn.execute("""CREATE TABLE IF NOT EXISTS sign_links (
        token_hash TEXT PRIMARY KEY, contract TEXT NOT NULL, side INTEGER NOT NULL,
        digest TEXT NOT NULL, expires INTEGER NOT NULL, UNIQUE(contract,side))""")


def issue(conn,c,request,actor):
    doc = check(c)
    if c["rev"] != request.rev or request.version != doc["version"]:
        raise HTTPException(409,"合同已更新，请刷新")
    fingerprint = digest(doc)
    signing = c.get("online_signing")
    if not signing:
        names = [n.strip() for n in request.names]
        if len(names)!=2 or any(not n or len(n)>80 for n in names):
            raise HTTPException(422,"请填写双方签署人姓名")
        signing = dict(digest=fingerprint,actor=actor,parties=[dict(name=n) for n in names])
        c["online_signing"] = signing
    if signing["digest"] != fingerprint:
        raise HTTPException(409,"签署原文已变化，请重新审批")
    schema(conn)
    links = {}
    for side, party in enumerate(signing["parties"]):
        if party.get("at"):
            continue
        token = secrets.token_urlsafe(32)
        conn.execute("INSERT OR REPLACE INTO sign_links VALUES (?,?,?,?,?)",
                     (sha256(token.encode()).hexdigest(),c["id"],side,fingerprint,int(time.time())+72*3600))
        links[str(side)] = token
    return links


def resolve(conn,token):
    schema(conn)
    row = conn.execute("SELECT contract,side,digest FROM sign_links WHERE token_hash=? AND expires>?",
                       (sha256(token.encode()).hexdigest(),int(time.time()))).fetchone()
    if not row:
        raise HTTPException(410,"此签署链接已使用、已过期或已被替换")
    c = json.loads(conn.execute("SELECT body FROM contracts WHERE id=?", (row[0],)).fetchone()[0])
    doc = check(c)
    if row[2] != digest(doc) or c["online_signing"]["parties"][row[1]].get("at"):
        raise HTTPException(409,"此链接对应的签署版本已失效")
    return c,doc,row[1]


def receipt(doc,signing,marks):
    parts = ['<!doctype html><meta charset=utf-8><title>合同签署记录</title><style>body{max-width:800px;margin:40px auto;font:16px/1.7 sans-serif;padding:20px}p{white-space:pre-wrap;overflow-wrap:anywhere}svg{width:260px;height:90px}</style>',
             '<h1>'+escape(doc["title"])+'</h1>',f'<p>{escape(doc["contract"])} · 签署版 V{doc["version"]}</p>']
    for label,rows in (("合同正文",doc["clauses"]),("附件",doc["attachments"])):
        if rows:
            parts.append('<h2>'+label+'</h2>')
        for r in rows:
            parts.extend(['<h3>'+escape(r["id"]+' · '+r["heading"])+'</h3>','<p>'+escape(r["text"])+'</p>'])
    parts.extend(['<h2>双方签署记录</h2>','<p>签署确认：我已阅读并同意签署此版本的合同正文及附件。</p>'])
    for side,p in enumerate(signing["parties"]):
        parts.append('<p>'+('我方' if side==0 else escape(doc["party"]))+' · '+escape(p["name"])+' · '+escape(p["at"])+'</p><svg viewBox="0 0 600 200">')
        for line in marks[side]:
            points=' '.join(f'{x},{y}' for x,y in line)
            parts.append(f'<polyline points="{points}" stroke="#213d36" fill="none" stroke-width="3" stroke-linecap="round"/>')
        parts.append('</svg>')
    parts.append('<p>签署原文 SHA-256 · '+signing["digest"]+'</p>')
    return ''.join(parts).encode()


def register(app,database,load,authorize,me,store,stamp,uid,candidates):
    @app.post("/api/contracts/{key}/sign-links")
    def invite(key:str, payload:Issue, response:Response):
        authorize("owner")
        with database(True) as conn:
            c=load(conn,key)
            links=issue(conn,c,payload,me()["id"])
            c["rev"]+=1
            store(conn,c)
        response.headers["Cache-Control"]="no-store"
        return {"links":links}

    @app.post("/api/contracts/{key}/sign-links/cancel")
    def cancel(key:str, payload:Cancel):
        authorize("owner")
        with database(True) as conn:
            c = load(conn,key)
            doc = check(c)
            signing = c.get("online_signing")
            if c["rev"] != payload.rev or doc["version"] != payload.version or not signing:
                raise HTTPException(409,"邀请已更新，请刷新后再办理")
            partial = any(p.get("at") for p in signing["parties"])
            reason = payload.reason.strip()
            if partial and not reason:
                raise HTTPException(422,"已有一方签署，请记录本轮作废原因")
            marks = {}
            if partial:
                marks = dict(conn.execute("SELECT side,strokes FROM sign_marks WHERE contract=?", (key,)))
                conn.execute("DELETE FROM sign_marks WHERE contract=?", (key,))
            at = stamp()
            conn.execute("""CREATE TABLE IF NOT EXISTS void_signings (
                contract TEXT, rev INTEGER, version INTEGER, body TEXT NOT NULL, PRIMARY KEY(contract,rev))""")
            conn.execute("INSERT INTO void_signings VALUES(?,?,?,?)", (key,c["rev"],doc["version"],
                         json.dumps(dict(signing=signing,marks=marks,reason=reason,at=at,actor=me()["id"]),ensure_ascii=False)))
            conn.execute("DELETE FROM sign_links WHERE contract=?", (key,))
            del c["online_signing"]
            c["events"].append(dict(role="owner",user_id=me()["id"],name=me()["name"],event="cancel_signing",
                                    at=at,version=doc["version"],reason=reason))
            c["rev"] += 1
            store(conn,c)
        return {"cancelled":True}

    @app.post("/api/sign-room/read")
    def read(payload:Ticket,response:Response):
        response.headers["Cache-Control"]="no-store"
        with database() as conn:
            c,doc,side=resolve(conn,payload.token)
            return dict(document=doc,side=side,name=c["online_signing"]["parties"][side]["name"],digest=digest(doc))

    @app.post("/api/sign-room/sign")
    def sign(payload:Sign):
        strokes=payload.strokes
        if not payload.consent or sum(map(len,strokes))>10000 or not any(len(set(line))>=2 for line in strokes) or any(not (0<=x<=600 and 0<=y<=200) for line in strokes for x,y in line):
            raise HTTPException(422,"请绘制签名并确认签署")
        with database(True) as conn:
            c,doc,side=resolve(conn,payload.token)
            signing=c["online_signing"]
            party=signing["parties"][side]
            if payload.digest!=signing["digest"] or payload.name.strip()!=party["name"]:
                raise HTTPException(422,"签署姓名或版本不匹配")
            conn.execute("CREATE TABLE IF NOT EXISTS sign_marks(contract TEXT,side INTEGER,strokes TEXT,PRIMARY KEY(contract,side))")
            conn.execute("INSERT OR REPLACE INTO sign_marks VALUES(?,?,?)",(c["id"],side,json.dumps(strokes)))
            party["at"]=stamp()
            conn.execute("DELETE FROM sign_links WHERE contract=? AND side=?",(c["id"],side))
            if all(p.get("at") for p in signing["parties"]):
                marks={i:json.loads(s) for i,s in conn.execute("SELECT side,strokes FROM sign_marks WHERE contract=?",(c["id"],))}
                data=receipt(doc,signing,marks)
                file_id=uid()
                filename=f'线上签署合同-V{doc["version"]}.html'
                conn.execute("INSERT INTO proof_files VALUES(?,?,?,?,?,?,?,?)",(file_id,c["id"],doc["version"],signing["actor"],filename,data,sha256(data).hexdigest(),stamp()))
                c["signature"]=dict(version=doc["version"],proof=filename,proof_id=file_id,at=stamp(),method="online")
                c["obligations"]=[] if c.get("agent_intake") else candidates(c)
                c["status"]="signed"
                c["events"].append(dict(role="owner",name="双方线上签署",event="sign",version=doc["version"],at=stamp()))
            c["rev"]+=1
            store(conn,c)
        return dict(complete=c["status"]=="signed")
