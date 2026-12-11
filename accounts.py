"""Database-backed identities and contract assignments."""

import hashlib
import hmac
import os
import secrets
import time
from contextvars import ContextVar

COOKIE = "contract_session"
LOCAL_COOKIE = "contract_local_role"
SESSION_TTL = 12 * 60 * 60
ROLES = {"owner": "业务经办人", "reviewer": "法务审查", "approver": "合同审批", "operator": "履约负责人"}
identity = ContextVar("contract_identity", default=None)


def schema(conn):
    conn.execute("""CREATE TABLE IF NOT EXISTS users (
        id TEXT PRIMARY KEY, username TEXT NOT NULL COLLATE NOCASE UNIQUE, name TEXT NOT NULL,
        org TEXT NOT NULL, role TEXT NOT NULL, password TEXT NOT NULL)""")
    conn.execute("""CREATE TABLE IF NOT EXISTS auth_sessions (
        token TEXT PRIMARY KEY, user_id TEXT NOT NULL REFERENCES users(id), expires INTEGER NOT NULL)""")
    conn.execute("""CREATE TABLE IF NOT EXISTS assignments (
        contract TEXT NOT NULL REFERENCES contracts(id), role TEXT NOT NULL,
        user_id TEXT NOT NULL REFERENCES users(id), PRIMARY KEY(contract, role))""")
    conn.execute("CREATE INDEX IF NOT EXISTS assignments_user ON assignments(user_id)")


def fingerprint(token, local=False):
    return hashlib.sha256((("local:" if local else "") + token).encode()).hexdigest()


def password_hash(password, salt):
    return hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), n=16384, r=8, p=1).hex()


def create_user(conn, username, name, org, role, password):
    if role not in ROLES or not (1 <= len(username) <= 100 and 1 <= len(name) <= 100 and 1 <= len(org) <= 100):
        raise ValueError("账号、姓名、组织或角色无效")
    if not 12 <= len(password) <= 256:
        raise ValueError("密码长度需为 12 至 256 个字符")
    user_id = secrets.token_hex(16)
    salt = secrets.token_hex(16)
    conn.execute("INSERT INTO users VALUES (?,?,?,?,?,?)",
                 (user_id, username, name, org, role, salt + ":" + password_hash(password, salt)))
    return user_id


def login(conn, username, password):
    row = conn.execute("SELECT id,password FROM users WHERE username=?", (username,)).fetchone()
    salt, expected = row[1].split(":") if row else ("00" * 16, "00" * 64)
    valid = hmac.compare_digest(password_hash(password, salt), expected)
    if not row or not valid:
        return None
    return start_session(conn, row[0])


def start_session(conn, user_id, local=False):
    now = int(time.time())
    conn.execute("DELETE FROM auth_sessions WHERE expires<=?", (now,))
    token = secrets.token_urlsafe(32)
    conn.execute("INSERT INTO auth_sessions VALUES (?,?,?)", (fingerprint(token, local), user_id, now + SESSION_TTL))
    return token


def local_role_user(conn, role):
    existing_owner = conn.execute("""SELECT org FROM users WHERE role='owner'
        ORDER BY (username='owner') DESC, rowid LIMIT 1""").fetchone()
    org = existing_owner[0] if existing_owner else "本地合同工作区"
    for key, name in ROLES.items():
        row = conn.execute("""SELECT id FROM users WHERE org=? AND role=?
            ORDER BY (username=?) DESC, rowid LIMIT 1""", (org, key, key)).fetchone()
        if row:
            user_id = row[0]
        else:
            username = key
            if conn.execute("SELECT 1 FROM users WHERE username=?", (username,)).fetchone():
                username = "local-" + key + "-" + secrets.token_hex(4)
            user_id = create_user(conn, username, name, org, key, secrets.token_urlsafe(32))
        if key == role:
            chosen = user_id
    return chosen


def session_user(conn, token, local=False):
    if not token or len(token) > 100:
        return None
    row = conn.execute("""SELECT u.id,u.username,u.name,u.org,u.role FROM users u JOIN auth_sessions s
        ON s.user_id=u.id WHERE s.token=? AND s.expires>?""", (fingerprint(token, local), int(time.time()))).fetchone()
    return dict(zip(("id", "username", "name", "org", "role"), row)) if row else None


def set_cookie(response, token, local=False):
    response.set_cookie(LOCAL_COOKIE if local else COOKIE, token, max_age=SESSION_TTL, httponly=True, samesite="strict",
                        secure=os.getenv("CONTRACT_SECURE_COOKIE") == "1")


def colleagues(conn, user):
    return [dict(zip(("id", "name", "username", "role"), row)) for row in conn.execute(
        "SELECT id,name,username,role FROM users WHERE org=? AND role!='owner' ORDER BY role,name", (user["org"],))]


def assignees(conn, user, chosen):
    result = {"owner": user["id"]}
    for role in ROLES.keys() - {"owner"}:
        matches = [row["id"] for row in colleagues(conn, user) if row["role"] == role]
        selected = chosen.get(role) or (matches[0] if len(matches) == 1 else None)
        if selected not in matches:
            raise ValueError(f"请指定同组织的{ROLES[role]}")
        result[role] = selected
    return result
