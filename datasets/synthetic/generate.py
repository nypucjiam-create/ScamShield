"""Seeded generator for a SYNTHETIC KK/RU/EN scam vs. benign corpus (messages + URLs).

Everything produced here is artificial and labelled `synthetic=1`. It exists because no openly
licensed Kazakh/Russian scam-message corpus could be verified. Templates are written from common,
publicly described fraud patterns (fake bank security, delivery fees, prizes, investment, jobs,
"relative in trouble") and realistic benign traffic, including HARD negatives such as genuine
bank OTP notifications ("never share this code") and legitimate shop promotions.

Usage:  python datasets/synthetic/generate.py [--n 2400] [--seed 42]
Writes: datasets/synthetic/messages.csv, datasets/synthetic/urls.csv
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import random
from pathlib import Path

OUT = Path(__file__).resolve().parent

BRANDS = ["Kaspi", "Halyk", "Jusan", "Freedom Bank", "Forte", "BCC", "Bereke", "Home Credit"]
BRANDS_KK = ["Kaspi", "Halyk", "Jusan", "Forte"]
NAMES = ["Айгерим", "Ерлан", "Данияр", "Мария", "Асель", "Тимур", "Алия", "Сергей", "Нурлан", "Dana", "Alex"]
SHOPS = ["Magnum", "Small", "Technodom", "Sulpak", "Mechta", "Wildberries", "Ozon", "Arbuz.kz"]
CITIES = ["Алматы", "Астана", "Шымкент", "Караганда", "Актобе", "Павлодар"]
SCAM_TLDS = ["top", "xyz", "online", "site", "shop", "click", "icu", "live", "info", "pro", "cc", "kz-pay.com"]
SCAM_WORDS = ["bonus", "verify", "secure", "login", "pay", "delivery", "oplata", "kompensaciya", "prize", "gift"]


def amount(r: random.Random) -> str:
    return f"{r.choice([5, 10, 15, 25, 35, 50, 75, 120, 150, 250, 500])} {r.choice(['000', '500', '000'])}"


def scam_url(r: random.Random) -> str:
    brand = r.choice(["kaspi", "halyk", "kazpost", "egov", "jusan", "olx", "kolesa", "homebank", "beeline", "kcell"])
    form = r.choice([
        f"{brand}-{r.choice(SCAM_WORDS)}.{r.choice(SCAM_TLDS)}",
        f"{brand}{r.choice(['-kz', 'kz', '24', '-online', '-help'])}.{r.choice(SCAM_TLDS)}",
        f"{r.choice(SCAM_WORDS)}-{brand}.{r.choice(SCAM_TLDS)}",
        f"{brand}.kz.{r.choice(SCAM_WORDS)}-{r.randint(1, 99)}.{r.choice(SCAM_TLDS)}",
        f"{brand.replace('a', 'а', 1)}.{r.choice(SCAM_TLDS)}",
        r.choice(["bit.ly", "clck.ru", "cutt.ly", "tinyurl.com"]) + "/" + "".join(r.choices("abcdefXYZ0123456789", k=6)),
    ])
    path = r.choice(["", "/login", "/pay", "/verify", "/oplata", "/bonus", "/kz/confirm", f"/id{r.randint(100, 9999)}"])
    return r.choice(["http://", "https://", ""]) + form + path


def legit_url(r: random.Random) -> str:
    return r.choice([
        "https://kaspi.kz/shop/", "https://kaspi.kz/transfers", "https://halykbank.kz", "https://egov.kz/cms/ru",
        "https://post.kz/tracking", "https://www.olx.kz/d/elektronika/", "https://krisha.kz/prodazha/",
        "https://kolesa.kz/cars/", "https://jusan.kz", "https://www.technodom.kz/", "https://tengrinews.kz",
    ])


# Each template: (template_id, lang, label, text). {slots} are filled at generation time.
SCAM = [
    ("s_ru_bank_otp", "ru", "Здравствуйте, это служба безопасности {brand} банка. С вашей карты пытаются списать {amount} тг. Чтобы отменить операцию, продиктуйте код из SMS."),
    ("s_ru_bank_safe", "ru", "Сотрудник {brand}: на ваше имя оформляют кредит. Срочно переведите деньги на безопасный счет, иначе они будут потеряны."),
    ("s_ru_bank_block", "ru", "{brand}: ваша карта заблокирована из-за подозрительной операции. Для разблокировки перейдите {url}"),
    ("s_ru_bank_anydesk", "ru", "Оператор {brand} банка. Для защиты счета установите приложение {app} и сообщите номер доступа специалисту."),
    ("s_ru_card_data", "ru", "Для получения компенсации от {brand} укажите номер карты, срок действия и CVV по ссылке {url}"),
    ("s_ru_police", "ru", "Вас беспокоит следователь {city}ского УП. По вашему счету проходит мошенническая операция. Никому не говорите о звонке, ожидайте сотрудника банка."),
    ("s_ru_egov", "ru", "eGov: вам начислена социальная выплата {amount} тг. Подтвердите получение до конца дня: {url}"),
    ("s_ru_delivery", "ru", "Казпочта: ваша посылка не может быть доставлена из-за неполного адреса. Оплатите доставку {small} тг: {url}"),
    ("s_ru_delivery2", "ru", "Ваше отправление ожидает растаможки. Оплатите пошлину {small} тг в течение 24 часов, иначе посылка вернется отправителю {url}"),
    ("s_ru_prize", "ru", "Поздравляем! Вы стали победителем розыгрыша {shop} и выиграли iPhone 15. Для получения оплатите доставку {small} тг {url}"),
    ("s_ru_prize2", "ru", "Ваш номер выиграл {amount} тг в акции {brand}! Чтобы забрать приз, оплатите налог на выигрыш."),
    ("s_ru_invest", "ru", "Инвестиционная платформа: гарантированный доход {pct}% в день! Без риска, вывод в любое время. Пишите в Telegram {handle}"),
    ("s_ru_invest2", "ru", "Заработок на криптовалюте от {amount} тг в неделю. Пассивный доход, обучение бесплатно, переходите в Telegram."),
    ("s_ru_job", "ru", "Удаленная работа: ставьте лайки и пишите отзывы, оплата от {small} тг за задание. Для начала внесите депозит."),
    ("s_ru_job2", "ru", "Требуются сотрудники на дому, без опыта, от {amount} тг в день. Подробности только в WhatsApp {phone}"),
    ("s_ru_relative", "ru", "Мама, это я, пишу с нового номера. Попал в беду, срочно переведи {amount} тг на эту карту, потом объясню."),
    ("s_ru_relative2", "ru", "Привет, это {name}. Телефон сломался, срочно нужны деньги, скинь {amount} на карту {card}, завтра верну."),
    ("s_ru_olx", "ru", "Здравствуйте, я покупатель с OLX. Оплатил ваш товар, получите деньги по ссылке {url} — введите данные карты."),
    ("s_ru_rent", "ru", "Сдам квартиру в {city} недорого, сам за границей, показать не могу. Предоплата за 2 месяца на Kaspi Gold, ключи вышлю."),
    ("s_ru_operator", "ru", "Ваш номер будет отключен через 2 часа из-за смены договора. Чтобы продлить, назовите код из SMS оператору."),
    ("s_ru_tax", "ru", "Налоговая служба: у вас задолженность {small} тг. Оплатите немедленно, иначе будет наложен арест на счета: {url}"),
    ("s_kk_bank_otp", "kk", "Сәлеметсіз бе! {brand_kk} банкінің қауіпсіздік қызметі. Картаңыздан {amount} теңге шешілуде. Тоқтату үшін SMS кодты айтыңыз."),
    ("s_kk_block", "kk", "{brand_kk}: картаңыз бұғатталды. Бұғаттан шығару үшін сілтемеге өтіңіз {url}"),
    ("s_kk_safe", "kk", "Банк қызметкері: сіздің атыңызға несие рәсімделуде. Ақшаны қауіпсіз шотқа дереу аударыңыз."),
    ("s_kk_delivery", "kk", "Қазпошта: сәлемдемеңіз жеткізілмеді. Жеткізу ақысын {small} теңге төлеңіз: {url}"),
    ("s_kk_prize", "kk", "Құттықтаймыз! Сіз {shop} ұтысының жеңімпазы атандыңыз. Сыйлықты алу үшін {small} теңге төлеңіз."),
    ("s_kk_invest", "kk", "Кепілдендірілген табыс күніне {pct}%! Тәуекелсіз инвестиция, толығырақ Telegram арқылы."),
    ("s_kk_relative", "kk", "Анашым, бұл менмін, жаңа нөмір. Шұғыл {amount} теңге аударып жібер, кейін түсіндіремін."),
    ("s_kk_egov", "kk", "eGov: сізге {amount} теңге әлеуметтік төлем есептелді. Бүгін ғана растаңыз {url}"),
    ("s_kk_job", "kk", "Үйден жұмыс! Тапсырма орындап күніне {small} теңге табыңыз. Бастау үшін депозит салыңыз."),
    ("s_en_bank", "en", "{brand} Security: your card has been blocked due to suspicious activity. Verify your details at {url}"),
    ("s_en_otp", "en", "This is the {brand} fraud team. To cancel a pending transfer of {amount} KZT please tell us the code we sent you."),
    ("s_en_delivery", "en", "Your parcel could not be delivered. Pay a {small} KZT redelivery fee within 24 hours: {url}"),
    ("s_en_prize", "en", "Congratulations! You have won a {shop} gift card. Claim your prize now and pay only the shipping fee: {url}"),
    ("s_en_invest", "en", "Guaranteed returns of {pct}% daily! Risk-free crypto investment, double your money. Message us on Telegram."),
    ("s_en_job", "en", "Easy job: like videos and earn {small} KZT per task. Work from home, deposit required to start."),
    ("s_en_relative", "en", "Mom it's me, this is my new number. I had an accident and need money urgently, send {amount} to this card."),
    ("s_en_account", "en", "Final notice: your account will be suspended today. Confirm your password here {url} to avoid closure."),
]

BENIGN = [
    ("b_ru_otp_legit", "ru", "Код подтверждения: {code}. Никому не сообщайте этот код, даже сотрудникам банка. {brand}"),
    ("b_ru_purchase", "ru", "{brand}: покупка {small} тг в {shop}. Доступно {amount} тг."),
    ("b_ru_transfer_in", "ru", "Перевод от {name} {small} тг зачислен на ваш счет."),
    ("b_ru_family", "ru", "{name}, привет! Заберешь детей из школы сегодня? Я задержусь на работе до семи."),
    ("b_ru_meet", "ru", "Встречаемся завтра в {hour}:00 у входа в ТРЦ в {city}. Не опаздывай!"),
    ("b_ru_work", "ru", "Коллеги, напоминаю: созвон по проекту в {hour}:30, повестка в общем чате."),
    ("b_ru_promo", "ru", "{shop}: скидка {pct}% на бытовую технику до воскресенья. Подробности в официальном приложении."),
    ("b_ru_delivery_legit", "ru", "Ваш заказ из {shop} передан в доставку. Курьер приедет завтра с 10 до 14. Оплата при получении не требуется."),
    ("b_ru_doctor", "ru", "Напоминаем о записи к терапевту на {day} в {hour}:00. Поликлиника №{n}, кабинет {n}."),
    ("b_ru_school", "ru", "Уважаемые родители! Родительское собрание переносится на {day}, начало в {hour}:00."),
    ("b_ru_taxi", "ru", "Водитель {name} прибудет через {n} мин. Белая Toyota Camry."),
    ("b_ru_bday", "ru", "С днем рождения, {name}! Желаем здоровья, счастья и успехов во всем!"),
    ("b_ru_bill", "ru", "Начислено за коммунальные услуги {small} тг. Оплатить можно в приложении вашего банка до 25 числа."),
    ("b_ru_rent_legit", "ru", "Сдаю 2-комнатную квартиру в {city}, показ в любое время, договор, оплата после заселения."),
    ("b_ru_sell", "ru", "Продаю велосипед в хорошем состоянии, {small} тг, можно посмотреть в {city} вечером."),
    ("b_ru_bank_news", "ru", "{brand}: с 1 числа обновляются тарифы на переводы. Подробности на официальном сайте и в приложении."),
    ("b_ru_security_tip", "ru", "{brand} напоминает: сотрудники банка никогда не спрашивают код из SMS и CVV. Будьте бдительны."),
    ("b_ru_friend", "ru", "Слушай, скинь мне потом фотки с вечера, очень классно посидели!"),
    ("b_ru_link_legit", "ru", "Посмотри объявление, вроде хорошая машина: {legit}"),
    ("b_kk_otp_legit", "kk", "Растау коды: {code}. Бұл кодты ешкімге айтпаңыз, тіпті банк қызметкерлеріне де. {brand_kk}"),
    ("b_kk_family", "kk", "{name}, сәлем! Бүгін кешке үйге ерте келесің бе? Анам қонаққа келеді."),
    ("b_kk_meet", "kk", "Ертең сағат {hour}:00-де кездесеміз, кешікпе."),
    ("b_kk_purchase", "kk", "{brand_kk}: {shop} дүкенінде {small} теңге сатып алу. Қолжетімді: {amount} теңге."),
    ("b_kk_school", "kk", "Құрметті ата-аналар! Ата-аналар жиналысы {day} күні сағат {hour}:00-де өтеді."),
    ("b_kk_bday", "kk", "Туған күніңмен, {name}! Денсаулық, бақыт тілеймін!"),
    ("b_kk_work", "kk", "Әріптестер, жоба бойынша жиналыс сағат {hour}:30-да болады."),
    ("b_kk_promo", "kk", "{shop}: демалыс күндері {pct}% жеңілдік. Толығырақ ресми қосымшада."),
    ("b_kk_tip", "kk", "{brand_kk} ескертеді: банк қызметкерлері ешқашан SMS кодты сұрамайды."),
    ("b_kk_delivery_legit", "kk", "{shop} тапсырысыңыз жолда. Курьер ертең сағат 10-нан 14-ке дейін келеді."),
    ("b_en_otp_legit", "en", "Your verification code is {code}. Do not share this code with anyone. {brand}"),
    ("b_en_meet", "en", "Hey {name}, are we still on for lunch tomorrow at {hour}?"),
    ("b_en_work", "en", "Reminder: sprint review at {hour}:00, the agenda is in the shared folder."),
    ("b_en_promo", "en", "{shop}: {pct}% off selected items this weekend. See details in our official app."),
    ("b_en_delivery_legit", "en", "Your {shop} order has shipped and will arrive on {day}. No payment is required on delivery."),
    ("b_en_bday", "en", "Happy birthday {name}! Have an amazing day!"),
    ("b_en_purchase", "en", "{brand}: purchase of {small} KZT at {shop}. Available balance {amount} KZT."),
    ("b_en_doctor", "en", "Reminder: your appointment is on {day} at {hour}:00. Reply C to cancel."),
    ("b_en_tip", "en", "{brand} reminder: we will never ask for your card PIN or SMS codes. Stay safe."),
]

DAYS_RU = ["понедельник", "вторник", "среду", "четверг", "пятницу", "15 мая", "3 июня"]


def fill(t: str, r: random.Random) -> str:
    slots = {
        "brand": r.choice(BRANDS), "brand_kk": r.choice(BRANDS_KK), "amount": amount(r),
        "small": str(r.choice([290, 350, 490, 990, 1500, 2500, 4900, 7000])), "url": scam_url(r),
        "legit": legit_url(r), "shop": r.choice(SHOPS), "city": r.choice(CITIES), "name": r.choice(NAMES),
        "pct": str(r.choice([2, 3, 5, 7, 10, 15, 20, 30])), "handle": "@" + r.choice(["invest", "profit", "cashkz"]) +
        str(r.randint(1, 999)), "phone": f"+7 7{r.randint(0, 9)}{r.randint(0, 9)} {r.randint(100, 999)} "
        f"{r.randint(10, 99)} {r.randint(10, 99)}", "card": f"4400 43** **** {r.randint(1000, 9999)}",
        "app": r.choice(["AnyDesk", "RustDesk", "TeamViewer QuickSupport"]), "code": str(r.randint(1000, 999999)),
        "hour": str(r.randint(8, 20)), "day": r.choice(DAYS_RU), "n": str(r.randint(2, 30)),
    }
    out = t
    for k, v in slots.items():
        out = out.replace("{" + k + "}", v)
    return out


def noise(text: str, r: random.Random) -> str:
    if r.random() < 0.15:
        text = text.upper() if r.random() < 0.3 else text.lower()
    if r.random() < 0.2:
        text = text.replace(".", "!", 1)
    if r.random() < 0.15:
        text = text.replace(" ", "  ", 1)
    if r.random() < 0.1:
        text = r.choice(["Внимание! ", "ВАЖНО: ", "Hi! ", "Сәлем! "]) + text
    return text


def gen_messages(n_per_class: int, r: random.Random) -> list[dict[str, str]]:
    rows: list[dict[str, str]] = []
    seen: set[str] = set()
    for label, templates in ((1, SCAM), (0, BENIGN)):
        tries = 0
        made = 0
        while made < n_per_class and tries < n_per_class * 20:
            tries += 1
            tid, lang, t = r.choice(templates)
            text = noise(fill(t, r), r)
            h = hashlib.sha1(text.encode()).hexdigest()
            if h in seen:
                continue
            seen.add(h)
            rows.append({"text": text, "label": str(label), "lang": lang, "template_id": tid, "synthetic": "1"})
            made += 1
    r.shuffle(rows)
    return rows


BENIGN_HOSTS = ["kaspi.kz", "halykbank.kz", "egov.kz", "post.kz", "jusan.kz", "olx.kz", "krisha.kz", "kolesa.kz",
                "tengrinews.kz", "nur.kz", "zakon.kz", "wikipedia.org", "github.com", "google.com", "youtube.com",
                "technodom.kz", "sulpak.kz", "mechta.kz", "beeline.kz", "kcell.kz", "airastana.com", "hh.kz",
                "2gis.kz", "stat.gov.kz", "enbek.kz", "kaznu.kz", "nu.edu.kz", "microsoft.com", "apple.com",
                "wildberries.kz", "arbuz.kz", "chocotravel.com", "aviata.kz", "kino.kz", "ticketon.kz"]
BENIGN_PATHS = ["", "/", "/ru", "/kk/news", "/about", "/contacts", "/catalog/smartphones", "/d/obyavlenie/123",
                "/search?q=iphone", "/help/faq", "/news/2024/05/article-123", "/cars/toyota/camry", "/login",
                "/wiki/Kazakhstan", "/user/profile", "/products/item-5521", "/a/show/12345678", "/services"]


def benign_url(r: random.Random) -> tuple[str, str]:
    host = r.choice(BENIGN_HOSTS)
    sub = r.choice(["", "", "www.", "m.", "shop.", "help."]) if host.count(".") == 1 else ""
    fam = "b_" + host.split(".")[0]
    return "https://" + sub + host + r.choice(BENIGN_PATHS), fam


def phish_url(r: random.Random) -> tuple[str, str]:
    kind = r.choice(["combo", "sub", "typo", "ip", "short", "homoglyph", "longpath"])
    brand = r.choice(["kaspi", "halyk", "kazpost", "egov", "jusan", "olx", "kolesa", "homebank", "paypal", "apple"])
    tld = r.choice(SCAM_TLDS[:-1])
    word = r.choice(SCAM_WORDS)
    if kind == "combo":
        host = f"{brand}-{word}.{tld}"
    elif kind == "sub":
        host = f"{brand}.kz.{word}-{r.choice(['account', 'center', 'service'])}.{tld}"
    elif kind == "typo":
        b = list(brand)
        i = r.randrange(len(b))
        b[i] = r.choice("aeiou1l0")
        host = "".join(b) + "." + r.choice(["kz", "com", tld])
    elif kind == "ip":
        host = f"{r.randint(11, 220)}.{r.randint(0, 255)}.{r.randint(0, 255)}.{r.randint(1, 254)}"
    elif kind == "short":
        host = r.choice(["bit.ly", "clck.ru", "cutt.ly", "tinyurl.com", "rb.gy"])
    elif kind == "homoglyph":
        host = "xn--" + "".join(r.choices("abcdefghijklmnop0123456789", k=r.randint(6, 12))) + "." + tld
    else:
        host = f"{word}{r.randint(1, 999)}.{tld}"
    path = r.choice(["/login", "/verify/account", "/pay?id=" + str(r.randint(1000, 99999)), "/oplata",
                     f"/{brand}/secure/update", "/bonus", "/" + "".join(r.choices("abcdef0123456789", k=12))])
    scheme = r.choice(["http://", "https://", "http://"])
    return scheme + host + path, f"p_{kind}"


def gen_urls(n_per_class: int, r: random.Random) -> list[dict[str, str]]:
    rows = []
    seen: set[str] = set()
    for label, fn in ((1, phish_url), (0, benign_url)):
        made = tries = 0
        while made < n_per_class and tries < n_per_class * 30:
            tries += 1
            u, fam = fn(r)
            if u in seen:
                continue
            seen.add(u)
            rows.append({"url": u, "label": str(label), "family": fam, "synthetic": "1"})
            made += 1
    r.shuffle(rows)
    return rows


def write(path: Path, rows: list[dict[str, str]]) -> None:
    with path.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=2400, help="rows per class (messages)")
    ap.add_argument("--seed", type=int, default=42)
    args = ap.parse_args()
    r = random.Random(args.seed)
    msgs = gen_messages(args.n, r)
    urls = gen_urls(args.n, r)
    write(OUT / "messages.csv", msgs)
    write(OUT / "urls.csv", urls)
    print(f"SYNTHETIC data written: {len(msgs)} messages, {len(urls)} urls (seed={args.seed})")


if __name__ == "__main__":
    main()