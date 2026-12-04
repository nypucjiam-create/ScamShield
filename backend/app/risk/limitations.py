"""Standard limitation statements (KK/RU/EN) attached to results."""

from __future__ import annotations

LIMITATIONS: dict[str, dict[str, str]] = {
    "not_a_guarantee": {
        "en": "This is an automated risk estimate, not a guarantee. A low score does not prove that something is safe.",
        "ru": "Это автоматическая оценка риска, а не гарантия. Низкий балл не доказывает безопасность.",
        "kk": "Бұл автоматты тәуекел бағасы, кепілдік емес. Төмен балл қауіпсіздікті дәлелдемейді.",
    },
    "page_content_not_fetched": {
        "en": "The page content was not opened; only the address and passive network data were analysed.",
        "ru": "Содержимое страницы не открывалось; анализировались только адрес и пассивные сетевые данные.",
        "kk": "Бет мазмұны ашылмады; тек мекенжай мен пассивті желі деректері талданды.",
    },
    "network_checks_disabled": {
        "en": "Network checks (DNS/TLS/domain age) were not performed in this environment.",
        "ru": "Сетевые проверки (DNS/TLS/возраст домена) в этой среде не выполнялись.",
        "kk": "Бұл ортада желілік тексерулер (DNS/TLS/домен жасы) орындалмады.",
    },
    "network_check_failed": {
        "en": "Some network checks did not complete (timeout or unavailable source).",
        "ru": "Часть сетевых проверок не завершилась (тайм-аут или источник недоступен).",
        "kk": "Кейбір желілік тексерулер аяқталмады (уақыт бітті немесе дереккөз қолжетімсіз).",
    },
    "domain_age_unknown": {
        "en": "Domain registration date could not be determined.",
        "ru": "Не удалось определить дату регистрации домена.",
        "kk": "Доменнің тіркелу күнін анықтау мүмкін болмады.",
    },
    "no_external_reputation": {
        "en": "No external threat-intelligence service is configured, so blocklists were not consulted.",
        "ru": "Внешние сервисы репутации не настроены, базы угроз не проверялись.",
        "kk": "Сыртқы бедел қызметтері бапталмаған, қауіптер базасы тексерілмеді.",
    },
    "ml_unavailable": {
        "en": "The machine-learning model is not available; only rules were used.",
        "ru": "Модель машинного обучения недоступна; использовались только правила.",
        "kk": "Машиналық оқыту моделі қолжетімсіз; тек ережелер қолданылды.",
    },
    "ml_synthetic_data": {
        "en": "The text model was trained partly on synthetic Kazakh/Russian data and may misjudge unusual messages.",
        "ru": "Текстовая модель частично обучена на синтетических казахских/русских данных и может ошибаться.",
        "kk": "Мәтіндік модель ішінара синтетикалық қазақ/орыс деректерінде оқытылған және қателесуі мүмкін.",
    },
    "language_uncertain": {
        "en": "The language could not be detected reliably; rules for all languages were applied.",
        "ru": "Язык не удалось определить надёжно; применены правила для всех языков.",
        "kk": "Тілді сенімді анықтау мүмкін болмады; барлық тілдердің ережелері қолданылды.",
    },
    "links_limited": {
        "en": "Only the first links were checked in detail.",
        "ru": "Подробно проверены только первые ссылки.",
        "kk": "Тек алғашқы сілтемелер толық тексерілді.",
    },
    "qr_payload_not_opened": {
        "en": "The QR content was decoded but never opened or executed.",
        "ru": "Содержимое QR декодировано, но не открывалось и не выполнялось.",
        "kk": "QR мазмұны декодталды, бірақ ашылмады және орындалмады.",
    },
    "qr_not_found": {
        "en": "No QR code could be decoded from the image. Try a sharper, well-lit photo.",
        "ru": "Не удалось распознать QR-код. Попробуйте более чёткое и светлое фото.",
        "kk": "Суреттен QR-кодты тану мүмкін болмады. Анығырақ және жарығырақ фото көріңіз.",
    },
    "email_headers_partial": {
        "en": "Full headers were not provided, so sender authentication could only be partially assessed.",
        "ru": "Полные заголовки не предоставлены, поэтому аутентификация отправителя оценена частично.",
        "kk": "Толық тақырыптар берілмеді, жіберуші аутентификациясы ішінара бағаланды.",
    },
    "email_reported_by_server": {
        "en": "Authentication-Results are reported by the receiving server and were not independently re-verified.",
        "ru": "Authentication-Results сообщены принимающим сервером и не перепроверялись независимо.",
        "kk": "Authentication-Results қабылдаушы сервер хабарлаған және тәуелсіз қайта тексерілмеген.",
    },
    "attachments_not_opened": {
        "en": "Attachments were listed by name and type only; they were never opened.",
        "ru": "Вложения перечислены только по имени и типу; они не открывались.",
        "kk": "Тіркемелер тек атауы мен түрі бойынша көрсетілді; олар ашылмады.",
    },
    "ocr_unavailable": {
        "en": "Text recognition (OCR) is not available here; only the typed text was analysed.",
        "ru": "Распознавание текста (OCR) недоступно; анализировался только введённый текст.",
        "kk": "Мәтінді тану (OCR) қолжетімсіз; тек енгізілген мәтін талданды.",
    },
    "ocr_imperfect": {
        "en": "Text recognised from the image may contain errors.",
        "ru": "Распознанный с изображения текст может содержать ошибки.",
        "kk": "Суреттен танылған мәтінде қателер болуы мүмкін.",
    },
    "website_passive_only": {
        "en": "The page was opened the way a visitor would, once: scripts were not run, forms were not sent and vulnerabilities were not scanned.",
        "ru": "Страница открыта один раз, как обычный посетитель: скрипты не запускались, формы не отправлялись, уязвимости не сканировались.",
        "kk": "Бет кәдімгі келуші сияқты бір рет ашылды: скрипттер іске қосылмады, формалар жіберілмеді, осалдықтар сканерленбеді.",
    },
    "website_unreachable": {
        "en": "The website could not be reached, so its content was not analysed.",
        "ru": "Сайт недоступен, поэтому его содержимое не анализировалось.",
        "kk": "Сайтқа қол жеткізу мүмкін болмады, мазмұны талданбады.",
    },
    "page_js_rendered": {
        "en": "The page is built by scripts, so most of its content could not be read.",
        "ru": "Страница собирается скриптами, поэтому большую часть содержимого прочитать не удалось.",
        "kk": "Бет скрипттермен құрастырылады, сондықтан мазмұнының көп бөлігін оқу мүмкін болмады.",
    },
    "page_cloaking_possible": {
        "en": "A fraudulent site can show an automatic check a different page than it shows a person.",
        "ru": "Мошеннический сайт может показать автоматической проверке не ту страницу, что человеку.",
        "kk": "Алаяқ сайт автоматты тексеруге адамға көрсететінінен басқа бет көрсетуі мүмкін.",
    },
    "link_not_opened_personal": {
        "en": "A link with a personal code was not opened, because opening it could use it up.",
        "ru": "Ссылка с личным кодом не открывалась: открытие могло бы её использовать.",
        "kk": "Жеке коды бар сілтеме ашылмады: ашу оны жарамсыз етуі мүмкін еді.",
    },
    "dns_filters_used": {
        "en": "The site name, without the rest of the address, was checked against the Cloudflare and Quad9 threat filters. Not being listed does not prove that a site is safe.",
        "ru": "Имя сайта, без остального адреса, сверено с фильтрами угроз Cloudflare и Quad9. Отсутствие в списке не доказывает безопасность.",
        "kk": "Сайт атауы (мекенжайдың қалған бөлігінсіз) Cloudflare және Quad9 қауіп сүзгілерімен салыстырылды. Тізімде болмауы қауіпсіздікті дәлелдемейді.",
    },
    "brand_registry_unverified": {
        "en": "The official-domain registry is curated by ScamShield and must be verified with each organisation before production use.",
        "ru": "Реестр официальных доменов ведётся ScamShield и требует подтверждения организациями перед продакшеном.",
        "kk": "Ресми домендер тізілімін ScamShield жүргізеді және өндіріске дейін ұйымдармен расталуы керек.",
    },
    "prompt_injection_detected": {
        "en": "The content contains instructions aimed at AI systems; they were ignored.",
        "ru": "Содержимое включает инструкции для ИИ-систем; они были проигнорированы.",
        "kk": "Мазмұнда ЖИ жүйелеріне арналған нұсқаулар бар; олар еленбеді.",
    },
}


def render(keys: list[str], locale: str) -> list[dict[str, str]]:
    out = []
    for k in dict.fromkeys(keys):
        t = LIMITATIONS.get(k)
        if t:
            out.append({"key": k, "text": t.get(locale) or t["en"]})
    return out
