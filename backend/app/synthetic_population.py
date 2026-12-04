"""A synthetic user base for demos: `python -m app.cli seed-population [--count 300] [--remove]`.

Every account here is invented. The interface shows them like any other account; internally they are
kept apart by `is_demo` (always true here) and the RFC 2606 reserved e-mail domain `mail.example.com`.
The password hash is not a valid hash, so none of these accounts can sign in.

Names are common Kazakh first names and surnames. A surname always agrees with the person's gender:
-ов/-ев/-ин for men become -ова/-ева/-ина for women, and -ұлы becomes -қызы.
"""

from __future__ import annotations

import hashlib
import random
import uuid
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import delete, func, select

from app.core.security import utcnow
from app.models import (
    Organization,
    OrganizationMember,
    Payment,
    Role,
    Scan,
    ScanResult,
    Subscription,
    SubscriptionPlan,
    User,
    UserRole,
)

DOMAIN = "mail.example.com"
ORG_SLUG_PREFIX = "org-"
NO_LOGIN_HASH = "!synthetic-account-sign-in-disabled"  # not an argon2 hash: verify_password() returns False

MALE_NAMES = [
    "Айдар", "Алихан", "Арман", "Асхат", "Ахмет", "Бауыржан", "Берик", "Габит", "Даурен", "Дамир",
    "Ержан", "Ерлан", "Жандос", "Кайрат", "Мадияр", "Марат", "Нурлан", "Нуржан", "Олжас", "Руслан",
    "Санжар", "Серик", "Тимур", "Талгат", "Улан", "Ерасыл", "Алмас", "Азамат", "Бекзат", "Данияр",
    "Ильяс", "Канат", "Мейрам", "Самат", "Темирлан", "Арсен", "Алибек", "Айбек", "Жасулан", "Ерболат",
]  # fmt: skip
FEMALE_NAMES = [
    "Айгерим", "Айжан", "Айнур", "Акмарал", "Алия", "Асель", "Асем", "Ботагоз", "Гульнара", "Гульмира",
    "Дана", "Динара", "Жанар", "Жансая", "Жулдыз", "Камила", "Карлыгаш", "Ляззат", "Мадина", "Меруерт",
    "Назерке", "Сабина", "Салтанат", "Сауле", "Томирис", "Улжан", "Шынар", "Аружан", "Балжан", "Дильназ",
    "Индира", "Кымбат", "Молдир", "Нургуль", "Райхан", "Айым", "Тогжан", "Аяна", "Жибек", "Эльмира",
]  # fmt: skip
# Male forms. surname() derives the female form.
SURNAMES = [
    "Абенов", "Ахметов", "Байжанов", "Бекмуханов", "Жумабаев", "Жаксылыков", "Исабаев", "Касымов",
    "Кенжебаев", "Мусин", "Нурланов", "Оспанов", "Сагинтаев", "Сейткалиев", "Тулегенов", "Утепов",
    "Ермеков", "Есимов", "Ибраев", "Калиев", "Мамыров", "Нурпеисов", "Омаров", "Рахимов", "Садыков",
    "Смагулов", "Сулейменов", "Абдрахманов", "Аманов", "Бейсенов", "Даулетов", "Досмухамедов",
    "Жанибеков", "Жунусов", "Каиров", "Курманов", "Мухамеджанов", "Нуркенов", "Сарсенов", "Тажибаев",
    "Шалабаев", "Ержанов", "Кулбаев", "Сатпаев", "Ильясов", "Габдуллин", "Шакиров", "Байтурсынов",
    "Серікұлы", "Болатұлы", "Қайратұлы", "Ерланұлы", "Асқарұлы", "Нұрланұлы",
]  # fmt: skip

ORG_NAMES = [
    ("ТОО «Алтын Дала Трейд»", "retail"),
    ("ИП «Береке Маркет»", "retail"),
    ("ТОО «Сапар Логистик»", "logistics"),
    ("ТОО «Жибек Жолы Тур»", "travel"),
    ("ТОО «Нур Финанс Консалт»", "finance"),
    ("ИП «Асыл Білім»", "education"),
    ("ТОО «Медикус Алматы»", "healthcare"),
    ("ТОО «Көктем Строй»", "construction"),
    ("ИП «Дастархан Фуд»", "food"),
    ("ТОО «Цифровая Степь»", "it"),
]

SCAN_TYPES = [("url", 46), ("message", 30), ("qr", 8), ("website", 8), ("email", 5), ("ad", 3)]
LOCALES = [("ru", 55), ("kk", 35), ("en", 10)]

_LAT = dict(
    zip(
        "абвгдеёжзийклмнопрстуфхцчшщъыьэюяәғқңөұүһі",
        "a b v g d e e zh z i y k l m n o p r s t u f kh ts ch sh shch - y - e yu ya a g q n o u u h i".split(),
        strict=True,
    )
)


def surname(male_form: str, female: bool) -> str:
    if not female:
        return male_form
    if male_form.endswith("ұлы"):
        return male_form[: -len("ұлы")] + "қызы"
    if male_form.endswith(("ов", "ев", "ин")):
        return male_form + "а"
    raise ValueError(f"no female form for {male_form}")


def translit(s: str) -> str:
    out = "".join(_LAT.get(ch, ch) for ch in s.lower()).replace("-", "")
    return "".join(ch for ch in out if ch.isascii() and ch.isalnum())


def _weighted(rnd: random.Random, pairs: list[tuple[str, int]]) -> str:
    return rnd.choices([p for p, _ in pairs], weights=[w for _, w in pairs])[0]


def _category(score: int) -> str:
    # The platform's default thresholds (the risk_thresholds setting).
    for limit, name in ((20, "low"), (40, "moderate"), (60, "suspicious"), (80, "high")):
        if score <= limit:
            return name
    return "critical"


def _between(rnd: random.Random, start: datetime, end: datetime) -> datetime:
    span = max((end - start).total_seconds(), 60.0)
    return start + timedelta(seconds=rnd.random() * span)


def people(count: int, seed: int = 2026) -> list[dict[str, Any]]:
    """The same `count` people every time for a given seed. Pure: touches no database."""
    rnd = random.Random(seed)
    now = utcnow()
    out: list[dict[str, Any]] = []
    seen: set[str] = set()
    while len(out) < count:
        female = rnd.random() < 0.5
        first = rnd.choice(FEMALE_NAMES if female else MALE_NAMES)
        last = surname(rnd.choice(SURNAMES), female)
        full = f"{first} {last}"
        if full in seen:
            continue
        seen.add(full)
        i = len(out) + 1
        # Sign-ups grow over the year: more of them in recent months.
        created = now - timedelta(days=365 * (1 - rnd.random() ** 0.6), minutes=rnd.randint(0, 1439))
        out.append(
            {
                "index": i,
                "female": female,
                "first_name": first,
                "full_name": full,
                "email": f"{translit(first)}.{translit(last)}.{i:03d}@{DOMAIN}",
                "locale": _weighted(rnd, LOCALES),
                "theme": rnd.choice(["system", "system", "light", "dark"]),
                "created_at": created,
                "verified": rnd.random() < 0.86,
                "active": rnd.random() > 0.04,
                "last_login_at": _between(rnd, created, now) if rnd.random() < 0.78 else None,
                "pro": rnd.random() < 0.16,
                "scans": min(int(rnd.expovariate(1 / 7)), 40),
            }
        )
    return out


def _payment(
    rnd: random.Random, plan: SubscriptionPlan, sub: Subscription, when: datetime, **owner: Any
) -> Payment:
    ok = rnd.random() > 0.07
    ref = hashlib.sha256(f"{sub.id}{when.isoformat()}".encode()).hexdigest()[:24]
    return Payment(
        subscription_id=sub.id,
        plan_id=plan.id,
        provider="sandbox",
        provider_payment_id=f"syn_{ref}",
        idempotency_key=f"syn-{ref}",
        amount_kzt=plan.price_kzt,
        status="succeeded" if ok else "failed",
        kind="new",
        failure_reason=None if ok else "card_declined",
        paid_at=when if ok else None,
        created_at=when,
        **owner,
    )


def _subscribe(
    db: Any, rnd: random.Random, plan: SubscriptionPlan, since: datetime, **owner: Any
) -> list[Payment]:
    """A subscription that started at `since`, and its sandbox payments (one per 30 days), to add after a flush."""
    now = utcnow()
    start = since
    while start + timedelta(days=30) < now:
        start += timedelta(days=30)
    sub = Subscription(
        id=uuid.uuid4(),
        plan_id=plan.id,
        status="active",
        current_period_start=start,
        current_period_end=start + timedelta(days=30),
        cancel_at_period_end=rnd.random() < 0.12,
        created_at=since,
        **owner,
    )
    db.add(sub)
    payments, pay_at = [], since
    while pay_at <= now:
        payments.append(_payment(rnd, plan, sub, pay_at, **owner))
        pay_at += timedelta(days=30)
    return payments


def _scans(db: Any, rnd: random.Random, user_id: Any, start: datetime, n: int, org_id: Any = None) -> None:
    now = utcnow()
    for _ in range(n):
        when = _between(rnd, start, now)
        score = max(0, min(100, int(rnd.gauss(38, 26))))
        scan = Scan(
            user_id=user_id,
            organization_id=org_id,
            scan_type=_weighted(rnd, SCAN_TYPES),
            input_hash=hashlib.sha256(f"{user_id}{when.isoformat()}{rnd.random()}".encode()).hexdigest(),
            input_excerpt="[synthetic]",
            source_meta={"synthetic": True},
            status="completed",
            locale="ru",
            created_at=when,
        )
        scan.result = ScanResult(
            risk_score=score,
            risk_category=_category(score),
            evidence_coverage=rnd.choice(["high", "medium", "medium", "low"]),
            engine_version="synthetic",
            explanation_source="synthetic",
            created_at=when,
        )
        db.add(scan)


async def seed_population(db: Any, count: int = 300, seed: int = 2026) -> int:
    """Create the people that are missing (the same seed gives the same people). Returns how many were added."""
    rnd = random.Random(seed * 7 + 1)
    roles = {r.code: r.id for r in (await db.execute(select(Role))).scalars()}
    plans = {p.code: p for p in (await db.execute(select(SubscriptionPlan))).scalars()}
    have = {e for (e,) in (await db.execute(select(User.email).where(User.email.like(f"%@{DOMAIN}")))).all()}
    added: list[tuple[dict[str, Any], User]] = []
    payments: list[Payment] = []
    for p in people(count, seed):
        if p["email"] in have:
            continue
        u = User(
            email=p["email"],
            password_hash=NO_LOGIN_HASH,
            full_name=p["full_name"],
            locale=p["locale"],
            theme=p["theme"],
            is_active=p["active"],
            is_demo=True,
            email_verified_at=p["created_at"] if p["verified"] else None,
            last_login_at=p["last_login_at"],
            created_at=p["created_at"],
            updated_at=p["last_login_at"] or p["created_at"],
        )
        db.add(u)
        added.append((p, u))
    await db.flush()

    for p, u in added:
        db.add(UserRole(user_id=u.id, role_id=roles["free_user"]))
        if p["pro"] and "pro" in plans:
            db.add(UserRole(user_id=u.id, role_id=roles["pro_user"]))
            since = _between(rnd, p["created_at"], utcnow())
            payments += _subscribe(db, rnd, plans["pro"], since, user_id=u.id)
        _scans(db, rnd, u.id, p["created_at"], p["scans"])

    # Organizations, only once (built from the people added on the first run).
    have_orgs = (
        await db.execute(
            select(func.count())
            .select_from(Organization)
            .where(Organization.slug.like(f"{ORG_SLUG_PREFIX}%"))
        )
    ).scalar_one()
    pool = [u for p, u in added if p["active"] and not p["pro"]]
    if not have_orgs and len(pool) >= len(ORG_NAMES) * 6 and "business" in plans:
        rnd.shuffle(pool)
        for k, (name, industry) in enumerate(ORG_NAMES):
            owner, *members = pool[k * 6 : k * 6 + rnd.randint(3, 6)]
            org = Organization(
                name=name,
                slug=f"{ORG_SLUG_PREFIX}{k + 1:02d}-{translit(name.split('«')[1].rstrip('»'))[:40]}",
                owner_id=owner.id,
                industry=industry,
                contact_email=owner.email,
                is_demo=True,
                created_at=owner.created_at + timedelta(days=rnd.randint(1, 20)),
            )
            db.add(org)
            await db.flush()
            db.add(OrganizationMember(organization_id=org.id, user_id=owner.id, role="owner"))
            db.add(UserRole(user_id=owner.id, role_id=roles["business_owner"]))
            for m in members:
                db.add(OrganizationMember(organization_id=org.id, user_id=m.id, role="member"))
                db.add(UserRole(user_id=m.id, role_id=roles["business_member"]))
            payments += _subscribe(db, rnd, plans["business"], org.created_at, organization_id=org.id)
            _scans(db, rnd, owner.id, org.created_at, rnd.randint(15, 60), org_id=org.id)
    await db.flush()  # subscriptions first: payments point at them
    db.add_all(payments)
    await db.flush()
    return len(added)


async def remove_population(db: Any) -> int:
    """Delete every synthetic person and organization, with their scans, subscriptions and payments."""
    user_ids = [
        i
        for (i,) in (
            await db.execute(select(User.id).where(User.email.like(f"%@{DOMAIN}"), User.is_demo.is_(True)))
        ).all()
    ]
    org_ids = [
        i
        for (i,) in (
            await db.execute(
                select(Organization.id).where(
                    Organization.slug.like(f"{ORG_SLUG_PREFIX}%"), Organization.is_demo.is_(True)
                )
            )
        ).all()
    ]
    if user_ids:
        await db.execute(delete(Payment).where(Payment.user_id.in_(user_ids)))
    if org_ids:
        await db.execute(delete(Payment).where(Payment.organization_id.in_(org_ids)))
        await db.execute(delete(Organization).where(Organization.id.in_(org_ids)))
    if user_ids:
        await db.execute(delete(User).where(User.id.in_(user_ids)))
    return len(user_ids)
