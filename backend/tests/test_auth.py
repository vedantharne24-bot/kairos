from app.auth.tokens import REFRESH_COOKIE
from tests.conftest import PASSWORD, auth_headers, register


def test_register_returns_tokens_and_sets_refresh_cookie(client):
    response = client.post("/api/v1/auth/register", json={
        "email": "New.Student@Example.com", "password": PASSWORD, "full_name": "New Student"})
    assert response.status_code == 201
    body = response.json()
    assert body["user"]["email"] == "new.student@example.com"
    assert body["user"]["role"] == "student"
    assert body["user"]["needs_onboarding"] is True
    assert REFRESH_COOKIE in response.cookies
    me = client.get("/api/v1/auth/me", headers=auth_headers(body["access_token"]))
    assert me.status_code == 200 and me.json()["full_name"] == "New Student"


def test_duplicate_email_conflicts(client):
    register(client, "dup@example.com")
    response = client.post("/api/v1/auth/register", json={"email": "DUP@example.com", "password": PASSWORD,
                                                           "full_name": "Again"})
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "conflict"


def test_weak_password_rejected(client):
    response = client.post("/api/v1/auth/register", json={"email": "weak@example.com", "password": "abcdefgh",
                                                           "full_name": "Weak"})
    assert response.status_code == 422
    assert "number" in response.json()["error"]["message"]


def test_password_is_hashed(client, db):
    from app.models import User

    register(client, "hash@example.com")
    user = db.query(User).filter_by(email="hash@example.com").one()
    assert user.password_hash != PASSWORD and user.password_hash.startswith("$2")


def test_login_success_and_failure(client):
    register(client, "login@example.com")
    ok = client.post("/api/v1/auth/login", json={"email": "login@example.com", "password": PASSWORD})
    assert ok.status_code == 200 and ok.json()["access_token"]
    bad = client.post("/api/v1/auth/login", json={"email": "login@example.com", "password": "Wrong@1234"})
    assert bad.status_code == 401
    unknown = client.post("/api/v1/auth/login", json={"email": "nobody@example.com", "password": PASSWORD})
    assert unknown.status_code == 401
    assert bad.json()["error"]["message"] == unknown.json()["error"]["message"]  # no account enumeration


def test_protected_route_requires_token(client):
    assert client.get("/api/v1/auth/me").status_code == 401
    assert client.get("/api/v1/auth/me", headers=auth_headers("not-a-jwt")).status_code == 401


def test_refresh_rotates_and_detects_reuse(client):
    first = client.post("/api/v1/auth/register", json={"email": "r@example.com", "password": PASSWORD, "full_name": "Rhea R"})
    old_cookie = first.cookies[REFRESH_COOKIE]
    rotated = client.post("/api/v1/auth/refresh")
    assert rotated.status_code == 200
    new_cookie = rotated.cookies[REFRESH_COOKIE]
    assert new_cookie != old_cookie
    # replaying the old token revokes the whole session family
    client.cookies.set(REFRESH_COOKIE, old_cookie, path="/api/v1/auth")
    assert client.post("/api/v1/auth/refresh").status_code == 401
    client.cookies.set(REFRESH_COOKIE, new_cookie, path="/api/v1/auth")
    assert client.post("/api/v1/auth/refresh").status_code == 401


def test_logout_revokes_refresh(client):
    register(client, "out@example.com")
    assert client.post("/api/v1/auth/logout").status_code == 200
    assert client.post("/api/v1/auth/refresh").status_code == 401


def test_faculty_registration_requires_invite_code(client):
    denied = client.post("/api/v1/auth/register", json={"email": "f@example.com", "password": PASSWORD,
                                                         "full_name": "Prof F", "role": "faculty"})
    assert denied.status_code == 403
    wrong = client.post("/api/v1/auth/register", json={"email": "f@example.com", "password": PASSWORD,
                                                        "full_name": "Prof F", "role": "faculty", "invite_code": "nope"})
    assert wrong.status_code == 403
    ok = register(client, "f@example.com", role="faculty", invite_code="TEST-INVITE")
    assert ok["user"]["role"] == "faculty"


def test_admin_cannot_self_register(client):
    response = client.post("/api/v1/auth/register", json={"email": "a@example.com", "password": PASSWORD,
                                                           "full_name": "Admin", "role": "admin"})
    assert response.status_code == 422


def test_referral_code_links_accounts_and_awards_badge(client, db):
    from app.models import Achievement, User

    referrer = register(client, "ref@example.com")
    code = referrer["user"]["referral_code"]
    register(client, "friend@example.com", referral_code=code)
    friend = db.query(User).filter_by(email="friend@example.com").one()
    assert friend.referred_by_id == referrer["user"]["id"]
    assert db.query(Achievement).filter_by(code="study_circle").count() == 1


def test_login_rate_limited(client):
    register(client, "rl@example.com")
    for _ in range(10):
        client.post("/api/v1/auth/login", json={"email": "rl@example.com", "password": "Wrong@1234"})
    response = client.post("/api/v1/auth/login", json={"email": "rl@example.com", "password": PASSWORD})
    assert response.status_code == 429
