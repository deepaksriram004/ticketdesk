"""Core smoke tests for TicketDesk. Member 3 extends these into the full test suite."""
from conftest import login


def _create_ticket(client, title="VPN not working", priority="High"):
    r = client.post("/tickets/new", data={"title": title, "description": "Cannot connect since morning",
                                          "priority": priority, "category": "Network"}, follow_redirects=False)
    assert r.status_code == 303
    return int(r.headers["location"].rsplit("/", 1)[1])


def test_health(client_factory):
    r = client_factory().get("/health")
    assert r.status_code == 200 and r.json()["checks"]["database"] == "ok"


def test_pages_require_login(client_factory):
    c = client_factory()
    assert c.get("/dashboard", follow_redirects=False).headers["location"] == "/login"
    assert c.get("/api/tickets").status_code == 401


def test_wrong_password_rejected(client_factory):
    r = login(client_factory(), "admin", "wrong")
    assert r.headers["location"] == "/login"


def test_create_and_view_ticket(make_user):
    c, name = make_user()
    tid = _create_ticket(c)
    t = c.get(f"/api/tickets/{tid}").json()
    assert t["status"] == "Open" and t["created_by"] == name
    assert c.get(f"/tickets/{tid}").status_code == 200


def test_full_status_flow_by_admin(admin, make_user):
    c, _ = make_user()
    tid = _create_ticket(c)
    for s in ("In Progress", "Resolved", "Closed"):
        admin.post(f"/tickets/{tid}/status", data={"new_status": s})
        assert admin.get(f"/api/tickets/{tid}").json()["status"] == s


def test_invalid_transition_blocked(admin, make_user):
    c, _ = make_user()
    tid = _create_ticket(c)
    admin.post(f"/tickets/{tid}/status", data={"new_status": "Closed"})  # Open -> Closed not allowed
    assert admin.get(f"/api/tickets/{tid}").json()["status"] == "Open"


def test_user_cannot_progress_own_ticket(make_user):
    c, _ = make_user()
    tid = _create_ticket(c)
    c.post(f"/tickets/{tid}/status", data={"new_status": "In Progress"})
    assert c.get(f"/api/tickets/{tid}").json()["status"] == "Open"


def test_users_cannot_see_each_others_tickets(make_user):
    a, _ = make_user()
    b, _ = make_user()
    tid = _create_ticket(a)
    assert b.get(f"/api/tickets/{tid}").status_code == 404
    assert all(t["id"] != tid for t in b.get("/api/tickets").json())


def test_dashboard_counts(make_user):
    c, _ = make_user()
    _create_ticket(c, priority="High")
    _create_ticket(c, priority="Low")
    d = c.get("/api/dashboard").json()
    assert d["total"] == 2 and d["by_status"]["Open"] == 2 and d["by_priority"]["High"] == 1


def test_upload_and_download_attachment(make_user):
    c, _ = make_user()
    tid = _create_ticket(c)
    r = c.post(f"/tickets/{tid}/attachments",
               files={"file": ("error log.txt", b"stack trace here", "text/plain")}, follow_redirects=False)
    assert r.status_code == 303
    assert c.get(f"/api/tickets/{tid}").json()["attachments"] == 1
    page = c.get(f"/tickets/{tid}").text
    att_id = page.split('href="/attachments/')[1].split('"')[0]
    dl = c.get(f"/attachments/{att_id}")
    assert dl.status_code == 200 and dl.content == b"stack trace here"


def test_disallowed_file_type_rejected(make_user):
    c, _ = make_user()
    tid = _create_ticket(c)
    c.post(f"/tickets/{tid}/attachments", files={"file": ("x.exe", b"MZ", "application/x-msdownload")})
    assert c.get(f"/api/tickets/{tid}").json()["attachments"] == 0


def test_admin_page_forbidden_for_users(make_user):
    c, _ = make_user()
    assert c.get("/admin/users").status_code == 403
