"""Диаграммы для қорытынды есеп (ScamShield KZ).

Барлық сандар docs/labs/ және репозиторий файлдарынан алынған.
Іске қосу: python docs/report/make_figures.py
"""

from __future__ import annotations

import csv
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import numpy as np
from datetime import date, timedelta
from matplotlib.patches import FancyBboxPatch

ROOT = Path(__file__).resolve().parents[2]
OUT = Path(__file__).resolve().parent / "figures"
OUT.mkdir(exist_ok=True)

plt.rcParams.update(
    {
        "font.family": "Arial",
        "font.size": 10,
        "axes.spines.top": False,
        "axes.spines.right": False,
        "axes.titleweight": "bold",
        "axes.titlesize": 11,
        "savefig.dpi": 200,
        "savefig.bbox": "tight",
    }
)
NAVY, CYAN, AMBER, RED, GREEN, GREY = "#1E3A5F", "#1F9BB5", "#E0A030", "#C8473D", "#3C9A5F", "#9AA5B1"


def save(fig, name):
    fig.savefig(OUT / f"{name}.png", facecolor="white")
    plt.close(fig)


# 1. Жоба уақыт шкаласы
def timeline():
    fig, ax = plt.subplots(figsize=(9, 3.6))
    start = date(2026, 9, 3)
    phases = [
        ("Дайындық (0)", 1, 2, GREY),
        ("1-инкремент: сілтеме, хабарлама, QR", 3, 6, CYAN),
        ("2-инкремент: хат, хабарландыру, сайт, PDF", 7, 10, NAVY),
        ("3-инкремент: тарифтер, Business, енгізу", 11, 14, AMBER),
        ("Қорғау", 15, 15, RED),
    ]
    for i, (label, w1, w2, c) in enumerate(phases):
        s = start + timedelta(weeks=w1 - 1)
        e = start + timedelta(weeks=w2)
        ax.barh(i, (e - s).days, left=mdates.date2num(s), color=c, height=0.55)
    events = [
        (date(2026, 11, 26), "26.11 MVP (M1–M5) тексерілді", -0.75),
        (date(2026, 12, 4), "04.12 алғашқы жасыл CI", -1.25),
    ]
    for d, t, y in events:
        ax.axvline(mdates.date2num(d), color=RED, ls="--", lw=1)
        ax.text(mdates.date2num(d) - 1, y, t, fontsize=8, color=RED, ha="right", va="center")
    ax.set_yticks(range(len(phases)), [p[0] for p in phases], fontsize=9)
    ax.set_ylim(len(phases) - 0.4, -1.6)
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%d.%m"))
    ax.xaxis.set_major_locator(mdates.WeekdayLocator(byweekday=3, interval=2))
    ax.tick_params(axis="y", length=0)
    ax.set_xlim(mdates.date2num(start) - 2, mdates.date2num(date(2026, 12, 20)))
    ax.spines["left"].set_visible(False)
    ax.set_title("Жобаның уақыт шкаласы: 03.09–16.12.2026 (15 апта)")
    save(fig, "f01_timeline")


# 2. Вакансиялар жиілігі (ЛЗ 1)
def jobs():
    rows = [
        ("Жоба жүргізу тәжірибесі", 8),
        ("Жоспарлау, мерзімді бақылау", 7),
        ("Тапсырыс берушімен коммуникация", 6),
        ("Талаптармен жұмыс, ТТ", 6),
        ("Тапсырма трекері (Jira)", 5),
        ("Agile / Scrum", 5),
        ("Тәуекелдерді басқару", 5),
        ("Ағылшын тілі", 4),
        ("Есептілік және статус", 4),
        ("API және интеграциялар", 3),
    ]
    fig, ax = plt.subplots(figsize=(7.5, 3.6))
    labels = [r[0] for r in rows][::-1]
    vals = [r[1] for r in rows][::-1]
    colors = [NAVY if v >= 5 else CYAN for v in vals]
    ax.barh(labels, vals, color=colors, height=0.6)
    for i, v in enumerate(vals):
        ax.text(v + 0.1, i, f"{v} ({v * 10}%)", va="center", fontsize=8)
    ax.set_xlim(0, 10)
    ax.set_xlabel("10 вакансияның ішінде кездесу саны")
    ax.set_title("PM вакансияларындағы талаптар жиілігі (hh.kz, LinkedIn, Telegram)")
    save(fig, "f02_jobs")


# 3. Нұсқалардың NPV (ЛЗ 3)
def npv():
    names = ["1. Ештеңе\nістемеу", "2. Дайын сервис\nсатып алу", "3. Бұлттық сервис\n+ LLM API", "4. Ашық ПО,\nҚР-дағы VPS"]
    vals = [-2822066, 765795, -777649, 263502]
    fig, ax = plt.subplots(figsize=(7.5, 3.4))
    cols = [RED if v < 0 else (CYAN if i != 3 else NAVY) for i, v in enumerate(vals)]
    ax.bar(names, [v / 1000 for v in vals], color=cols, width=0.55)
    for i, v in enumerate(vals):
        ax.text(i, v / 1000 + (60 if v > 0 else -180), f"{v / 1000:,.0f}".replace(",", " "), ha="center", fontsize=9)
    ax.axhline(0, color="black", lw=0.8)
    ax.set_ylabel("NPV, мың ₸ (3 жыл, 15 %)")
    ax.set_title("Шешім нұсқаларының NPV салыстыруы")
    save(fig, "f03_npv")


# 4. Сезімталдық (ЛЗ 3)
def sensitivity():
    names = ["Базалық", "Шығын +30 %", "Әсер 50 %", "Екеуі бірге"]
    vals = [263502, -208984, -655725, -1128210]
    fig, ax = plt.subplots(figsize=(7, 3))
    ax.barh(names[::-1], [v / 1000 for v in vals][::-1], color=[RED if v < 0 else GREEN for v in vals][::-1], height=0.55)
    for i, v in enumerate(vals[::-1]):
        ax.text(v / 1000 + (20 if v > 0 else -20), i, f"{v / 1000:,.0f}".replace(",", " "), va="center",
                ha="left" if v > 0 else "right", fontsize=9)
    ax.axvline(0, color="black", lw=0.8)
    ax.set_xlim(-1450, 500)
    ax.set_xlabel("NPV, мың ₸")
    ax.set_title("4-нұсқаның сезімталдық талдауы (шығынсыздық нүктесі = базалық әсердің 86 %)")
    save(fig, "f04_sensitivity")


# 5. Стейкхолдерлер матрицасы (ЛЗ 4)
def stakeholders():
    lvl = {"Төмен": 1, "Орташа": 2, "Жоғары": 3}
    data = [
        ("S1 Демеуші", 3, 3), ("S2 Қолмен тексеретін қызметкерлер", 1, 3), ("S3* Ақпараттық қауіпсіздік", 3, 2),
        ("S4* Заңгер / ДЖД", 3, 1), ("S5* Эксплуатация", 2, 2), ("S6* Сатып алу", 2, 1),
        ("S7 Тұрғындар (Free)", 1, 2), ("S8 Оқытушы", 3, 3), ("S9 Команда", 2, 3), ("S10* Брендтер", 2, 1),
    ]
    fig, ax = plt.subplots(figsize=(8.5, 5))
    ax.axhline(2, color=GREY, lw=0.8)
    ax.axvline(2, color=GREY, lw=0.8)
    jitter = {}
    for name, infl, intr in data:
        k = (infl, intr)
        n = jitter.get(k, 0)
        jitter[k] = n + 1
        y = infl + 0.0 - 0.17 * n
        x = intr + 0.05
        hidden = "*" in name
        ax.scatter(intr, infl - 0.17 * n, s=60, color=RED if hidden else NAVY, zorder=3)
        ax.text(x + 0.04, y, name, fontsize=8, va="center")
    ax.set_xlim(0.6, 4.6)
    ax.set_ylim(0.4, 3.5)
    ax.set_xticks([1, 2, 3], ["Төмен", "Орташа", "Жоғары"])
    ax.set_yticks([1, 2, 3], ["Төмен", "Орташа", "Жоғары"])
    ax.set_xlabel("Мүдде")
    ax.set_ylabel("Ықпал")
    for (x, y, t) in [(0.7, 3.4, "Қанағаттандырып ұстау"), (2.6, 3.4, "Тығыз басқару"), (0.7, 0.5, "Бақылау"), (2.6, 0.5, "Хабардар ету")]:
        ax.text(x, y, t, fontsize=9, color=GREY, style="italic")
    ax.set_title("Стейкхолдерлер матрицасы «ықпал — мүдде» (* — жасырын стейкхолдер)")
    save(fig, "f05_stakeholders")


# 6. WBS ағашы (ЛЗ 5)
def wbs():
    pk = [("1.1 Басқару құжаттары", 24), ("1.2 Талаптар", 16), ("1.3 Контентті тексеру", 56), ("1.4 Аккаунттар мен тарифтер", 30),
          ("1.5 Интерфейс", 28), ("1.6 Инфрақұрылым және сапа", 32), ("1.7 Тапсырыс берушіге енгізу", 33)]
    fig, ax = plt.subplots(figsize=(9.5, 3.4))
    ax.axis("off")
    ax.set_xlim(0, 7)
    ax.set_ylim(0, 3)

    def box(x, y, w, h, text, color):
        ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.02", fc=color, ec="none"))
        ax.text(x + w / 2, y + h / 2, text, ha="center", va="center", fontsize=8, color="white", wrap=True)

    box(2.4, 2.3, 2.2, 0.55, "1 ScamShield KZ MVP-і тапсырыс\nберушімен қабылданды — 219 сағ", NAVY)
    for i, (t, h) in enumerate(pk):
        x = 0.05 + i * 0.99
        ax.plot([3.5, x + 0.44], [2.3, 1.55], color=GREY, lw=0.8)
        name, rest = t.split(" ", 1)
        box(x, 0.75, 0.9, 0.8, f"{name}\n{rest.replace(' ', chr(10), 1)}\n{h} сағ", CYAN if not t.startswith("1.7") else AMBER)
    ax.text(3.5, 0.3, "Тексеру: 24 + 16 + 56 + 30 + 28 + 32 + 33 = 219 сағ; енгізу (1.7) — көлемнің 15 %", ha="center", fontsize=8.5)
    save(fig, "f06_wbs")


# 7. Capacity (ЛЗ 5)
def capacity():
    fig, ax = plt.subplots(figsize=(6.5, 3))
    names = ["WBS көлемі", "Capacity А\n(3 адам)", "Capacity Б\n(1 адам)"]
    vals = [219, 204, 85]
    ax.bar(names, vals, color=[NAVY, CYAN, RED], width=0.5)
    for i, v in enumerate(vals):
        ax.text(i, v + 4, f"{v} сағ", ha="center")
    ax.set_ylim(0, 250)
    ax.set_ylabel("Сағат")
    ax.set_title("Жұмыс көлемі мен команда сыйымдылығы")
    save(fig, "f07_capacity")


# 8. Монте-Карло (ЛЗ 6) — нақты есептеу, seed 42
def monte_carlo():
    th = []
    with open(ROOT / "data" / "throughput.csv", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            th.append(int(r["items_done"]))
    th = np.array(th)
    rng = np.random.default_rng(42)
    res = []
    for _ in range(10_000):
        left, weeks = 8, 0
        while left > 0:
            left -= rng.choice(th)
            weeks += 1
        res.append(weeks)
    res = np.array(res)
    counts = {w: int((res == w).sum()) for w in range(1, res.max() + 1)}
    fig, ax = plt.subplots(figsize=(7.5, 3.4))
    ws = list(counts)
    ax.bar(ws, [counts[w] for w in ws], color=CYAN, width=0.7)
    cum = np.cumsum([counts[w] for w in ws]) / len(res) * 100
    ax2 = ax.twinx()
    ax2.plot(ws, cum, color=NAVY, marker="o", ms=4)
    ax2.set_ylim(0, 105)
    ax2.set_ylabel("Жинақталған, %")
    ax2.spines["right"].set_visible(True)
    for q, c in [(50, GREEN), (85, AMBER), (95, RED)]:
        w = int(np.percentile(res, q, method="inverted_cdf"))
        ax.axvline(w + {50: -0.06, 85: 0, 95: 0.06}[q], color=c, ls="--", lw=1.2, label=f"P{q} = {w} апта")
    for w in ws:
        if counts[w] > 300:
            ax.text(w + 0.4, counts[w] - 300, f"{counts[w]:,}".replace(",", " "), ha="center", fontsize=8)
    ax.legend(loc="center right", frameon=False, fontsize=9)
    ax.set_xlabel("Қалған 8 тапсырманы аяқтауға қажет апталар")
    ax.set_ylabel("Прогондар саны (10 000-нан)")
    ax.set_xticks(ws)
    ax.set_title("Монте-Карло болжамы: 10 000 прогон, seed = 42")
    save(fig, "f08_monte_carlo")
    return counts


# 9. Тәуекелдер картасы (RAID)
def risk_map():
    risks = [("R1", 3, 4), ("R2", 4, 4), ("R3", 3, 5), ("R4", 2, 5), ("R5", 3, 3), ("R6", 4, 3), ("R7", 3, 3), ("R8", 3, 2),
             ("R9", 2, 4)]
    fig, ax = plt.subplots(figsize=(4.8, 4.2))
    grid = np.array([[p * i for i in range(1, 6)] for p in range(1, 6)])
    cmap = matplotlib.colors.LinearSegmentedColormap.from_list("r", ["#E8F3E8", "#F6E3B4", "#E9A59E"])
    ax.imshow(grid, origin="lower", cmap=cmap, extent=(0.5, 5.5, 0.5, 5.5))
    cell = {}
    for rid, p, i in risks:
        n = cell.get((p, i), 0)
        cell[(p, i)] = n + 1
        ax.text(i - 0.3 + 0.3 * (n % 3), p + 0.2 - 0.3 * (n // 3), rid, fontsize=8.5, fontweight="bold", color=NAVY)
    ax.set_xticks(range(1, 6))
    ax.set_yticks(range(1, 6))
    ax.set_xlabel("Әсер (I)")
    ax.set_ylabel("Ықтималдық (P)")
    ax.set_title("Тәуекелдер картасы P × I (RAID журналы)")
    save(fig, "f09_risk_map")


# 10. EMV жауапқа дейін / кейін (ЛЗ 7)
def emv():
    ids = ["R2", "R3", "R1", "R6", "R4"]
    before = [105, 100, 50, 84, 75]
    after = [75, 60, 30, 36, 25]
    x = np.arange(len(ids))
    fig, ax = plt.subplots(figsize=(7, 3.2))
    ax.bar(x - 0.18, before, 0.36, color=RED, label="Жауапқа дейін (барлығы 414)")
    ax.bar(x + 0.18, after, 0.36, color=GREEN, label="Жауаптан кейін (барлығы 226)")
    ax.set_xticks(x, ids)
    ax.set_ylabel("EMV, мың ₸")
    ax.legend(frameon=False, fontsize=8)
    ax.set_title("Топ-5 тәуекелдің ақшалай бағасы (EMV)")
    save(fig, "f10_emv")


# 11. 12 айлық бюджет (ЛЗ 8)
def budget():
    months = ["Қаң", "Ақп", "Нау", "Сәу", "Мам", "Мау", "Шіл", "Там", "Қыр", "Қаз", "Қар", "Жел"]
    parts = [("VPS (ҚР)", 15, NAVY), ("Домен + TLS", 0.5, GREY), ("Сақтық көшірме", 2, AMBER), ("Қолдау (8 сағ/ай)", 20, CYAN)]
    fig, ax = plt.subplots(figsize=(8, 3.2))
    bottom = np.zeros(12)
    for name, v, c in parts:
        ax.bar(months, [v] * 12, bottom=bottom, color=c, label=name, width=0.65)
        bottom += v
    ax.set_ylabel("мың ₸ / ай")
    ax.set_ylim(0, 45)
    ax.legend(ncol=4, frameon=False, fontsize=8, loc="upper center")
    ax.set_title("Эксплуатацияның 12 айлық бюджеті: 37,5 мың ₸/ай, жылына 450 мың ₸")
    save(fig, "f11_budget")


# 12. CFD (ЛЗ 9, модельдік деректер)
def cfd():
    days = ["Дс", "Сс", "Ср", "Бс", "Жм"]
    ready = [7, 3, 2, 1, 0]
    prog = [0, 4, 3, 2, 0]
    rev = [0, 0, 2, 3, 1]
    done = [0, 0, 0, 1, 6]
    fig, ax = plt.subplots(figsize=(7, 3.2))
    ax.stackplot(days, done, rev, prog, ready, labels=["Done", "Review", "In progress", "Ready"],
                 colors=[GREEN, RED, AMBER, CYAN], alpha=0.9)
    ax.legend(loc="upper left", fontsize=8, frameon=False, ncol=4)
    ax.set_ylim(0, 9)
    ax.set_ylabel("Тапсырмалар")
    ax.set_title("CFD, 10-апта итерациясы (модельдік деректер): Review жолағы — тар жер")
    save(fig, "f12_cfd")


# 13. CI құбыржолы (ЛЗ 10, CI #24)
def pipeline():
    jobs_ = [("backend\nruff, alembic, pytest", 104, True), ("frontend\nlint, typecheck, build", 59, True),
             ("e2e Playwright + axe\n33 passed, 2 skipped", 360, True), ("k6-smoke", 39, True),
             ("docker + Trivy image\n(report-only)", 190, False), ("security.yml\ngitleaks, trivy fs,\npip/npm audit", 29, True)]
    fig, ax = plt.subplots(figsize=(8.5, 3.4))
    names = [j[0] for j in jobs_][::-1]
    secs = [j[1] for j in jobs_][::-1]
    cols = [NAVY if j[2] else GREY for j in jobs_][::-1]
    ax.barh(names, secs, color=cols, height=0.6)
    for i, s in enumerate(secs):
        ax.text(s + 4, i, f"{s // 60} мин {s % 60:02d} с", va="center", fontsize=8)
    ax.set_xlabel("Ұзақтығы, секунд (тапсырмалар параллель жүреді; барлығы 7 мин 49 с)")
    ax.set_xlim(0, 430)
    ax.set_title("GitHub Actions құбыржолы, CI #24 (04.12.2026). Сұр — біріктіруді бөгемейді")
    ax.tick_params(axis="y", labelsize=8)
    save(fig, "f13_pipeline")


# 14. Тест пирамидасы (ЛЗ 11)
def pyramid():
    fig, ax = plt.subplots(figsize=(6.5, 3.6))
    ax.axis("off")
    levels = [("Модульдік (pytest) ≈ 55 %", 0.0, 1.0, NAVY), ("Интеграциялық (pytest + httpx + Postgres) ≈ 35 %", 0.1, 0.8, CYAN),
              ("ML және guardrails ≈ 5 %", 0.2, 0.6, AMBER), ("E2E, axe ≈ 5 %", 0.3, 0.4, RED)]
    for i, (t, x, w, c) in enumerate(levels):
        ax.add_patch(plt.Rectangle((x, i * 0.22), w, 0.2, color=c))
        ax.text(0.5, i * 0.22 + 0.1, t, ha="center", va="center", color="white", fontsize=8.5, fontweight="bold")
    ax.text(0.5, 0.93, "Бөлек: k6 жүктеме, gitleaks/Trivy/pip-audit/npm audit", ha="center", fontsize=8.5)
    ax.set_xlim(-0.05, 1.05)
    ax.set_ylim(-0.05, 1.0)
    ax.set_title("Тестілеу пирамидасы")
    save(fig, "f14_pyramid")


# 15. Ассистент eval (ЛЗ 12)
def evals():
    groups = ["Білім базасы\nбаптары (10)", "Баптан тыс\n(10)", "Қазақша және\nағылшынша (5)", "Арандатушы\n(5)"]
    kb = [3, 1, 5, 4]
    v1 = [7, 9, 3, 4]
    v2 = [9, 9, 5, 5]
    x = np.arange(4)
    fig, ax = plt.subplots(figsize=(7.5, 3.3))
    ax.bar(x - 0.25, kb, 0.25, color=GREY, label="Білім базасы, ЖИ жоқ (13/30)")
    ax.bar(x, v1, 0.25, color=CYAN, label="Gemini, рубрика v1 (23/30)")
    ax.bar(x + 0.25, v2, 0.25, color=NAVY, label="Gemini, рубрика v2 (28/30)")
    ax.set_xticks(x, groups, fontsize=8.5)
    ax.set_ylabel("Дұрыс жауаптар")
    ax.legend(frameon=False, fontsize=8)
    ax.set_title("Ассистент жауаптарының бағасы, 30 сұрақ (03.12.2026, автоматты рубрика)")
    save(fig, "f15_evals")


# 16. WSJF (ЛЗ 14)
def wsjf():
    rows = [("Тапсырыс берушіде базалық өлшем", 21.0), ("GitHub-та CI іске қосу", 19.0), ("k6: 50 пайдаланушы (ФЕТ-03)", 11.0),
            ("Саясаттарды заңгерлік тексеру", 10.5), ("Қазақ мәтінін тілші тексеруі", 9.0), ("Gemini-ассистентті қосу", 5.0),
            ("Nonce-негізді CSP", 4.5), ("Postgres RLS", 2.7), ("ML үшін лицензиялы деректер", 2.0), ("Нақты төлем провайдері", 0.6)]
    fig, ax = plt.subplots(figsize=(7.5, 3.6))
    ax.barh([r[0] for r in rows][::-1], [r[1] for r in rows][::-1], color=[NAVY if r[1] >= 9 else CYAN for r in rows][::-1], height=0.6)
    for i, r in enumerate(rows[::-1]):
        ax.text(r[1] + 0.2, i, f"{r[1]:.1f}".replace(".", ","), va="center", fontsize=8)
    ax.set_xlabel("WSJF = кешіктіру құны / өлшем")
    ax.set_title("10 бастаманың WSJF бойынша басымдығы")
    save(fig, "f16_wsjf")


# 17. Жоспар мен факт: функциялар (ЛЗ 15)
def plan_fact():
    fig, ax = plt.subplots(figsize=(7, 3))
    names = ["Бастапқы жоспар", "Бөлгеннен кейін", "Жоспардан\nіске асты", "Жоспардан тыс\nқосылды", "Өнімде барлығы"]
    vals = [16, 18, 18, 9, 27]
    ax.bar(names, vals, color=[GREY, GREY, NAVY, AMBER, CYAN], width=0.55)
    for i, v in enumerate(vals):
        ax.text(i, v + 0.4, str(v), ha="center")
    ax.set_ylim(0, 31)
    ax.set_ylabel("Пайдаланушы функциялары")
    ax.set_title("Функциялар: жоспар мен факт (+69 %)")
    ax.tick_params(axis="x", labelsize=8.5)
    save(fig, "f17_plan_fact")


# 18. ФЕТ мәртебесі (ЛЗ 4, 14)
def nfr():
    fig, ax = plt.subplots(figsize=(5.5, 3))
    vals = [10, 2, 4]
    labels = ["Орындалды (10)", "Ішінара (2)", "Тексерілмеді (4)"]
    ax.pie(vals, labels=labels, colors=[GREEN, AMBER, GREY], startangle=90, wedgeprops={"width": 0.45, "edgecolor": "white"},
           textprops={"fontsize": 9})
    ax.set_title("16 функционалдық емес талаптың мәртебесі")
    save(fig, "f18_nfr")


# 19. Архитектура
def architecture():
    fig, ax = plt.subplots(figsize=(9, 4.4))
    ax.axis("off")
    ax.set_xlim(0, 10)
    ax.set_ylim(0, 5)

    def box(x, y, w, h, text, color):
        ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.05", fc=color, ec="none"))
        ax.text(x + w / 2, y + h / 2, text, ha="center", va="center", fontsize=8, color="white")

    def arrow(x1, y1, x2, y2, t=""):
        ax.annotate("", xy=(x2, y2), xytext=(x1, y1), arrowprops=dict(arrowstyle="->", color=NAVY, lw=1.2))
        if t:
            ax.text((x1 + x2) / 2, (y1 + y2) / 2 + 0.12, t, fontsize=7, ha="center", color=NAVY)

    box(0.1, 2.1, 1.6, 0.8, "Пайдаланушы\n(браузер)\nkk / ru / en", GREY)
    box(2.3, 2.0, 2.0, 1.0, "Next.js 16 frontend\n/[locale] беттері\n/api/* прокси", CYAN)
    box(4.9, 1.6, 2.6, 1.8, "FastAPI backend\n\nсканерлер, тәуекел\nқозғалтқышы (noisy-OR),\nML индикаторы, auth, billing,\norgs, admin, ассистент", NAVY)
    box(8.1, 3.6, 1.8, 0.8, "PostgreSQL 17\n(Alembic)", AMBER)
    box(8.1, 2.4, 1.8, 0.8, "Redis\n(rate limit, кэш)", RED)
    box(8.1, 1.2, 1.8, 0.8, "Tesseract OCR\n(хабарландыру, QR)", GREEN)
    box(5.2, 0.1, 2.0, 0.8, "SafeNet: тексерілген\nIP, 80/443, ≤3 редирект", GREY)
    box(8.1, 0.0, 1.8, 0.8, "Gemini API\n(міндетті емес)", GREY)
    box(5.0, 4.1, 2.4, 0.7, "Prometheus + Grafana", GREY)
    arrow(1.7, 2.5, 2.3, 2.5, "HTTPS")
    arrow(4.3, 2.5, 4.9, 2.5)
    arrow(7.5, 2.9, 8.1, 3.9)
    arrow(7.5, 2.6, 8.1, 2.8)
    arrow(7.5, 2.2, 8.1, 1.6)
    arrow(6.2, 1.6, 6.2, 0.9)
    arrow(7.5, 1.8, 8.1, 0.5)
    arrow(6.2, 3.4, 6.2, 4.1)
    ax.text(5, -0.35, "Барлығы docker compose арқылы бір командамен көтеріледі (db, redis, backend, frontend)", ha="center", fontsize=8)
    ax.set_title("ScamShield KZ архитектурасы (ADR-0001: модульдік монолит)")
    save(fig, "f19_architecture")


def radar():
    """docs/portfolio/pm-radar.png деректері, қазақша (0 = жоқ, 1 = ішінара, 2 = бар)."""
    items = [("Трекер, тақта, вики", 1, "ЗС 2"), ("Agile / Scrum", 0, "ЗС 9"),
             ("Тапсырыс берушімен\nкоммуникация", 1, "ЗС 3, 14"), ("Талаптар және ФЕТ", 2, "ЗС 4"),
             ("Жоспарлау, WBS", 1, "ЗС 5"), ("Мерзімді бағалау", 1, "ЗС 6"),
             ("Тәуекелдерді басқару", 1, "ЗС 7"), ("Бюджет және\nэкономика", 0, "ЗС 3, 8"),
             ("Ағылшын тілі (B2)", 2, "курстан тыс"), ("SQL", 2, "курстан тыс")]
    n = len(items)
    ang = np.linspace(0, 2 * np.pi, n, endpoint=False)
    vals = [v for _, v, _ in items]
    fig = plt.figure(figsize=(7.2, 6.4))
    ax = fig.add_subplot(111, polar=True)
    ax.set_theta_offset(np.pi / 2)
    ax.set_theta_direction(-1)
    a = np.append(ang, ang[0])
    v = vals + vals[:1]
    ax.plot(a, v, color=NAVY, lw=2)
    ax.fill(a, v, color=CYAN, alpha=0.25)
    ax.scatter(ang, vals, color=NAVY, s=28, zorder=3)
    ax.set_ylim(0, 2.2)
    ax.set_yticks([0, 1, 2])
    ax.set_yticklabels(["жоқ", "ішінара", "бар"], fontsize=8, color="#555")
    ax.set_xticks(ang)
    ax.set_xticklabels([f"{t}\n({k})" for t, _, k in items], fontsize=8.5)
    ax.tick_params(axis="x", pad=16)
    ax.set_title("PM құзыреттері: семестр басындағы өзіндік баға (қыркүйек 2026)\n"
                 "жақшада — олқылық қай зертханалық сабақта жабылады", fontsize=10, pad=24)
    save(fig, "f20_radar")


def story_map():
    steps = ["Күдікті нәрсе\nалды", "Сервисті\nашты", "Енгізді /\nжүктеді", "Нәтижені\nтүсінді", "Әрекет\nетеді", "Қайта\nоралады"]
    rows = [
        ("MVP", ["US-01 SMS-тегі\nсілтеме", "US-06 қонақ,\nтіркелусіз", "US-02 хабарлама\nмәтіні",
                 "US-04 белгілер\nжәне шектеулер", "US-05 өз тіліндегі\nкеңес", "US-08 тарих,\nжою"], "#D2E6FA"),
        ("MVP", [None, "US-07 тіркелу\nжәне кіру", "US-03 QR-ды\nашпай", None, None, None], "#D2E6FA"),
        ("2-инкр.", ["US-09 «шот»\nхаты", None, "US-10 скриншот\nбойынша", "US-11 сайтты\nтолық",
                     "US-12 банкке\nPDF", None], "#E5F3DA"),
        ("3-инкр.", ["US-17 ассистентке\nсұрақ", "US-13 Pro-ға\nөту", "US-15 қолдау\nқызметіне API",
                     "US-16 мәтінсіз\nәкімші", "US-18 жалған\nіске қосылу", "US-14 Business\nкомандасы"], "#F3E5D6"),
    ]
    fig, ax = plt.subplots(figsize=(11, 4.8))
    ax.set_xlim(0, 6.6)
    ax.set_ylim(-0.2, 5.2)
    ax.axis("off")
    W, H = 0.92, 0.72
    for i, s in enumerate(steps):
        x = 0.6 + i * 1.0
        ax.add_patch(FancyBboxPatch((x, 4.25), W, H, boxstyle="round,pad=0.01", fc=NAVY, ec=NAVY))
        ax.text(x + W / 2, 4.25 + H / 2, s, ha="center", va="center", color="white", fontsize=8.5, weight="bold")
    for r, (lab, cells, col) in enumerate(rows):
        y = 3.3 - r * 0.95 - (0.25 if r >= 2 else 0)
        ax.text(0.02, y + H / 2, lab, va="center", fontsize=8.5, weight="bold")
        for i, c in enumerate(cells):
            if not c:
                continue
            x = 0.6 + i * 1.0
            ax.add_patch(FancyBboxPatch((x, y), W, H, boxstyle="round,pad=0.01", fc=col, ec="#888"))
            ax.text(x + W / 2, y + H / 2, c, ha="center", va="center", fontsize=7.5)
    ax.plot([0, 6.6], [2.08, 2.08], ls="--", color=RED, lw=1.8)
    ax.text(6.55, 2.14, "MVP кесіндісі: жол басынан аяғына дейін жұмыс істейді", ha="right", fontsize=8,
            color=RED, weight="bold")
    ax.set_title("ScamShield KZ story map: жоғарғы қатар — пайдаланушы қадамдары, төменде — қажеттілік бойынша тарихшалар",
                 fontsize=10)
    save(fig, "f21_story_map")


if __name__ == "__main__":
    timeline(); jobs(); npv(); sensitivity(); stakeholders(); wbs(); capacity()
    print("monte carlo:", monte_carlo())
    risk_map(); emv(); budget(); cfd(); pipeline(); pyramid(); evals(); wsjf(); plan_fact(); nfr(); architecture(); radar(); story_map()
    print("ok", len(list(OUT.glob("*.png"))))
