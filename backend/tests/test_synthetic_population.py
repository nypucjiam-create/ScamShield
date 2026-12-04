"""The synthetic demo population: gender-consistent Kazakh names, kept apart by is_demo, unable to sign in."""

from __future__ import annotations

from sqlalchemy import func, select

from app.core.db import get_sessionmaker
from app.models import Organization, Payment, Scan, User
from app.synthetic_population import (
    DOMAIN,
    FEMALE_NAMES,
    MALE_NAMES,
    SURNAMES,
    people,
    remove_population,
    seed_population,
    surname,
)


def test_surnames_agree_with_gender():
    assert surname("Ахметов", female=True) == "Ахметова"
    assert surname("Жумабаев", female=True) == "Жумабаева"
    assert surname("Мусин", female=True) == "Мусина"
    assert surname("Серікұлы", female=True) == "Серікқызы"
    assert surname("Ахметов", female=False) == "Ахметов"
    for s in SURNAMES:  # every listed surname has a female form
        surname(s, female=True)


def test_people_are_unique_and_consistent():
    crowd = people(300)
    assert len({p["full_name"] for p in crowd}) == 300
    assert len({p["email"] for p in crowd}) == 300
    assert not set(MALE_NAMES) & set(FEMALE_NAMES)
    for p in crowd:
        first, last = p["full_name"].split(" ")
        assert first in (FEMALE_NAMES if p["female"] else MALE_NAMES)
        if p["female"]:
            assert last.endswith(("ова", "ева", "ина", "қызы")), p["full_name"]
        else:
            assert last.endswith(("ов", "ев", "ин", "ұлы")), p["full_name"]
        assert p["email"].endswith(f"@{DOMAIN}") and p["email"].isascii()
    assert people(300)[0]["full_name"] == crowd[0]["full_name"]  # deterministic


async def test_seed_is_marked_idempotent_and_removable(client):
    async with get_sessionmaker()() as db:
        assert await seed_population(db, count=80) == 80
        await db.commit()
        assert await seed_population(db, count=80) == 0  # nothing new on a second run
        await db.commit()
        users = (await db.execute(select(User).where(User.email.like(f"%@{DOMAIN}")))).scalars().all()
        assert len(users) == 80 and all(u.is_demo for u in users)
        orgs = (await db.execute(select(Organization))).scalars().all()
        assert orgs and all(o.is_demo and "SYNTHETIC" not in o.name for o in orgs)
        assert (await db.execute(select(func.count()).select_from(Scan))).scalar_one() > 0
        email = users[0].email

    await client.get("/api/v1/auth/csrf")
    r = await client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "anything-at-all-1A"},
        headers={"X-CSRF-Token": client.cookies.get("ss_csrf")},
    )
    assert r.status_code == 401  # synthetic people cannot sign in

    async with get_sessionmaker()() as db:
        assert await remove_population(db) == 80
        await db.commit()
        for model in (User, Organization, Payment, Scan):
            assert (await db.execute(select(func.count()).select_from(model))).scalar_one() == 0, model
