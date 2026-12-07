"""Texts of the account e-mails, in the language the person used on the site."""

from __future__ import annotations

_RESET = {
    "kk": (
        "ScamShield KZ: құпиясөзді қалпына келтіру",
        "Сәлеметсіз бе!\n\nScamShield KZ аккаунтыңыздың құпиясөзін қалпына келтіру сұралды.\n"
        "Жаңа құпиясөз орнату үшін {minutes} минут ішінде мына сілтемені ашыңыз:\n\n{link}\n\n"
        "Егер бұны сіз сұрамаған болсаңыз, бұл хатты елемеңіз: құпиясөзіңіз өзгермейді.",
    ),
    "ru": (
        "ScamShield KZ: восстановление пароля",
        "Здравствуйте!\n\nДля вашего аккаунта ScamShield KZ запросили восстановление пароля.\n"
        "Чтобы задать новый пароль, откройте ссылку в течение {minutes} минут:\n\n{link}\n\n"
        "Если вы этого не запрашивали, просто проигнорируйте письмо: пароль останется прежним.",
    ),
    "en": (
        "ScamShield KZ: reset your password",
        "Hello!\n\nSomeone asked to reset the password of your ScamShield KZ account.\n"
        "To set a new password, open this link within {minutes} minutes:\n\n{link}\n\n"
        "If it wasn't you, ignore this email: your password stays the same.",
    ),
}

_CHANGED = {
    "kk": (
        "ScamShield KZ: құпиясөз өзгертілді",
        "Сәлеметсіз бе!\n\nScamShield KZ аккаунтыңыздың құпиясөзі жаңа ғана өзгертілді, "
        "барлық құрылғылардағы сеанстар жабылды.\n\n"
        "Егер мұны сіз жасамаған болсаңыз, сайттағы «Құпиясөзді ұмыттыңыз ба?» арқылы құпиясөзді қайта орнатыңыз.",
    ),
    "ru": (
        "ScamShield KZ: пароль изменён",
        "Здравствуйте!\n\nПароль вашего аккаунта ScamShield KZ только что изменён, "
        "сеансы на всех устройствах завершены.\n\n"
        "Если это были не вы, сразу восстановите пароль через «Забыли пароль?» на сайте.",
    ),
    "en": (
        "ScamShield KZ: your password was changed",
        "Hello!\n\nThe password of your ScamShield KZ account was just changed, "
        "and you were signed out on all devices.\n\n"
        "If it wasn't you, reset your password right away with “Forgot password?” on the site.",
    ),
}


def reset_email(locale: str, link: str, minutes: int) -> tuple[str, str]:
    subject, body = _RESET.get(locale, _RESET["ru"])
    return subject, body.format(link=link, minutes=minutes)


def password_changed_email(locale: str) -> tuple[str, str]:
    return _CHANGED.get(locale, _CHANGED["ru"])
