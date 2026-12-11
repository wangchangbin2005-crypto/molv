"""Local operator commands for account provisioning and legacy adoption."""

import argparse
import getpass
import sqlite3

import accounts
from main import assign_contract, database, load, seed


def get_user(conn, username):
    row = conn.execute("SELECT id,org,role FROM users WHERE username=?", (username,)).fetchone()
    if not row or row[2] != "owner":
        raise ValueError("请指定已建立的经办人账号")
    return {"id": row[0], "org": row[1], "role": row[2]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    setup = commands.add_parser("setup", help="交互创建一组四角色账号")
    setup.add_argument("org")
    setup.add_argument("--prefix", default="")
    add = commands.add_parser("add-user", help="添加账号")
    add.add_argument("username")
    add.add_argument("role", choices=accounts.ROLES)
    add.add_argument("org")
    add.add_argument("name")
    for name in ("samples", "adopt"):
        command = commands.add_parser(name)
        command.add_argument("owner")
        if name == "adopt":
            command.add_argument("contract")
        for role in ("reviewer", "approver", "operator"):
            command.add_argument("--" + role)
    commands.add_parser("unassigned", help="列出升级前未分配账号的合同编号")
    args = parser.parse_args()
    try:
        if args.command in {"setup", "add-user"}:
            rows = [(args.prefix + role, label, args.org, role) for role, label in accounts.ROLES.items()] if args.command == "setup" else [
                (args.username, args.name, args.org, args.role)]
            credentials = []
            for username, name, org, role in rows:
                password = getpass.getpass(f"{username} 密码（至少 12 字符）: ")
                if password != getpass.getpass(f"{username} 再输一次密码: "):
                    raise ValueError("两次输入不一致")
                credentials.append((username, name, org, role, password))
            with database(True) as conn:
                for row in credentials:
                    accounts.create_user(conn, *row)
            print("已创建账号", ", ".join(row[0] for row in rows))
        elif args.command == "unassigned":
            with database() as conn:
                for (key,) in conn.execute("SELECT id FROM contracts WHERE id NOT IN (SELECT contract FROM assignments)"):
                    print(key)
        else:
            with database(True) as conn:
                owner = get_user(conn, args.owner)
                chosen = {}
                for role in ("reviewer", "approver", "operator"):
                    if username := getattr(args, role):
                        row = conn.execute("SELECT id FROM users WHERE username=?", (username,)).fetchone()
                        if not row:
                            raise ValueError(f"账号不存在：{username}")
                        chosen[role] = row[0]
                if args.command == "samples":
                    seed(conn, owner, chosen)
                else:
                    assign_contract(conn, load(conn, args.contract), accounts.assignees(conn, owner, chosen))
            print("完成")
    except (ValueError, sqlite3.IntegrityError) as exc:
        parser.exit(1, f"{exc}\n")


if __name__ == "__main__":
    main()
