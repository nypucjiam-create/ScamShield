"""PDF rendering (ReportLab) with a Unicode TTF so Kazakh/Russian glyphs (ә ғ қ ң ө ұ ү һ і) render correctly."""

from __future__ import annotations

import io
import os
from functools import lru_cache
from pathlib import Path
from typing import Any
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.pdfmetrics import registerFontFamily
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from app.core.timeutil import now_utc
from app.reports.ui_labels import UI

FONT = "SSans"
FONT_BOLD = "SSans-Bold"
_CANDIDATES = [
    ("C:/Windows/Fonts/DejaVuSans.ttf", "C:/Windows/Fonts/DejaVuSans-Bold.ttf"),
    (
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    ),
    ("/usr/share/fonts/TTF/DejaVuSans.ttf", "/usr/share/fonts/TTF/DejaVuSans-Bold.ttf"),
    ("C:/Windows/Fonts/arial.ttf", "C:/Windows/Fonts/arialbd.ttf"),
]

NAVY = "#16213d"
ACCENT = "#2846c8"
GOLD = "#e9c48a"
INK = "#1b2438"
MUTED = "#5b6578"
LINE = "#d9dee8"
TINT = "#f3f5fa"

# "Low" is a quiet slate, not a green: a low score is not proof of safety.
RISK_COLORS = {
    "low": "#4b5f78",
    "moderate": "#a16207",
    "suspicious": "#c2410c",
    "high": "#dc2626",
    "critical": "#7f1d1d",
}

L = {
    "title": {
        "en": "ScamShield KZ - check report",
        "ru": "ScamShield KZ - отчёт о проверке",
        "kk": "ScamShield KZ - тексеру есебі",
    },
    "org_title": {
        "en": "ScamShield KZ - organization summary",
        "ru": "ScamShield KZ - сводка организации",
        "kk": "ScamShield KZ - ұйым бойынша жиынтық",
    },
    "type": {"en": "Check type", "ru": "Тип проверки", "kk": "Тексеру түрі"},
    "date": {"en": "Date", "ru": "Дата", "kk": "Күні"},
    "input": {
        "en": "Submitted content (redacted)",
        "ru": "Проверенный контент (обезличен)",
        "kk": "Тексерілген мазмұн (жасырылған)",
    },
    "score": {"en": "Risk score", "ru": "Оценка риска", "kk": "Тәуекел бағасы"},
    "category": {"en": "Category", "ru": "Категория", "kk": "Санат"},
    "coverage": {"en": "Evidence coverage", "ru": "Полнота проверки", "kk": "Тексеру толықтығы"},
    "summary": {"en": "Summary", "ru": "Итог", "kk": "Қорытынды"},
    "indicators": {"en": "Indicators", "ru": "Признаки", "kk": "Белгілер"},
    "source": {"en": "Source", "ru": "Источник", "kk": "Дереккөз"},
    "limitations": {"en": "Limitations", "ru": "Ограничения", "kk": "Шектеулер"},
    "recommendations": {"en": "Recommendations", "ru": "Рекомендации", "kk": "Ұсыныстар"},
    "none": {
        "en": "No indicators were triggered.",
        "ru": "Признаки не обнаружены.",
        "kk": "Белгілер анықталмады.",
    },
    "disclaimer": {
        "en": "This report reflects automated checks performed at the time shown. It is not a guarantee that "
        "content is safe or unsafe, and it is not legal or financial advice. ScamShield KZ is not affiliated "
        "with the brands mentioned.",
        "ru": "Отчёт отражает автоматические проверки на указанный момент. Он не гарантирует безопасность или "
        "опасность контента и не является юридической или финансовой консультацией. ScamShield KZ не "
        "аффилирован с упомянутыми брендами.",
        "kk": "Есеп көрсетілген уақыттағы автоматты тексерулерді көрсетеді. Ол мазмұнның қауіпсіз немесе қауіпті "
        "екеніне кепілдік емес және заңдық не қаржылық кеңес емес. ScamShield KZ аталған брендтермен "
        "байланысты емес.",
    },
    "period": {"en": "Period, days", "ru": "Период, дней", "kk": "Кезең, күн"},
    "total": {"en": "Total checks", "ru": "Всего проверок", "kk": "Барлық тексеру"},
    "high_risk": {"en": "High / critical", "ru": "Высокий / критический", "kk": "Жоғары / сыни"},
    "by_type": {"en": "By check type", "ru": "По типам проверок", "kk": "Тексеру түрлері бойынша"},
    "by_category": {"en": "By risk category", "ru": "По категориям риска", "kk": "Тәуекел санаттары бойынша"},
    "top": {"en": "Most frequent indicators", "ru": "Частые признаки", "kk": "Жиі белгілер"},
    "org": {"en": "Organization", "ru": "Организация", "kk": "Ұйым"},
    "of100": {"en": "out of 100", "ru": "из 100", "kk": "100-ден"},
    "checks_done": {
        "en": "{c} of {p} checks completed",
        "ru": "выполнено проверок: {c} из {p}",
        "kk": "орындалған тексерулер: {c} / {p}",
    },
    "what_to_do": {"en": "What to do", "ru": "Что делать", "kk": "Не істеу керек"},
    "found": {"en": "What we found", "ru": "Что мы нашли", "kk": "Не таптық"},
    "lowers": {"en": "What lowers the score", "ru": "Что снижает балл", "kk": "Балды төмендететін белгілер"},
    "for_info": {"en": "For your information", "ru": "Для сведения", "kk": "Мәлімет үшін"},
    "points": {"en": "points", "ru": "балл.", "kk": "ұпай"},
    "page_facts": {"en": "What the page showed", "ru": "Что увидели на странице", "kk": "Бетте не көрдік"},
    "opened": {"en": "Opened", "ru": "Открылась", "kk": "Ашылған бет"},
    "status": {"en": "Server response", "ru": "Ответ сервера", "kk": "Сервер жауабы"},
    "page_title": {"en": "Title", "ru": "Заголовок", "kk": "Тақырып"},
    "redirects": {"en": "Redirects", "ru": "Перенаправлений", "kk": "Қайта бағыттаулар"},
    "asks": {"en": "Asks for", "ru": "Просит ввести", "kk": "Енгізуді сұрайды"},
    "asks_none": {
        "en": "No password, card or code fields",
        "ru": "Полей для пароля, карты и кодов нет",
        "kk": "Құпиясөз, карта немесе код өрістері жоқ",
    },
    "forms": {"en": "Forms on the page", "ru": "Форм на странице", "kk": "Беттегі формалар"},
    "domain_age": {"en": "Domain age", "ru": "Возраст домена", "kk": "Домен жасы"},
    "days": {"en": "{n} days", "ru": "{n} дн.", "kk": "{n} күн"},
    "tls": {"en": "TLS certificate", "ru": "Сертификат TLS", "kk": "TLS сертификаты"},
    "tls_ok": {"en": "valid", "ru": "действителен", "kk": "жарамды"},
    "tls_bad": {"en": "not valid", "ru": "недействителен", "kk": "жарамсыз"},
    "leads_to": {"en": "Leads to", "ru": "Ведёт на", "kk": "Апаратын жері"},
    "checks": {"en": "Checks performed", "ru": "Выполненные проверки", "kk": "Орындалған тексерулер"},
    "page": {"en": "Page {n}", "ru": "Стр. {n}", "kk": "{n}-бет"},
    "report": {"en": "Check report", "ru": "Отчёт о проверке", "kk": "Тексеру есебі"},
    "org_report": {"en": "Organization summary", "ru": "Сводка организации", "kk": "Ұйым жиынтығы"},
    "not_guarantee": {
        "en": "An automated risk assessment, not a guarantee of safety.",
        "ru": "Автоматическая оценка риска, а не гарантия безопасности.",
        "kk": "Автоматты тәуекел бағасы, қауіпсіздік кепілдігі емес.",
    },
    "generated": {"en": "Generated", "ru": "Сформирован", "kk": "Жасалған"},
    "share": {"en": "Share of checks", "ru": "Доля проверок", "kk": "Тексерулер үлесі"},
    "avg": {"en": "Average score", "ru": "Средний балл", "kk": "Орташа балл"},
}

FIELDS = {
    "password": {"en": "password", "ru": "пароль", "kk": "құпиясөз"},
    "card": {"en": "card details", "ru": "данные карты", "kk": "карта деректері"},
    "otp": {"en": "SMS code", "ru": "код из SMS", "kk": "SMS коды"},
    "iin": {"en": "IIN", "ru": "ИИН", "kk": "ЖСН"},
    "seed": {
        "en": "wallet recovery phrase",
        "ru": "фраза восстановления кошелька",
        "kk": "әмиянды қалпына келтіру фразасы",
    },
}


def _t(key: str, loc: str) -> str:
    return L[key].get(loc) or L[key]["en"]


@lru_cache(maxsize=1)
def register_fonts() -> str:
    """Register a Unicode font; returns the regular font path. Raises RuntimeError if none is available."""
    env = os.environ.get("PDF_FONT_PATH")
    cands = ([(env, os.environ.get("PDF_FONT_BOLD_PATH", env))] if env else []) + _CANDIDATES
    for reg, bold in cands:
        if reg and Path(reg).is_file():
            pdfmetrics.registerFont(TTFont(FONT, reg))
            pdfmetrics.registerFont(TTFont(FONT_BOLD, bold if bold and Path(bold).is_file() else reg))
            # Lets <b> inside a paragraph switch to the bold face.
            registerFontFamily(FONT, normal=FONT, bold=FONT_BOLD, italic=FONT, boldItalic=FONT_BOLD)
            return reg
    raise RuntimeError(
        "No Unicode TTF font found for PDF reports. Install fonts-dejavu-core or set PDF_FONT_PATH."
    )


def _ui(group: str, key: str, loc: str) -> str:
    return UI.get(loc, UI["en"]).get(group, {}).get(key) or UI["en"].get(group, {}).get(key) or key


def _styles() -> dict[str, ParagraphStyle]:
    register_fonts()
    ink = colors.HexColor(INK)
    muted = colors.HexColor(MUTED)
    return {
        "h2": ParagraphStyle(
            "h2", fontName=FONT_BOLD, fontSize=11.5, leading=15, textColor=ink, spaceBefore=14, spaceAfter=6
        ),
        "p": ParagraphStyle("p", fontName=FONT, fontSize=9.5, leading=13.5, textColor=ink),
        "li": ParagraphStyle(
            "li",
            fontName=FONT,
            fontSize=9.5,
            leading=13.5,
            textColor=ink,
            leftIndent=11,
            bulletIndent=0,
            spaceAfter=2,
        ),
        "lead": ParagraphStyle("lead", fontName=FONT, fontSize=10.5, leading=15, textColor=ink),
        "small": ParagraphStyle("small", fontName=FONT, fontSize=8, leading=10.5, textColor=muted),
        "label": ParagraphStyle("label", fontName=FONT, fontSize=8.5, leading=11, textColor=muted),
        "cell": ParagraphStyle("cell", fontName=FONT, fontSize=9, leading=12, textColor=ink),
        "cellb": ParagraphStyle("cellb", fontName=FONT_BOLD, fontSize=9, leading=12, textColor=ink),
        "num": ParagraphStyle("num", fontName=FONT_BOLD, fontSize=34, leading=36, alignment=1),
        "numcap": ParagraphStyle(
            "numcap", fontName=FONT, fontSize=8.5, leading=10, alignment=1, textColor=muted
        ),
        "verdict": ParagraphStyle("verdict", fontName=FONT_BOLD, fontSize=13, leading=17, textColor=ink),
        "tag": ParagraphStyle("tag", fontName=FONT_BOLD, fontSize=9, leading=12),
        "stat": ParagraphStyle("stat", fontName=FONT_BOLD, fontSize=20, leading=23, textColor=ink),
    }


def _p(text: Any, style: ParagraphStyle) -> Paragraph:
    return Paragraph(escape(str(text)).replace("\n", "<br/>"), style)


W = A4[0] - 32 * mm  # text width


def _rows(
    rows: list[list[Any]], widths: list[float], st: dict[str, ParagraphStyle], header: bool = False
) -> Table:
    """A quiet table: hairline rules between rows, an optional tinted header."""
    data = []
    for n, r in enumerate(rows):
        cell = st["cellb"] if header and n == 0 else st["cell"]
        data.append([c if isinstance(c, (Paragraph, Table)) else _p(c, cell) for c in r])
    t = Table(data, colWidths=widths, repeatRows=1 if header else 0)
    style: list[Any] = [
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 6),
        ("RIGHTPADDING", (0, 0), (-1, -1), 6),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
        ("LINEBELOW", (0, 0), (-1, -2), 0.4, colors.HexColor(LINE)),
    ]
    if header:
        style.append(("BACKGROUND", (0, 0), (-1, 0), colors.HexColor(TINT)))
    t.setStyle(TableStyle(style))
    return t


def _keyvals(rows: list[tuple[str, Any]], st: dict[str, ParagraphStyle]) -> Table:
    return _rows([[_p(k, st["label"]), v] for k, v in rows], [46 * mm, W - 46 * mm], st)


def _bullets(items: list[str], st: dict[str, ParagraphStyle]) -> list[Any]:
    return [Paragraph(escape(x), st["li"], bulletText="•") for x in items]


def _build(story: list[Any], title: str, subtitle: str, loc: str) -> bytes:
    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=A4,
        leftMargin=16 * mm,
        rightMargin=16 * mm,
        topMargin=34 * mm,
        bottomMargin=20 * mm,
        title=title,
        author="ScamShield KZ",
    )
    pw, ph = A4

    def frame(c: Any, d: Any) -> None:
        c.saveState()
        # Header band: brand on the left, what this document is on the right.
        c.setFillColor(colors.HexColor(NAVY))
        c.rect(0, ph - 24 * mm, pw, 24 * mm, stroke=0, fill=1)
        c.setFillColor(colors.HexColor(GOLD))
        c.rect(0, ph - 24 * mm, pw, 0.9 * mm, stroke=0, fill=1)
        c.setFillColor(colors.white)
        c.setFont(FONT_BOLD, 14)
        c.drawString(16 * mm, ph - 13 * mm, "ScamShield KZ")
        c.setFont(FONT, 8.5)
        c.setFillColor(colors.HexColor("#c9d1e6"))
        c.drawString(16 * mm, ph - 18.5 * mm, subtitle)
        c.setFillColor(colors.white)
        c.setFont(FONT_BOLD, 10.5)
        c.drawRightString(pw - 16 * mm, ph - 13 * mm, title)
        # Footer: the standing reminder and the page number.
        c.setStrokeColor(colors.HexColor(LINE))
        c.setLineWidth(0.4)
        c.line(16 * mm, 13 * mm, pw - 16 * mm, 13 * mm)
        c.setFillColor(colors.HexColor(MUTED))
        c.setFont(FONT, 7.5)
        c.drawString(16 * mm, 9 * mm, _t("not_guarantee", loc))
        c.drawRightString(pw - 16 * mm, 9 * mm, _t("page", loc).format(n=d.page))
        c.restoreState()

    doc.build(story, onFirstPage=frame, onLaterPages=frame)
    return buf.getvalue()


def _verdict(
    score: Any, cat: str, coverage: str, checks: dict[str, Any], loc: str, st: dict[str, ParagraphStyle]
) -> Table:
    col = RISK_COLORS.get(cat, INK)
    num = Paragraph(f'<font color="{col}">{escape(str(score))}</font>', st["num"])
    cap = _p(_t("of100", loc), st["numcap"])
    tag = Paragraph(f'<font color="{col}">{escape(_ui("category", cat, loc))}</font>', st["tag"])
    done = _t("checks_done", loc).format(c=checks.get("completed", 0), p=checks.get("planned", 0))
    cov = f"{_t('coverage', loc)}: {_ui('coverage', coverage, loc).lower()} · {done}" if coverage else done
    text = [
        tag,
        Spacer(1, 2),
        _p(_ui("verdict", cat, loc), st["verdict"]),
        Spacer(1, 5),
        _p(cov, st["label"]),
    ]
    t = Table([[[num, cap], text]], colWidths=[36 * mm, W - 36 * mm])
    t.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor(TINT)),
                ("LINEBEFORE", (0, 0), (0, 0), 3, colors.HexColor(col)),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("TOPPADDING", (0, 0), (-1, -1), 10),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 10),
                ("LEFTPADDING", (0, 0), (-1, -1), 10),
                ("RIGHTPADDING", (0, 0), (-1, -1), 10),
            ]
        )
    )
    return t


def _page_facts(art: dict[str, Any], loc: str, st: dict[str, ParagraphStyle]) -> list[tuple[str, Any]]:
    http = art.get("http") or {}
    page = art.get("page") or {}
    tls = art.get("tls") or {}
    rows: list[tuple[str, Any]] = []
    if http.get("final_url"):
        red = http.get("redirects") or 0
        extra = f"  ({_t('redirects', loc)}: {red})" if red else ""
        rows.append((_t("opened", loc), f"{http['final_url']}{extra}"))
    if http.get("status"):
        rows.append((_t("status", loc), http["status"]))
    if page.get("title"):
        rows.append((_t("page_title", loc), page["title"]))
    if page:
        asks = [FIELDS.get(a, {}).get(loc) or a for a in page.get("asks") or []]
        if asks:
            warn = Paragraph(
                f'<font color="{RISK_COLORS["high"]}"><b>{escape(", ".join(asks))}</b></font>', st["cell"]
            )
            rows.append((_t("asks", loc), warn))
        else:
            rows.append((_t("asks", loc), _t("asks_none", loc)))
        rows.append((_t("forms", loc), page.get("forms", 0)))
    age = art.get("domain_age_days")
    if isinstance(age, int):
        rows.append((_t("domain_age", loc), _t("days", loc).format(n=age)))
    if tls:
        state = _t("tls_ok" if tls.get("valid") else "tls_bad", loc)
        rows.append((_t("tls", loc), state + (f" · {tls['issuer']}" if tls.get("issuer") else "")))
    dest = art.get("destination") or {}
    if dest.get("host"):
        rows.append((_t("leads_to", loc), dest["host"]))
    return rows


def scan_report_pdf(
    *, scan_type: str, created_at: str, input_excerpt: str, result: dict[str, Any], locale: str
) -> bytes:
    loc = locale if locale in ("en", "ru", "kk") else "en"
    st = _styles()
    cat = result["risk_category"]
    date = created_at[:16].replace("T", " ") + " UTC"
    checks = result.get("checks", {})
    story: list[Any] = [
        _verdict(result["risk_score"], cat, result.get("evidence_coverage", ""), checks, loc, st),
        Spacer(1, 10),
        _keyvals(
            [
                (_t("type", loc), _ui("type", scan_type, loc)),
                (_t("date", loc), date),
                (_t("input", loc), input_excerpt or "-"),
            ],
            st,
        ),
    ]
    if result.get("explanation"):
        story += [_p(_t("summary", loc), st["h2"]), _p(result["explanation"], st["lead"])]

    recs = [x["text"] for x in result.get("recommendations") or []]
    if recs:
        story += [_p(_t("what_to_do", loc), st["h2"]), *_bullets(recs, st)]

    inds = result.get("indicators") or []
    risks = [i for i in inds if i.get("kind") == "risk"]
    story.append(_p(_t("found", loc), st["h2"]))
    if risks:
        rows = []
        for i in risks[:30]:
            pts = i.get("contribution")
            title = Paragraph(
                f"<b>{escape(str(i.get('title', i['code'])))}</b><br/>"
                f'<font color="{MUTED}">{escape(str(i.get("description", "")))}</font>',
                st["cell"],
            )
            rows.append([title, f"+{round(pts)} {_t('points', loc)}" if pts else ""])
        story.append(_rows(rows, [W - 30 * mm, 30 * mm], st))
    else:
        story.append(_p(_t("none", loc), st["p"]))
    for kind, key in (("mitigation", "lowers"), ("info", "for_info")):
        group = [str(i.get("title", i["code"])) for i in inds if i.get("kind") == kind]
        if group:
            story += [_p(_t(key, loc), st["h2"]), *_bullets(group, st)]

    facts = _page_facts(result.get("artifacts") or {}, loc, st)
    if facts:
        story += [_p(_t("page_facts", loc), st["h2"]), _keyvals(facts, st)]

    sources = result.get("data_sources") or []
    if sources:
        # Two columns of check / status pairs keep a long list on one screen of paper.
        pairs = [
            (_ui("check", s.get("name", ""), loc), _ui("status", s.get("status", ""), loc)) for s in sources
        ]
        half = (len(pairs) + 1) // 2
        right = pairs[half:] + [("", "")] * (half - len(pairs[half:]))
        cells = [
            [a, _p(b, st["label"]), c, _p(e, st["label"])]
            for (a, b), (c, e) in zip(pairs[:half], right, strict=True)
        ]
        w = W / 2 - 26 * mm
        story += [_p(_t("checks", loc), st["h2"]), _rows(cells, [w, 26 * mm, w, 26 * mm], st)]

    lims = [x["text"] for x in result.get("limitations") or []]
    if lims:
        story += [_p(_t("limitations", loc), st["h2"]), *_bullets(lims, st)]
    story += [Spacer(1, 8 * mm), _p(_t("disclaimer", loc), st["small"])]
    return _build(story, _t("report", loc), date, loc)


def _stat_cells(items: list[tuple[str, Any]], st: dict[str, ParagraphStyle]) -> Table:
    cells = [[_p(v, st["stat"]), _p(k, st["label"])] for k, v in items]
    t = Table([cells], colWidths=[W / len(items)] * len(items))
    t.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor(TINT)),
                ("LINEAFTER", (0, 0), (-2, -1), 2, colors.white),
                ("TOPPADDING", (0, 0), (-1, -1), 9),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 9),
                ("LEFTPADDING", (0, 0), (-1, -1), 10),
            ]
        )
    )
    return t


def _share(rows: list[tuple[str, int, str]], total: int, st: dict[str, ParagraphStyle]) -> Table:
    """Label, count and a bar proportional to the share of all checks."""
    col_w = 70 * mm
    bar_w = col_w - 12  # the cell keeps 6pt of padding on each side
    data = []
    for label, n, col in rows:
        fill = max((n / total if total else 0) * bar_w, 0.5)
        bar = Table([["", ""]], colWidths=[fill, max(bar_w - fill, 0.01)], rowHeights=[3 * mm])
        bar.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (0, 0), colors.HexColor(col)),
                    ("BACKGROUND", (1, 0), (1, 0), colors.HexColor("#e6e9f1")),
                    ("LEFTPADDING", (0, 0), (-1, -1), 0),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 0),
                    ("TOPPADDING", (0, 0), (-1, -1), 0),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 0),
                ]
            )
        )
        data.append([_p(label, st["cell"]), _p(n, st["cellb"]), bar])
    t = _rows(data, [W - 84 * mm, 14 * mm, col_w], st)
    t.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "MIDDLE")]))
    return t


def org_summary_pdf(*, org_name: str, data: dict[str, Any], locale: str) -> bytes:
    loc = locale if locale in ("en", "ru", "kk") else "en"
    st = _styles()
    totals = data.get("totals", {})
    total = int(totals.get("scans", 0))
    story: list[Any] = [
        Paragraph(f"<b>{escape(org_name)}</b>", st["verdict"]),
        _p(f"{_t('period', loc)}: {data.get('period_days', '')}", st["label"]),
        Spacer(1, 8),
        _stat_cells(
            [
                (_t("total", loc), total),
                (_t("high_risk", loc), totals.get("high_risk", 0)),
                (_t("avg", loc), totals.get("avg_score", 0)),
            ],
            st,
        ),
    ]
    cats = (data.get("by_category") or {}).items()
    by_cat = [(_ui("category", k, loc), int(v), RISK_COLORS.get(k, ACCENT)) for k, v in cats]
    if by_cat:
        story += [_p(_t("by_category", loc), st["h2"]), _share(by_cat, total, st)]
    by_type = [(_ui("type", k, loc), int(v), ACCENT) for k, v in (data.get("by_type") or {}).items() if v]
    if by_type:
        story += [_p(_t("by_type", loc), st["h2"]), _share(by_type, total, st)]
    top = data.get("top_indicators") or []
    if top:
        rows = [[_t("indicators", loc), "#"]] + [
            [t.get("title") or t.get("code"), t.get("count")] for t in top[:10]
        ]
        story += [_p(_t("top", loc), st["h2"]), _rows(rows, [W - 20 * mm, 20 * mm], st, header=True)]
    story += [Spacer(1, 8 * mm), _p(_t("disclaimer", loc), st["small"])]
    today = now_utc().date().isoformat()
    return _build(story, _t("org_report", loc), f"{_t('generated', loc)}: {today}", loc)
