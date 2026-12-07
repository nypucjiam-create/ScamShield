from __future__ import annotations

from tests.conftest import STRONG_PW, register, unique_email


async def test_health_live(client):
    r = await client.get("/api/v1/health/live")
    assert r.status_code == 200
    assert r.headers["x-content-type-options"] == "nosniff"
    assert "x-request-id" in r.headers


async def test_register_login_me_logout(client):
    email = unique_email()
    u = await register(client, email)
    assert u["email"] == email
    assert "free_user" in u["roles"]
    me = await client.get("/api/v1/auth/me")
    assert me.status_code == 200
    body = me.json()
    assert body["plan"]["code"] == "free"
    assert body["plan"]["entitlements"]["daily_scan_limit"] == 5
    r = await client.post("/api/v1/auth/logout")
    assert r.status_code == 204
    client.cookies.delete("ss_access")
    assert (await client.get("/api/v1/auth/me")).status_code == 401
    r = await client.post("/api/v1/auth/login", json={"email": email, "password": STRONG_PW})
    assert r.status_code == 200
    assert (await client.get("/api/v1/auth/me")).status_code == 200


async def test_register_rejects_weak_password_and_duplicates(client):
    email = unique_email()
    r = await client.post(
        "/api/v1/auth/register", json={"email": email, "password": "short", "accept_terms": True}
    )
    assert r.status_code == 422
    assert r.json()["code"].startswith("password_")
    await register(client, email)
    r = await client.post(
        "/api/v1/auth/register", json={"email": email.upper(), "password": STRONG_PW, "accept_terms": True}
    )
    assert r.status_code == 409
    assert r.json()["code"] == "email_taken"


async def test_register_requires_terms(client):
    r = await client.post(
        "/api/v1/auth/register", json={"email": unique_email(), "password": STRONG_PW, "accept_terms": False}
    )
    assert r.status_code == 422


async def test_password_hash_is_argon2(client):
    from sqlalchemy import select

    from app.core.db import get_sessionmaker
    from app.models import User

    email = unique_email()
    await register(client, email)
    async with get_sessionmaker()() as db:
        h = (await db.execute(select(User.password_hash).where(User.email == email))).scalar_one()
    assert h.startswith("$argon2id$")
    assert STRONG_PW not in h


async def test_invalid_login_is_generic(client):
    email = unique_email()
    await register(client, email)
    client.cookies.clear()
    r1 = await client.post("/api/v1/auth/login", json={"email": email, "password": "Wrong-password-1"})
    r2 = await client.post(
        "/api/v1/auth/login", json={"email": unique_email(), "password": "Wrong-password-1"}
    )
    assert r1.status_code == r2.status_code == 401
    assert r1.json()["code"] == r2.json()["code"] == "invalid_credentials"


async def test_lockout_after_repeated_failures(client):
    email = unique_email()
    await register(client, email)
    client.cookies.clear()
    for _ in range(8):
        await client.post("/api/v1/auth/login", json={"email": email, "password": "Wrong-password-1"})
    from app.core.ratelimit import get_limiter

    get_limiter().reset_memory()
    r = await client.post("/api/v1/auth/login", json={"email": email, "password": STRONG_PW})
    assert r.status_code == 423


async def test_login_rate_limited(client):
    email = unique_email()
    codes = []
    for _ in range(12):
        r = await client.post("/api/v1/auth/login", json={"email": email, "password": "Wrong-password-1"})
        codes.append(r.status_code)
    assert 429 in codes
    r = await client.post("/api/v1/auth/login", json={"email": email, "password": "Wrong-password-1"})
    assert "retry-after" in {k.lower() for k in r.headers}


async def test_csrf_required_for_cookie_mutations(client):
    await register(client)
    r = await client.patch("/api/v1/users/me", json={"full_name": "X"}, headers={"X-CSRF-Token": "wrong"})
    assert r.status_code == 403
    assert r.json()["code"] == "csrf_failed"
    r = await client.patch("/api/v1/users/me", json={"full_name": "Renamed"})
    assert r.status_code == 200
    assert r.json()["full_name"] == "Renamed"


async def test_refresh_rotation_and_reuse_detection(client, make_client):
    await register(client)
    old_refresh = client.cookies.get("ss_refresh", path="/api/v1/auth")
    assert old_refresh
    r = await client.post("/api/v1/auth/refresh")
    assert r.status_code == 200
    new_refresh = client.cookies.get("ss_refresh", path="/api/v1/auth")
    assert new_refresh and new_refresh != old_refresh
    attacker = make_client()
    attacker.cookies.set("ss_refresh", old_refresh, path="/api/v1/auth")
    r = await attacker.post("/api/v1/auth/refresh")
    assert r.status_code == 401
    # Reuse revoked the whole family, so the legitimate new token is also dead now.
    r = await client.post("/api/v1/auth/refresh")
    assert r.status_code == 401
    await attacker.aclose()


async def test_password_reset_flow(client):
    import re

    from app.core.config import VAR_DIR

    email = unique_email()
    await register(client, email)
    outbox = VAR_DIR / "outbox"
    before = set(outbox.glob("*.eml")) if outbox.exists() else set()
    r = await client.post("/api/v1/auth/forgot-password", json={"email": email, "locale": "kk"})
    assert r.status_code == 202
    r_unknown = await client.post("/api/v1/auth/forgot-password", json={"email": unique_email()})
    assert r_unknown.status_code == 202 and r_unknown.json() == r.json()
    new = sorted(set(outbox.glob("*.eml")) - before)
    assert len(new) == 1
    import email as email_lib
    from email import policy

    msg = email_lib.message_from_bytes(new[0].read_bytes(), policy=policy.default)
    content = msg.get_body().get_content()
    token = re.search(r"token=([A-Za-z0-9_\-]+)", content).group(1)
    assert "/kk/reset-password" in content and "қалпына келтіру" in msg["Subject"]
    r = await client.post(
        "/api/v1/auth/reset-password", json={"token": token, "password": "New-strong-pass-77", "locale": "ru"}
    )
    assert r.status_code == 200
    notice = sorted(set(outbox.glob("*.eml")) - before - set(new))
    assert len(notice) == 1  # the owner hears that the password changed
    changed = email_lib.message_from_bytes(notice[0].read_bytes(), policy=policy.default)
    assert (
        changed["Subject"] == "ScamShield KZ: пароль изменён"
        and "token" not in changed.get_body().get_content()
    )
    notice[0].unlink()
    # Sessions revoked and token single-use.
    assert (await client.get("/api/v1/auth/me")).status_code == 401
    r = await client.post(
        "/api/v1/auth/reset-password", json={"token": token, "password": "New-strong-pass-78"}
    )
    assert r.status_code == 400
    r = await client.post("/api/v1/auth/login", json={"email": email, "password": "New-strong-pass-77"})
    assert r.status_code == 200
    new[0].unlink()


def test_smtp_mode_sends_from_the_gmail_account(monkeypatch):
    from app.core import email as email_mod
    from app.core.config import get_settings

    sent: dict = {}

    class FakeSMTP:
        def __init__(self, host, port, timeout):
            sent["server"] = (host, port)

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def starttls(self):
            sent["tls"] = True

        def login(self, user, password):
            sent["login"] = (user, password)

        def send_message(self, msg):
            sent["from"], sent["to"] = msg["From"], msg["To"]

    s = get_settings()
    monkeypatch.setattr(s, "email_mode", "smtp")
    monkeypatch.setattr(s, "smtp_host", "smtp.gmail.com")
    monkeypatch.setattr(s, "smtp_port", 587)
    monkeypatch.setattr(s, "smtp_user", "team@example.com")
    monkeypatch.setattr(s, "smtp_password", "abcd efgh ijkl mnop")
    monkeypatch.setattr(email_mod.smtplib, "SMTP", FakeSMTP)
    email_mod._send_sync(email_mod._build("user@example.com", "Subject", "Body"))
    assert sent["server"] == ("smtp.gmail.com", 587) and sent["tls"]
    assert sent["login"] == ("team@example.com", "abcdefghijklmnop")
    assert sent["from"] == "ScamShield KZ <team@example.com>" and sent["to"] == "user@example.com"


async def test_sessions_list_and_revoke(client):
    await register(client)
    r = await client.get("/api/v1/users/me/sessions")
    assert r.status_code == 200
    sessions = r.json()
    assert len(sessions) == 1 and sessions[0]["current"]
    r = await client.delete(f"/api/v1/users/me/sessions/{sessions[0]['id']}")
    assert r.status_code == 204
    assert (await client.get("/api/v1/auth/me")).status_code == 401


async def test_delete_account_anonymises(client):
    email = unique_email()
    await register(client, email)
    r = await client.request("DELETE", "/api/v1/users/me", json={"password": STRONG_PW, "confirm": "DELETE"})
    assert r.status_code == 204
    r = await client.post("/api/v1/auth/login", json={"email": email, "password": STRONG_PW})
    assert r.status_code == 401


async def test_protected_routes_reject_anonymous(client):
    for path in ["/api/v1/auth/me", "/api/v1/users/me", "/api/v1/users/me/sessions"]:
        r = await client.get(path)
        assert r.status_code == 401, path
        assert r.json()["code"] == "unauthorized"
        assert "traceback" not in r.text.lower()


async def test_change_password_keeps_current_session(client, make_client):
    email = unique_email()
    await register(client, email)
    other = make_client()
    r = await other.post("/api/v1/auth/login", json={"email": email, "password": STRONG_PW})
    assert r.status_code == 200
    r = await client.post(
        "/api/v1/users/me/password", json={"current_password": STRONG_PW, "new_password": "Another-pass-99"}
    )
    assert r.status_code == 200
    assert (await client.get("/api/v1/auth/me")).status_code == 200
    assert (await other.get("/api/v1/auth/me")).status_code == 401
    await other.aclose()
