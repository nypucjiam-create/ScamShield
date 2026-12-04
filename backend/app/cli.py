"""Operational CLI: `python -m app.cli seed | seed-population | create-admin EMAIL | purge-expired | purge-test-accounts`."""

from __future__ import annotations

import argparse
import asyncio
import secrets
import string
from datetime import timedelta

from sqlalchemy import delete, select

from app.core.config import BACKEND_DIR
from app.core.db import dispose_engine, get_sessionmaker
from app.core.security import hash_password, utcnow
from app.core.settings_store import DEFAULTS
from app.models import (
    Organization,
    OrganizationMember,
    Payment,
    Role,
    Subscription,
    SubscriptionPlan,
    SystemSetting,
    User,
    UserRole,
)
from app.seed_data import PLANS, ROLES

SEED_FILE = BACKEND_DIR / ".env.dev-seed"


def _gen_password() -> str:
    alphabet = string.ascii_letters + string.digits
    while True:
        pw = "".join(secrets.choice(alphabet) for _ in range(16))
        if any(c.isdigit() for c in pw) and any(c.isalpha() for c in pw):
            return pw


async def seed_reference(db) -> None:  # type: ignore[no-untyped-def]
    for code, name, desc in ROLES:
        role = (await db.execute(select(Role).where(Role.code == code))).scalar_one_or_none()
        if role is None:
            db.add(Role(code=code, name=name, description=desc))
    for p in PLANS:
        plan = (
            await db.execute(select(SubscriptionPlan).where(SubscriptionPlan.code == p["code"]))
        ).scalar_one_or_none()
        if plan is None:
            db.add(SubscriptionPlan(**p))
    for key, spec in DEFAULTS.items():
        if await db.get(SystemSetting, key) is None:
            db.add(SystemSetting(key=key, value=spec["value"], description=spec.get("description")))
    try:
        from app.risk.indicators import seed_indicators

        await seed_indicators(db)
    except ImportError:
        pass
    await db.flush()


async def _role(db, code: str) -> Role:  # type: ignore[no-untyped-def]
    return (await db.execute(select(Role).where(Role.code == code))).scalar_one()


async def _ensure_user(db, email: str, name: str, roles: list[str], creds: dict[str, str]) -> User:  # type: ignore[no-untyped-def]
    user = (await db.execute(select(User).where(User.email == email))).scalar_one_or_none()
    if user is None:
        pw = _gen_password()
        user = User(
            email=email,
            password_hash=hash_password(pw),
            full_name=name,
            locale="ru",
            is_demo=True,
            email_verified_at=utcnow(),
        )
        db.add(user)
        await db.flush()
        creds[email] = pw
    for code in roles:
        r = await _role(db, code)
        if await db.get(UserRole, (user.id, r.id)) is None:
            db.add(UserRole(user_id=user.id, role_id=r.id))
    return user


async def _ensure_sub(db, plan_code: str, *, user_id=None, org_id=None) -> None:  # type: ignore[no-untyped-def]
    q = select(Subscription).where(Subscription.status == "active")
    q = (
        q.where(Subscription.organization_id == org_id)
        if org_id
        else q.where(Subscription.user_id == user_id)
    )
    if (await db.execute(q)).scalars().first() is not None:
        return
    plan = (await db.execute(select(SubscriptionPlan).where(SubscriptionPlan.code == plan_code))).scalar_one()
    now = utcnow()
    db.add(
        Subscription(
            plan_id=plan.id,
            user_id=user_id,
            organization_id=org_id,
            status="active",
            current_period_start=now,
            current_period_end=now + timedelta(days=30),
        )
    )


async def seed_demo(db) -> dict[str, str]:  # type: ignore[no-untyped-def]
    creds: dict[str, str] = {}
    domain = "demo.example.com"  # RFC 2606 reserved; ".local" is rejected by email validation
    await _ensure_user(db, f"admin@{domain}", "Demo Admin", ["admin", "free_user"], creds)
    await _ensure_user(db, f"free@{domain}", "Demo Free User", ["free_user"], creds)
    pro = await _ensure_user(db, f"pro@{domain}", "Demo Pro User", ["free_user", "pro_user"], creds)
    owner = await _ensure_user(
        db, f"owner@{domain}", "Demo Business Owner", ["free_user", "business_owner"], creds
    )
    member = await _ensure_user(
        db, f"member@{domain}", "Demo Business Member", ["free_user", "business_member"], creds
    )
    await db.flush()
    await _ensure_sub(db, "pro", user_id=pro.id)
    org = (
        await db.execute(select(Organization).where(Organization.slug == "demo-business"))
    ).scalar_one_or_none()
    if org is None:
        org = Organization(
            name="Demo Business",
            slug="demo-business",
            owner_id=owner.id,
            industry="retail",
            contact_email=f"owner@{domain}",
            is_demo=True,
        )
        db.add(org)
        await db.flush()
        db.add(OrganizationMember(organization_id=org.id, user_id=owner.id, role="owner"))
        db.add(OrganizationMember(organization_id=org.id, user_id=member.id, role="member"))
    await _ensure_sub(db, "business", org_id=org.id)
    return creds


def _write_creds(creds: dict[str, str]) -> None:
    if not creds:
        return
    existing = (
        SEED_FILE.read_text(encoding="utf-8")
        if SEED_FILE.exists()
        else ("# Generated demo credentials (local development only, gitignored). Do not commit.\n")
    )
    lines = [f"{email}={pw}\n" for email, pw in creds.items()]
    SEED_FILE.write_text(existing + "".join(lines), encoding="utf-8")


async def cmd_seed(demo: bool) -> None:
    async with get_sessionmaker()() as db:
        await seed_reference(db)
        creds = await seed_demo(db) if demo else {}
        await register_models(db)
        await db.commit()
    _write_creds(creds)
    print(
        f"Seed complete. Reference data ok. New demo accounts: {len(creds)}"
        + (f" (credentials written to {SEED_FILE.name})" if creds else "")
    )


async def cmd_create_admin(email: str) -> None:
    async with get_sessionmaker()() as db:
        await seed_reference(db)
        creds: dict[str, str] = {}
        user = (await db.execute(select(User).where(User.email == email.lower()))).scalar_one_or_none()
        if user is None:
            pw = _gen_password()
            user = User(email=email.lower(), password_hash=hash_password(pw), full_name="Administrator")
            db.add(user)
            await db.flush()
            creds[email.lower()] = pw
        for code in ("admin", "free_user"):
            r = await _role(db, code)
            if await db.get(UserRole, (user.id, r.id)) is None:
                db.add(UserRole(user_id=user.id, role_id=r.id))
        await db.commit()
    _write_creds(creds)
    print(
        "Admin ready." + (f" Password written to {SEED_FILE.name}" if creds else " (existing user promoted)")
    )


async def cmd_purge() -> None:
    from app.jobs import purge_expired

    async with get_sessionmaker()() as db:
        n = await purge_expired(db)
        await db.commit()
    print(f"Purged {n} expired scans")


# Accounts the Playwright suite registers: e2e-<tag>-<random>@example.com.
TEST_EMAIL_PATTERN = "e2e-%@example.com"


async def purge_test_accounts(db) -> tuple[int, int]:  # type: ignore[no-untyped-def]
    """Delete end-to-end test accounts and the organizations they own, with their data."""
    user_ids = [
        i for (i,) in (await db.execute(select(User.id).where(User.email.like(TEST_EMAIL_PATTERN)))).all()
    ]
    if not user_ids:
        return 0, 0
    org_ids = [
        i
        for (i,) in (
            await db.execute(select(Organization.id).where(Organization.owner_id.in_(user_ids)))
        ).all()
    ]
    if org_ids:
        await db.execute(delete(Payment).where(Payment.organization_id.in_(org_ids)))
        await db.execute(delete(Organization).where(Organization.id.in_(org_ids)))
    await db.execute(delete(Payment).where(Payment.user_id.in_(user_ids)))
    await db.execute(delete(User).where(User.id.in_(user_ids)))
    return len(user_ids), len(org_ids)


async def cmd_purge_test_accounts() -> None:
    async with get_sessionmaker()() as db:
        users, orgs = await purge_test_accounts(db)
        await db.commit()
    print(f"Removed {users} test accounts and {orgs} of their organizations")


async def register_models(db) -> int:  # type: ignore[no-untyped-def]
    """Register trained artifacts (app/ml/artifacts/*_metrics.json) as ModelVersion rows; newest per task active."""
    import json
    from datetime import datetime

    from sqlalchemy import update

    from app.ml.inference import ARTIFACTS
    from app.models.misc import ModelVersion

    n = 0
    for mfile in sorted(ARTIFACTS.glob("*_metrics.json")):
        meta = json.loads(mfile.read_text(encoding="utf-8"))
        sha = meta.get("artifact_sha256")
        if not sha:
            continue
        row = (
            await db.execute(select(ModelVersion).where(ModelVersion.artifact_sha256 == sha))
        ).scalar_one_or_none()
        await db.execute(
            update(ModelVersion).where(ModelVersion.task == meta["task"]).values(is_active=False)
        )
        if row is None:
            row = ModelVersion(
                name=meta["name"][:64],
                version=meta["version"][:32],
                task=meta["task"],
                algorithm=meta["algorithm"][:64],
                metrics=meta.get("metrics", {}),
                dataset_manifest={
                    "datasets": meta.get("dataset_manifest", []),
                    "synthetic": meta.get("synthetic_data", True),
                    "split": meta.get("split", {}),
                },
                artifact_sha256=sha,
                trained_at=datetime.fromisoformat(meta["trained_at"]) if meta.get("trained_at") else None,
            )
            db.add(row)
            n += 1
        row.is_active = True
        await db.flush()
    return n


async def cmd_register_models() -> None:
    async with get_sessionmaker()() as db:
        n = await register_models(db)
        await db.commit()
    print(f"Model registry updated ({n} new versions)")


async def cmd_population(count: int, remove: bool) -> None:
    from app.synthetic_population import DOMAIN, remove_population, seed_population

    async with get_sessionmaker()() as db:
        await seed_reference(db)
        n = await remove_population(db) if remove else await seed_population(db, count)
        await db.commit()
    verb = "Removed" if remove else "Added"
    print(f"{verb} {n} demo users (@{DOMAIN}, marked is_demo; they cannot sign in)")


def main() -> None:
    parser = argparse.ArgumentParser(prog="app.cli")
    sub = parser.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("seed")
    s.add_argument("--no-demo", action="store_true")
    a = sub.add_parser("create-admin")
    a.add_argument("email")
    pop = sub.add_parser("seed-population", help="synthetic demo users for the admin panel")
    pop.add_argument("--count", type=int, default=300)
    pop.add_argument("--remove", action="store_true")
    sub.add_parser("purge-expired")
    sub.add_parser("purge-test-accounts", help="delete accounts left by the e2e suite")
    sub.add_parser("register-models")
    args = parser.parse_args()

    async def run() -> None:
        try:
            if args.cmd == "seed":
                await cmd_seed(not args.no_demo)
            elif args.cmd == "create-admin":
                await cmd_create_admin(args.email)
            elif args.cmd == "seed-population":
                await cmd_population(args.count, args.remove)
            elif args.cmd == "purge-test-accounts":
                await cmd_purge_test_accounts()
            elif args.cmd == "register-models":
                await cmd_register_models()
            else:
                await cmd_purge()
        finally:
            await dispose_engine()

    asyncio.run(run())


if __name__ == "__main__":
    main()
