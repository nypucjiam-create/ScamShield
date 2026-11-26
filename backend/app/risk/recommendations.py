"""Recommendation templates (KK/RU/EN). Official contacts must be verified before production use."""

from __future__ import annotations

RECOMMENDATIONS: dict[str, dict[str, str]] = {
    "never_share_otp": {
        "en": "Never tell anyone an SMS or push code - not even someone who says they are from the bank.",
        "ru": "Никому не сообщайте SMS- или push-код - даже тем, кто называет себя сотрудником банка.",
        "kk": "SMS немесе push кодты ешкімге айтпаңыз - тіпті өзін банк қызметкері деп атаса да.",
    },
    "never_share_card": {
        "en": "Do not share your card number, CVV, PIN or expiry date in messages or calls.",
        "ru": "Не сообщайте номер карты, CVV, PIN и срок действия в переписке или по телефону.",
        "kk": "Карта нөмірін, CVV, PIN және мерзімін хабарламада немесе қоңырауда айтпаңыз.",
    },
    "call_bank_official": {
        "en": "Hang up and call your bank yourself using the number on the back of your card or in the official app.",
        "ru": "Прервите разговор и сами позвоните в банк по номеру на обороте карты или в официальном приложении.",
        "kk": "Қоңырауды тоқтатып, банкке картаның артындағы немесе ресми қолданбадағы нөмір арқылы өзіңіз хабарласыңыз.",
    },
    "never_transfer_safe_account": {
        "en": "Never move money to a 'safe account'. Banks do not ask customers to do this.",
        "ru": "Никогда не переводите деньги на «безопасный счёт». Банки не просят об этом клиентов.",
        "kk": "Ақшаны ешқашан «қауіпсіз шотқа» аудармаңыз. Банктер бұны клиенттерден сұрамайды.",
    },
    "no_remote_access": {
        "en": "Do not install AnyDesk, RustDesk, TeamViewer or similar apps at a stranger's request.",
        "ru": "Не устанавливайте AnyDesk, RustDesk, TeamViewer и подобные программы по просьбе незнакомцев.",
        "kk": "Бейтаныс адамның өтініші бойынша AnyDesk, RustDesk, TeamViewer сияқты қолданбаларды орнатпаңыз.",
    },
    "protect_personal_data": {
        "en": "Do not send photos of your ID or your IIN to unknown contacts.",
        "ru": "Не отправляйте фото удостоверения и ИИН незнакомым контактам.",
        "kk": "Жеке куәліктің суретін және ЖСН-ді бейтаныс байланыстарға жібермеңіз.",
    },
    "dont_open_link": {
        "en": "Do not open the link. Go to the service by typing its address or using its official app.",
        "ru": "Не открывайте ссылку. Зайдите на сервис, набрав адрес вручную или через официальное приложение.",
        "kk": "Сілтемені ашпаңыз. Қызметке мекенжайды қолмен теріп немесе ресми қолданба арқылы кіріңіз.",
    },
    "check_official_domain": {
        "en": "Compare the domain letter by letter with the official one before entering anything.",
        "ru": "Сравните домен по буквам с официальным, прежде чем что-либо вводить.",
        "kk": "Бірдеңе енгізбес бұрын доменді ресми доменмен әріп бойынша салыстырыңыз.",
    },
    "dont_enter_credentials": {
        "en": "Do not enter passwords, codes or card data on this page.",
        "ru": "Не вводите на этой странице пароли, коды или данные карты.",
        "kk": "Бұл бетке құпиясөз, код немесе карта деректерін енгізбеңіз.",
    },
    "expand_short_link": {
        "en": "Short links hide the destination - check it with the URL scanner before opening.",
        "ru": "Короткие ссылки скрывают адрес - проверьте её сканером URL перед открытием.",
        "kk": "Қысқа сілтемелер мекенжайды жасырады - ашпас бұрын URL сканерімен тексеріңіз.",
    },
    "verify_source": {
        "en": "Verify the sender through an independent, official channel.",
        "ru": "Проверьте отправителя через независимый официальный канал.",
        "kk": "Жіберушіні тәуелсіз ресми арна арқылы тексеріңіз.",
    },
    "verify_gov_egov": {
        "en": "Check fines and notices only on the official eGov portal or app; police do not demand payments by message.",
        "ru": "Проверяйте штрафы и уведомления только на портале или в приложении eGov; полиция не требует оплат в сообщениях.",
        "kk": "Айыппұлдар мен хабарламаларды тек ресми eGov порталынан немесе қолданбасынан тексеріңіз; полиция хабарлама арқылы төлем талап етпейді.",
    },
    "pause_and_verify": {
        "en": "Pause. Pressure is a tactic - take time and talk to someone you trust.",
        "ru": "Остановитесь. Давление - это приём; возьмите паузу и посоветуйтесь с близкими.",
        "kk": "Тоқтаңыз. Қысым - айла; уақыт алып, сенімді адаммен кеңесіңіз.",
    },
    "too_good_to_be_true": {
        "en": "If it looks too good to be true, it probably is.",
        "ru": "Если предложение слишком хорошее, чтобы быть правдой, скорее всего, это обман.",
        "kk": "Ұсыныс тым жақсы болып көрінсе, бұл алдау болуы ықтимал.",
    },
    "no_prepayment": {
        "en": "Avoid prepayment to private persons; use the platform's safe deal or pay on receipt.",
        "ru": "Избегайте предоплаты частным лицам; используйте безопасную сделку площадки или оплату при получении.",
        "kk": "Жеке тұлғаларға алдын ала төлемнен аулақ болыңыз; алаңның қауіпсіз мәмілесін немесе алғанда төлеуді қолданыңыз.",
    },
    "check_delivery_official": {
        "en": "Track parcels only on the carrier's official site or app (for example Kazpost).",
        "ru": "Отслеживайте посылки только на официальном сайте или в приложении перевозчика (например, Казпочта).",
        "kk": "Сәлемдемелерді тек тасымалдаушының ресми сайтында немесе қолданбасында бақылаңыз (мысалы, Қазпошта).",
    },
    "investment_check_license": {
        "en": "Check whether the company is licensed by the financial regulator before investing (ARDFM / AFSA).",
        "ru": "Перед инвестированием проверьте лицензию компании у финансового регулятора (АРРФР / AFSA).",
        "kk": "Инвестиция салмас бұрын компанияның қаржы реттеушісінің лицензиясын тексеріңіз (ҚНРДА / AFSA).",
    },
    "job_no_payment": {
        "en": "Real employers never ask you to pay or deposit money to start working.",
        "ru": "Настоящие работодатели никогда не просят платить или вносить депозит, чтобы начать работу.",
        "kk": "Нақты жұмыс берушілер жұмысты бастау үшін ақша төлеуді немесе депозит салуды ешқашан сұрамайды.",
    },
    "call_relative_directly": {
        "en": "Call the relative directly on a number you already know before sending anything.",
        "ru": "Перед переводом позвоните родственнику напрямую по известному вам номеру.",
        "kk": "Ақша аудармас бұрын туысқаныңызға өзіңіз білетін нөмір арқылы тікелей қоңырау шалыңыз.",
    },
    "stay_on_platform": {
        "en": "Keep communication and payment inside the marketplace.",
        "ru": "Ведите общение и оплату внутри площадки.",
        "kk": "Байланыс пен төлемді алаң ішінде жүргізіңіз.",
    },
    "insist_viewing": {
        "en": "Insist on seeing the item or property in person before paying.",
        "ru": "Настаивайте на личном осмотре товара или жилья до оплаты.",
        "kk": "Төлемес бұрын тауарды немесе тұрғын үйді өзіңіз көруді талап етіңіз.",
    },
    "verify_payee": {
        "en": "Before paying by QR, check the recipient name and amount in your bank app.",
        "ru": "Перед оплатой по QR проверьте имя получателя и сумму в приложении банка.",
        "kk": "QR арқылы төлемес бұрын банк қолданбасында алушының аты мен соманы тексеріңіз.",
    },
    "public_wifi": {
        "en": "Avoid logging in to banking over unknown Wi-Fi networks.",
        "ru": "Не входите в банк через незнакомые Wi-Fi сети.",
        "kk": "Бейтаныс Wi-Fi желілері арқылы банкке кірмеңіз.",
    },
    "check_sender_address": {
        "en": "Look at the full sender address, not just the display name.",
        "ru": "Смотрите на полный адрес отправителя, а не только на имя.",
        "kk": "Тек атауға емес, жіберушінің толық мекенжайына қараңыз.",
    },
    "dont_open_attachment": {
        "en": "Do not open the attachment; ask the sender through another channel.",
        "ru": "Не открывайте вложение; уточните у отправителя по другому каналу.",
        "kk": "Тіркемені ашпаңыз; жіберушіден басқа арна арқылы нақтылаңыз.",
    },
    "report_fraud": {
        "en": "If you lost money: block your card via the bank immediately and report to the police (102).",
        "ru": "Если вы потеряли деньги: сразу заблокируйте карту через банк и обратитесь в полицию (102).",
        "kk": "Ақша жоғалтсаңыз: картаны банк арқылы бірден бұғаттап, полицияға (102) хабарласыңыз.",
    },
    "general_low": {
        "en": "No warning signs were found in the checks performed. This is not a guarantee of safety - stay alert.",
        "ru": "В выполненных проверках признаков угрозы не найдено. Это не гарантия безопасности - сохраняйте бдительность.",
        "kk": "Орындалған тексерулерде қауіп белгілері табылмады. Бұл қауіпсіздікке кепілдік емес - сақ болыңыз.",
    },
}


def render(keys: list[str], locale: str) -> list[dict[str, str]]:
    out: list[dict[str, str]] = []
    seen: set[str] = set()
    for k in keys:
        if k in seen or k not in RECOMMENDATIONS:
            continue
        seen.add(k)
        t = RECOMMENDATIONS[k]
        out.append({"key": k, "text": t.get(locale) or t["en"]})
    return out
