"""
===============================================================================
Delete Script for University Marketplace Listings
===============================================================================

Описание:
    Удаляет (архивирует) листинги, принадлежащие пользователю указанного
    Bearer-токена, через HTTP REST API (`DELETE /api/v1/items/{id}`).

    Примечание: DELETE /api/v1/items/{id} в бэкенде делает МЯГКОЕ удаление
    (status -> archived), а не физическое удаление строки из БД — это
    единственный способ убрать листинг, доступный через API (см.
    app/api/v1/endpoints/items.py::delete_item). Прямое подключение к
    задеплоенной Cloud SQL базе отсюда невозможно без Cloud SQL Auth Proxy,
    поэтому для удалённого бэкенда используется этот способ.

Инструкция по запуску:

1. Посмотреть, что будет удалено (ничего не меняет):
   python scripts/delete_listings.py --dry-run

2. Реально удалить (архивировать) ВСЕ листинги владельца токена:
   python scripts/delete_listings.py --yes

3. Удалить только листинги, у которых в заголовке есть подстрока
   (например, все, что создал seed_listings.py, если добавить туда маркер):
   python scripts/delete_listings.py --title-contains "Тест" --yes

4. Кастомные base URL / аккаунт:
   python scripts/delete_listings.py --base-url http://localhost:8000 --email seller@test.marketplace.dev --yes

Аутентификация:
    По умолчанию скрипт логинится как --email (по умолчанию
    seller@test.marketplace.dev) через тот же email-OTP флоу, что и
    приложение — см. scripts/seed_listings.py для деталей. --token остаётся
    как продвинутый способ передать готовый Bearer токен напрямую.

Параметры CLI:
    --base-url        Базовый URL бэкенда (по умолчанию: деплой на Cloud Run)
    --email            Test-domain аккаунт, чьи листинги удаляются (по умолчанию: seller@test.marketplace.dev)
    --token            Продвинутый режим: готовый Bearer токен вместо логина по --email
    --title-contains   Удалить только листинги, где заголовок содержит эту подстроку
    --status           Фильтр по текущему статусу листинга: active|archived|sold (по умолчанию: active)
    --yes              Обязателен для реального удаления (иначе только просмотр/dry-run)
    --dry-run          То же самое, что отсутствие --yes: только показать, что было бы удалено
===============================================================================
"""

import argparse
import sys

import requests
from _test_login import login_with_test_email

if sys.stdout.encoding.lower() != "utf-8":
    sys.stdout.reconfigure(encoding="utf-8")


def fetch_own_items(base_url: str, token: str) -> list[dict]:
    endpoint = f"{base_url.rstrip('/')}/api/v1/profiles/me"
    headers = {"Authorization": f"Bearer {token}"}
    response = requests.get(endpoint, headers=headers, timeout=15)
    response.raise_for_status()
    return response.json().get("items", [])


def delete_item(base_url: str, token: str, item_id: str) -> tuple[bool, str]:
    endpoint = f"{base_url.rstrip('/')}/api/v1/items/{item_id}"
    headers = {"Authorization": f"Bearer {token}"}
    try:
        response = requests.delete(endpoint, headers=headers, timeout=15)
        if response.status_code == 200:
            return True, "OK"
        return False, f"HTTP {response.status_code}: {response.text}"
    except Exception as err:
        return False, str(err)


def main() -> None:
    parser = argparse.ArgumentParser(description="Удаление (архивация) листингов владельца аккаунта через API.")
    parser.add_argument(
        "--base-url", default="https://marketplace-backend-exfdfzcmaa-uc.a.run.app", help="FastAPI backend base URL"
    )
    parser.add_argument(
        "--email",
        default="seller@test.marketplace.dev",
        help="Test-domain аккаунт, чьи листинги удаляются (default: seller@test.marketplace.dev)",
    )
    parser.add_argument("--token", default=None, help="Продвинутый режим: готовый Bearer токен вместо --email")
    parser.add_argument(
        "--title-contains", default=None, help="Удалить только листинги, где заголовок содержит эту подстроку"
    )
    parser.add_argument("--status", default="active", choices=["active", "archived", "sold", "any"])
    parser.add_argument(
        "--yes", action="store_true", help="Реально выполнить удаление (без этого флага — только просмотр)"
    )
    parser.add_argument("--dry-run", action="store_true", help="Синоним отсутствия --yes")
    args = parser.parse_args()

    execute = args.yes and not args.dry_run

    if args.token:
        token = args.token
    else:
        # Even a dry run needs a real token: it still calls GET /profiles/me
        # to list what *would* be deleted.
        print(f"🔐 Logging in as {args.email} via email OTP...")
        token = login_with_test_email(args.email)
        print("✅ Logged in.")

    print("=" * 70)
    print(f"📍 Эндпоинт:  {args.base_url}")
    print(f"🔑 Токен:     Bearer {token[:24]}..." if len(token) > 24 else f"🔑 Токен:     Bearer {token}")
    mode = "LIVE (реально удаляю)" if execute else "DRY RUN (только просмотр, для удаления добавь --yes)"
    print(f"⚡ Режим:      {mode}")
    print("=" * 70)

    try:
        items = fetch_own_items(args.base_url, token)
    except Exception as err:
        print(f"❌ Не удалось получить список листингов: {err}")
        sys.exit(1)

    if args.status != "any":
        items = [it for it in items if it.get("status") == args.status]
    if args.title_contains:
        needle = args.title_contains.lower()
        items = [it for it in items if needle in (it.get("title") or "").lower()]

    total = len(items)
    print(f"Найдено листингов для удаления: {total}")

    if total == 0:
        print("Нечего удалять.")
        return

    success_count = 0
    fail_count = 0

    for index, item in enumerate(items, start=1):
        item_id = item.get("id")
        title = item.get("title")

        if not execute:
            print(f"[{index}/{total}] [DRY-RUN] Would delete: '{title}' (id={item_id})")
            success_count += 1
            continue

        ok, message = delete_item(args.base_url, args.token, item_id)
        if ok:
            print(f"✅ [{index}/{total}] Удалено: '{title}' (id={item_id})")
            success_count += 1
        else:
            print(f"❌ [{index}/{total}] Ошибка для '{title}' (id={item_id}): {message}")
            fail_count += 1

    print("=" * 70)
    print(f"📊 Итог: успешно {success_count}/{total}, ошибок: {fail_count}")
    print("=" * 70)


if __name__ == "__main__":
    main()
