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
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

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

RISK_COLORS = {
    "low": "#15803d",
    "moderate": "#65a30d",
    "suspicious": "#d97706",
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
    "date": {"en": "Date (UTC)", "ru": "Дата (UTC)", "kk": "Күні (UTC)"},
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
            return reg
    raise RuntimeError(
        "No Unicode TTF font found for PDF reports. Install fonts-dejavu-core or set PDF_FONT_PATH."
    )


def _styles() -> dict[str, ParagraphStyle]:
    register_fonts()
    return {
        "h1": ParagraphStyle(
            "h1",
            fontName=FONT_BOLD,
            fontSize=16,
            leading=20,
            textColor=colors.HexColor("#0b1b33"),
            spaceAfter=6,
        ),
        "h2": ParagraphStyle(
            "h2",
            fontName=FONT_BOLD,
            fontSize=12,
            leading=15,
            textColor=colors.HexColor("#0b1b33"),
            spaceBefore=8,
            spaceAfter=4,
        ),
        "p": ParagraphStyle("p", fontName=FONT, fontSize=9.5, leading=13),
        "small": ParagraphStyle(
            "small", fontName=FONT, fontSize=8, leading=10.5, textColor=colors.HexColor("#475569")
        ),
        "cell": ParagraphStyle("cell", fontName=FONT, fontSize=8.5, leading=11),
    }


def _p(text: Any, style: ParagraphStyle) -> Paragraph:
    return Paragraph(escape(str(text)).replace("\n", "<br/>"), style)


def _table(
    rows: list[list[Any]], widths: list[float], st: dict[str, ParagraphStyle], header: bool = True
) -> Table:
    data = [[c if isinstance(c, Paragraph) else _p(c, st["cell"]) for c in r] for r in rows]
    t = Table(data, colWidths=widths, repeatRows=1 if header else 0)
    style = [
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#cbd5e1")),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 4),
        ("RIGHTPADDING", (0, 0), (-1, -1), 4),
    ]
    if header:
        style.append(("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e0f2fe")))
    t.setStyle(TableStyle(style))
    return t


def _build(story: list[Any], title: str) -> bytes:
    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=A4,
        leftMargin=16 * mm,
        rightMargin=16 * mm,
        topMargin=16 * mm,
        bottomMargin=16 * mm,
        title=title,
        author="ScamShield KZ",
    )
    doc.build(story)
    return buf.getvalue()


def scan_report_pdf(
    *, scan_type: str, created_at: str, input_excerpt: str, result: dict[str, Any], locale: str
) -> bytes:
    loc = locale if locale in ("en", "ru", "kk") else "en"
    st = _styles()
    cat = result["risk_category"]
    checks = result.get("checks", {})
    story: list[Any] = [_p(_t("title", loc), st["h1"])]
    story.append(
        _table(
            [
                [_t("type", loc), scan_type],
                [_t("date", loc), created_at[:19].replace("T", " ")],
                [_t("score", loc), f"{result['risk_score']}/100"],
                [
                    _t("category", loc),
                    Paragraph(
                        f'<font color="{RISK_COLORS.get(cat, "#000000")}"><b>{escape(cat)}</b></font>',
                        st["cell"],
                    ),
                ],
                [
                    _t("coverage", loc),
                    f"{result.get('evidence_coverage', '')} "
                    f"({checks.get('completed', 0)}/{checks.get('planned', 0)})",
                ],
            ],
            [45 * mm, 133 * mm],
            st,
            header=False,
        )
    )
    story += [_p(_t("input", loc), st["h2"]), _p(input_excerpt or "-", st["small"])]
    story += [_p(_t("summary", loc), st["h2"]), _p(result.get("explanation", ""), st["p"])]
    story.append(_p(_t("indicators", loc), st["h2"]))
    inds = result.get("indicators") or []
    if inds:
        rows: list[list[Any]] = [[_t("indicators", loc), _t("source", loc), "+"]]
        for i in inds[:30]:
            rows.append(
                [
                    f"{i.get('title', i['code'])}\n{i.get('description', '')}",
                    i.get("source", ""),
                    str(i.get("contribution", "")),
                ]
            )
        story.append(_table(rows, [130 * mm, 28 * mm, 20 * mm], st))
    else:
        story.append(_p(_t("none", loc), st["p"]))
    for key in ("limitations", "recommendations"):
        items = result.get(key) or []
        if items:
            story.append(_p(_t(key, loc), st["h2"]))
            story += [_p(f"• {x['text']}", st["p"]) for x in items]
    story += [Spacer(1, 8 * mm), _p(_t("disclaimer", loc), st["small"])]
    return _build(story, _t("title", loc))


def org_summary_pdf(*, org_name: str, data: dict[str, Any], locale: str) -> bytes:
    loc = locale if locale in ("en", "ru", "kk") else "en"
    st = _styles()
    totals = data.get("totals", {})
    story: list[Any] = [_p(_t("org_title", loc), st["h1"])]
    story.append(
        _table(
            [
                [_t("org", loc), org_name],
                [_t("period", loc), data.get("period_days", "")],
                [_t("total", loc), totals.get("scans", 0)],
                [_t("high_risk", loc), totals.get("high_risk", 0)],
            ],
            [60 * mm, 118 * mm],
            st,
            header=False,
        )
    )
    for key in ("by_type", "by_category"):
        d = data.get(key) or {}
        if d:
            story.append(_p(_t(key, loc), st["h2"]))
            story.append(
                _table([[_t(key, loc), "#"]] + [[k, v] for k, v in d.items()], [120 * mm, 58 * mm], st)
            )
    top = data.get("top_indicators") or []
    if top:
        story.append(_p(_t("top", loc), st["h2"]))
        story.append(
            _table(
                [[_t("indicators", loc), "#"]]
                + [[t.get("title") or t.get("code"), t.get("count")] for t in top[:10]],
                [140 * mm, 38 * mm],
                st,
            )
        )
    story += [Spacer(1, 8 * mm), _p(_t("disclaimer", loc), st["small"])]
    return _build(story, _t("org_title", loc))
