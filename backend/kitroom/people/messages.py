"""Texts of e-mails in both languages. The receiver's own language is used."""

from datetime import date
from typing import Any

from django.conf import settings

from kitroom.core.mail import queue
from kitroom.people.models import User

TEXTS: dict[str, dict[str, tuple[str, str]]] = {
    "invitation": {
        "en": (
            "Set your Kitroom password",
            "Hello {name},\n\nOpen this link to set your password. It works once, for {days} days:"
            "\n{url}\n\nIf you did not expect this e-mail, tell your IT team.",
        ),
        "uk": (
            "Встановіть пароль до Kitroom",
            "Вітаємо, {name}!\n\nВідкрийте це посилання, щоб встановити пароль. Воно діє один раз "
            "протягом {days} днів:\n{url}\n\nЯкщо ви не чекали на цей лист, скажіть ІТ-відділу.",
        ),
    },
    "address_changed": {
        "en": (
            "Your Kitroom address was changed",
            "Hello {name},\n\n{actor} changed the address of your account to {new}. Nothing more "
            "will come to this one.\n\nIf this is a surprise, tell your IT team at once.",
        ),
        "uk": (
            "Адресу вашого запису в Kitroom змінено",
            "Вітаємо, {name}!\n\n{actor} змінює адресу вашого запису на {new}. На цю адресу листи "
            "більше не надходитимуть.\n\nЯкщо ви про це не знали, одразу скажіть ІТ-відділу.",
        ),
    },
    "offered": {
        "en": (
            "Confirm that you received your equipment",
            "Hello {name},\n\n{actor} handed over to you:\n{items}\n\n"
            "Please check it and confirm here:\n{url}",
        ),
        "uk": (
            "Підтвердьте, що ви отримали техніку",
            "Вітаємо, {name}!\n\n{actor} видає вам:\n{items}\n\n"
            "Перевірте та підтвердьте тут:\n{url}",
        ),
    },
    "return_received": {
        "en": (
            "Confirm that you returned {tag}",
            "Hello {name},\n\n{actor} recorded that you returned {items}.\n"
            "Please confirm, or say that something is wrong:\n{url}",
        ),
        "uk": (
            "Підтвердьте повернення {tag}",
            "Вітаємо, {name}!\n\n{actor} записує, що ви повернули {items}.\n"
            "Підтвердьте це або повідомте, що щось не так:\n{url}",
        ),
    },
    "ticket_reply": {
        "en": (
            "[#{number}] New answer: {title}",
            "Hello {name},\n\n{actor} answered in ticket #{number}.\nRead it here:\n{url}",
        ),
        "uk": (
            "[#{number}] Нова відповідь: {title}",
            "Вітаємо, {name}!\n\n{actor} відповідає в заявці №{number}.\nПрочитати:\n{url}",
        ),
    },
    "ticket_status": {
        "en": (
            "[#{number}] {status}: {title}",
            "Hello {name},\n\nTicket #{number} is now: {status}.\n{url}",
        ),
        "uk": (
            "[#{number}] {status}: {title}",
            "Вітаємо, {name}!\n\nНовий стан заявки №{number}: {status}.\n{url}",
        ),
    },
    "ticket_assigned": {
        "en": (
            "[#{number}] Assigned to you: {title}",
            "Hello {name},\n\n{actor} assigned ticket #{number} to you.\n{url}",
        ),
        "uk": (
            "[#{number}] Призначено вам: {title}",
            "Вітаємо, {name}!\n\n{actor} призначає вам заявку №{number}.\n{url}",
        ),
    },
    "ticket_overdue": {
        "en": (
            "[#{number}] Overdue: {title}",
            "Hello {name},\n\nTicket #{number} is past its deadline.\n{url}",
        ),
        "uk": (
            "[#{number}] Прострочено: {title}",
            "Вітаємо, {name}!\n\nСтрок заявки №{number} минув.\n{url}",
        ),
    },
    "leaving": {
        "en": (
            "Please return your equipment by {day}",
            "Hello {name},\n\nBefore your last day, {day}, please return:\n{items}\n\n{url}",
        ),
        "uk": (
            "Поверніть техніку до {day}",
            "Вітаємо, {name}!\n\nДо вашого останнього робочого дня, {day}, поверніть:\n{items}"
            "\n\n{url}",
        ),
    },
    "warranty": {
        "en": (
            "Warranties that end soon: {count}",
            "Hello {name},\n\nThe warranty ends within 30 days for:\n{items}\n\n{url}",
        ),
        "uk": (
            "Скоро закінчується гарантія, позицій: {count}",
            "Вітаємо, {name}!\n\nПротягом 30 днів закінчується гарантія на:\n{items}\n\n{url}",
        ),
    },
}

STATUS_WORDS = {
    "en": {
        "new": "New",
        "in_progress": "In progress",
        "waiting": "Waiting for you",
        "resolved": "Resolved",
        "closed": "Closed",
        "cancelled": "Cancelled",
    },
    "uk": {
        "new": "Нова",
        "in_progress": "У роботі",
        "waiting": "Чекаємо на вас",
        "resolved": "Вирішено",
        "closed": "Закрито",
        "cancelled": "Скасовано",
    },
}


def write(
    kind: str, person: User, path: str, *, dedupe_key: str | None = None, **data: Any
) -> None:
    """Puts one e-mail in the queue. People whose access has ended get nothing."""
    if not person.is_active:
        return
    language = person.language if person.language in TEXTS[kind] else "en"
    subject, body = TEXTS[kind][language]
    if "status" in data:
        data["status"] = STATUS_WORDS[language][data["status"]]
    for key, value in data.items():
        if isinstance(value, date):
            data[key] = value.strftime("%d.%m.%Y" if language == "uk" else "%d %B %Y")
    values = {"name": person.full_name, "url": f"{settings.PUBLIC_URL}{path}", **data}
    queue(
        to=person.email,
        subject=subject.format(**values),
        body=body.format(**values),
        dedupe_key=dedupe_key,
    )
