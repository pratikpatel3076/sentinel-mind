"""Needs MongoDB on localhost:27017, like the app."""
import pytest
from fastapi.testclient import TestClient

from api import auth
from api.main import app, results_col, students_col

DASHBOARD = "http://localhost:3000"
SID = "test-staff-login"


@pytest.fixture(autouse=True)
def clean():
    auth.sessions.clear()
    auth.wrong_tries.clear()
    yield
    students_col.delete_many({"student_id": SID})
    results_col.delete_many({"student_id": SID})


@pytest.fixture
def client():
    return TestClient(app)


def login(client, name="asha", password="right"):
    return client.post("/login", json={"name": name, "password": password})


def bearer(client, **who):
    return {"Authorization": f"Bearer {login(client, **who).json()['token']}"}


@pytest.mark.parametrize("header", [None, "", "Bearer", "Bearer ", "Bearer wrong", "Basic YXNoYTpyaWdodA=="])
def test_a_stranger_gets_nothing(client, header):
    login(client)  # someone else being logged in must not help
    headers = {} if header is None else {"Authorization": header}
    for path in ("/students", f"/history/{SID}", "/docs", "/openapi.json", "/health/", "/not-a-page"):
        res = client.get(path, headers=headers, follow_redirects=False)
        assert (path, res.status_code) == (path, 401)


def test_a_stranger_cannot_add_a_result(client):
    files = {"audio": ("a.webm", b"x")}
    assert client.post(f"/analyze/{SID}", files=files).status_code == 401
    assert client.post("/logout").status_code == 401


def test_the_health_check_stays_open_and_says_nothing_about_students(client):
    res = client.get("/health")
    assert res.status_code == 200 and set(res.json()) == {"status", "timestamp"}


@pytest.mark.parametrize("name, password", [("asha", "right"), ("ravi", "with:colon")])
def test_staff_can_log_in_and_read(client, name, password):
    res = login(client, name, password)
    assert res.status_code == 200 and res.json()["name"] == name
    assert client.get("/students", headers={"Authorization": f"Bearer {res.json()['token']}"}).status_code == 200


@pytest.mark.parametrize("name, password", [
    ("asha", "wrong"), ("asha", ""), ("nobody", "right"), ("nobody", ""), ("", ""), ("", "noname"),
    ("nopassword", ""), ("Asha", "right"), ("asha", "rïght"),
])
def test_a_wrong_login_is_refused(client, name, password):
    res = login(client, name, password)
    assert res.status_code == 401 and "token" not in res.text
    assert res.json()["detail"] == "Wrong name or password"  # does not say which of the two


@pytest.mark.parametrize("body", [b'{"name": "asha", "password": "\\ud800"}', b'{"name": "\\ud800", "password": "right"}'])
def test_broken_text_is_a_wrong_login_not_a_crash(body):
    res = TestClient(app, raise_server_exceptions=False).post("/login", content=body, headers={"Content-Type": "application/json"})
    assert res.status_code == 401


def test_logging_out_ends_only_that_session(client):
    here, elsewhere = bearer(client), bearer(client)
    assert client.post("/logout", headers=here).status_code == 200
    assert client.get("/students", headers=here).status_code == 401
    assert client.get("/students", headers=elsewhere).status_code == 200


def test_a_session_ends_after_a_working_day(client, monkeypatch):
    headers, start = bearer(client), auth.now()
    monkeypatch.setattr(auth, "now", lambda: start + 7.9 * 3600)
    assert client.get("/students", headers=headers).status_code == 200
    monkeypatch.setattr(auth, "now", lambda: start + 8.1 * 3600)
    assert client.get("/students", headers=headers).status_code == 401


def test_passwords_cannot_be_guessed_quickly(client, monkeypatch):
    start = auth.now()
    monkeypatch.setattr(auth, "now", lambda: start)
    logged_in = bearer(client)
    assert [login(client, password=f"guess{i}").status_code for i in range(11)] == [401] * 10 + [429]
    assert login(client).status_code == 429  # or a guesser would learn when one is right
    assert client.get("/students", headers=logged_in).status_code == 200
    assert login(TestClient(app, client=("another-computer", 1))).status_code == 200
    monkeypatch.setattr(auth, "now", lambda: start + 16 * 60)
    assert login(client).status_code == 200


def test_the_dashboard_can_log_in_and_sees_when_it_must(client):
    ask = {"Origin": DASHBOARD, "Access-Control-Request-Method": "GET", "Access-Control-Request-Headers": "authorization"}
    assert client.options("/students", headers=ask).status_code == 200
    refused = client.get("/students", headers={"Origin": DASHBOARD})
    assert refused.status_code == 401 and refused.headers["access-control-allow-origin"] == DASHBOARD


def test_without_staff_logins_there_is_one_random_password(monkeypatch, capsys):
    for value in (None, "", "asha:", "asha"):
        monkeypatch.delenv("STAFF_LOGINS", raising=False) if value is None else monkeypatch.setenv("STAFF_LOGINS", value)
        first, second = auth.staff_logins(), auth.staff_logins()
        assert list(first) == ["staff"] and len(first["staff"]) >= 12 and first != second
        assert first["staff"] in capsys.readouterr().out
