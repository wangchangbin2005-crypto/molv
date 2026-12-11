"""Loopback-only visual preview. Run python preview.py to open the role workbenches."""

import os
import secrets
from tempfile import TemporaryDirectory
from pathlib import Path

import uvicorn
from fastapi.responses import HTMLResponse

import accounts
import main


def seed_preview(password):
    with main.database(True) as conn:
        users = {role: accounts.create_user(conn, role, name, "契行预览", role, password)
                 for role, name in accounts.ROLES.items()}
        for index, (kind, title, party, clauses, attachments) in enumerate(main.SAMPLES):
            number = 1
            state = ("review", "approval", "signed", "draft")[index]
            item = main.new_contract("HT-PREVIEW-" + str(index + 1), title, party, kind,
                                     main.clause_rows(clauses), main.clause_rows(attachments), demo=True)
            item["status"] = state
            if state != "draft":
                item["submitted"] = number
            if state in {"approval", "signed"}:
                item["review_conclusions"] = [{"version": number, "text": "已复核商业条款及履约条件。", "at": main.stamp()}]
            if state == "signed":
                item["approvals"] = [{"version": number, "at": main.stamp(), "actor": "approver"}]
                item["signature"] = {"version": number, "proof": "PREVIEW-SIGN-001", "at": main.stamp()}
                item["obligations"] = main.candidates(item)
            main.store(conn, item)
            main.assign_contract(conn, item, users)


def serve():
    os.environ.pop("DEEPSEEK_API_KEY", None)
    os.environ.pop("CONTRACT_SECURE_COOKIE", None)
    accounts.COOKIE = "contract_preview"
    password = secrets.token_urlsafe()
    with TemporaryDirectory(prefix="qixing-preview-") as directory:
        main.DB = Path(directory) / "preview.sqlite3"
        seed_preview(password)
        index = (main.ROOT / "dist" / "index.html").read_text(encoding="utf-8")
        names = {"owner": "经办人", "reviewer": "法务", "approver": "审批人", "operator": "履约负责人"}

        @main.app.middleware("http")
        async def enter_preview(request, call_next):
            if request.method != "GET" or request.url.path != "/":
                return await call_next(request)
            desired = request.query_params.get("role")
            with main.database(True) as conn:
                user = accounts.session_user(conn, request.cookies.get(accounts.COOKIE))
                role = desired if desired in names else user["role"] if user else "owner"
                token = accounts.login(conn, role, password) if not user or user["role"] != role else None
            links = "".join(f'<a href="/?role={key}"{" aria-current=true" if key == role else ""}>{label}</a>'
                            for key, label in names.items())
            bar = (f'<div class="preview-bar"><strong>效果预览</strong>'
                   f'<span>切换角色</span>{links}</div>')
            styling = """<style>
              .preview-bar{display:flex;gap:12px;align-items:center;padding:10px 18px;background:#f4ebd8;color:#403520;
              border-bottom:1px solid #e5d7b9;flex-wrap:wrap;font:14px system-ui}
              .preview-bar a{color:#403520;text-decoration:none;padding:4px 9px;border-radius:5px}
              .preview-bar a[aria-current]{background:#fff;color:#214539;font-weight:700}
            </style>"""
            response = HTMLResponse(index.replace("</head>", styling + "</head>").replace(
                '<div id="app">', bar + '<div id="app">'), headers={"Cache-Control": "no-store"})
            if token:
                accounts.set_cookie(response, token)
            return response

        uvicorn.run(main.app, host="127.0.0.1", port=8765)


if __name__ == "__main__":
    serve()
