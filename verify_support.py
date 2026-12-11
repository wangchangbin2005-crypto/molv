"""Provision isolated accounts and sample contracts for regression scripts."""

from fastapi.testclient import TestClient

import accounts
import main

PASSWORD = "contract-test-password"


def fixture():
    with main.database(True) as conn:
        users = {role: accounts.create_user(conn, role, name, "验收组织", role, PASSWORD)
                 for role, name in accounts.ROLES.items()}
        accounts.create_user(conn, "outsider", "无关经办人", "另一组织", "owner", PASSWORD)
        for index, (kind, title, party, clauses, attachments) in enumerate(main.SAMPLES, 1):
            item = main.new_contract(f"HT-DEMO-{index:03}", title, party, kind,
                                     main.clause_rows(clauses), main.clause_rows(attachments), True)
            main.store(conn, item)
            main.assign_contract(conn, item, users)
    clients = {role: TestClient(main.app) for role in (*users, "outsider")}
    for role, client in clients.items():
        response = client.post("/api/auth/login", json={"username": role, "password": PASSWORD})
        assert response.is_success, response.text
    return clients
