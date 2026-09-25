"""
===============================================================================
Seed Script for University Marketplace Listings
===============================================================================

Описание:
    Скрипт для заполнения базы данных тестовыми объявлениями (листингами)
    через HTTP REST API FastAPI бэкенда (`POST /api/v1/items`).

Требования:
    Python 3.8+
    Зависимости: requests (pip install requests)

Аутентификация:
    По умолчанию скрипт логинится по очереди как каждый РЕАЛЬНЫЙ аккаунт из
    --emails (по умолчанию два: seller@test.marketplace.dev и
    buyer@test.marketplace.dev) через тот же email-OTP флоу, что и мобильное
    приложение (send_email_otp -> verify_email_otp -> обмен customToken на
    idToken). Для test-domain адресов бэкенд всегда принимает код 123456, так
    что письмо реально не отправляется. Благодаря этому в приложение потом
    можно зайти под тем же email и увидеть/отредактировать созданные листинги
    — в отличие от старого --token mock-seller, который создавал листинги на
    несуществующий для приложения аккаунт seller@ucentralasia.org (без
    настоящего Firebase-пользователя за токеном, зайти под ним нельзя).

    SEED_ITEMS делится поровну между аккаунтами из --emails (при 2 аккаунтах
    и 30 items — по 15 листингов на каждого).

Инструкция по запуску:

1. Обычный запуск (15 листингов на seller@, 15 на buyer@, отправка на прод):
   python scripts/seed_listings.py

2. Другой набор аккаунтов или base URL:
   python scripts/seed_listings.py --base-url http://localhost:8000 \
       --emails buyer1@test.marketplace.dev,buyer2@test.marketplace.dev

3. Тестовый прогон (Dry Run — логирование данных без реальных HTTP-запросов):
   python scripts/seed_listings.py --dry-run

4. Продвинутый режим: пропустить логин и создать ВСЕ items под одним готовым
   Bearer-токеном (например mock-seller на локальном сервере с
   ENVIRONMENT=local) — без разделения между аккаунтами:
   python scripts/seed_listings.py --token mock-seller

Параметры CLI:
    --base-url  Базовый URL бэкенда (по умолчанию: https://marketplace-backend-exfdfzcmaa-uc.a.run.app)
    --emails    Список test-domain аккаунтов через запятую, между которыми делятся
                листинги (по умолчанию: seller@test.marketplace.dev,buyer@test.marketplace.dev)
    --token     Продвинутый режим: готовый Bearer токен для ВСЕХ items вместо логина по --emails
    --dry-run   Симуляция создания без реальных HTTP-запросов (и без логина)
===============================================================================
"""

import argparse
import sys
from typing import Any, Dict, List

import requests
from _test_login import login_with_test_email

if sys.stdout.encoding.lower() != "utf-8":
    sys.stdout.reconfigure(encoding="utf-8")

SEED_ITEMS: List[Dict[str, Any]] = [
    # 1. Books / No description / No photos
    {
        "title": "Calculus 1-2 Lecture Notes (Full Semester)",
        "description": None,
        "price": 4.0,
        "images": [],
        "category": "Other",
    },
    # 2. Home Appliances / Long description / 3 photos
    {
        "title": "Midea 20L Compact Microwave",
        "description": (
            "Compact 20-liter microwave, great for a dorm room. 700W, 5 power levels, "
            "defrost setting. Excellent condition, used carefully for one semester. "
            "Glass turntable plate included."
        ),
        "price": 45.0,
        "images": [
            "https://loremflickr.com/800/600/microwave,kitchen?lock=1",
            "https://loremflickr.com/800/600/microwave,kitchen?lock=2",
            "https://loremflickr.com/800/600/microwave,kitchen?lock=3",
        ],
        "category": "Other",
    },
    # 3. Electronics / Long description / 4 photos
    {
        "title": 'LG 24" Full HD 75Hz Monitor',
        "description": (
            "LG 24MK600M monitor for gaming or office use. IPS panel, crisp colors, thin bezels. "
            "1920x1080 resolution, 75Hz refresh rate, AMD FreeSync support. "
            "Ports: 2x HDMI, VGA, 3.5mm audio out. No dead pixels or light bleed. "
            "HDMI cable and power adapter included."
        ),
        "price": 110.0,
        "images": [
            "https://loremflickr.com/800/600/monitor,computer?lock=1",
            "https://loremflickr.com/800/600/monitor,computer?lock=2",
            "https://loremflickr.com/800/600/monitor,computer?lock=3",
            "https://loremflickr.com/800/600/monitor,computer?lock=4",
        ],
        "category": "Other",
    },
    # 4. Books / Short description / 1 photo
    {
        "title": "Calculus: Early Transcendentals, 8th Ed. (Stewart)",
        "description": "Original Stewart textbook for calculus courses. Good condition, some pencil notes inside.",
        "price": 15.0,
        "images": [
            "https://loremflickr.com/800/600/textbook,math?lock=1",
        ],
        "category": "Other",
    },
    # 5. Furniture / Long description / 2 photos
    {
        "title": "Ergonomic Office Chair",
        "description": (
            "Comfortable ergonomic chair with mesh backrest. Great for long study or coding sessions. "
            "Height adjustment (gas lift works perfectly), tilt mechanism and armrests all in order. "
            "Minor wear on the seat cushion, doesn't affect function."
        ),
        "price": 35.0,
        "images": [
            "https://loremflickr.com/800/600/office,chair?lock=1",
            "https://loremflickr.com/800/600/office,chair?lock=2",
        ],
        "category": "Other",
    },
    # 6. Transport / Long description / 5 photos
    {
        "title": "Xiaomi Mi Electric Scooter 1S",
        "description": (
            "Great city electric scooter for quick trips between campus and the dorm. "
            "Range up to 18 miles, top speed 15 mph. Mileage: 280 miles. "
            "Tubeless rear tire installed (puncture resistant). Charger and spare inner tube included."
        ),
        "price": 260.0,
        "images": [
            "https://loremflickr.com/800/600/electric,scooter?lock=1",
            "https://loremflickr.com/800/600/electric,scooter?lock=2",
            "https://loremflickr.com/800/600/electric,scooter?lock=3",
            "https://loremflickr.com/800/600/electric,scooter?lock=4",
            "https://loremflickr.com/800/600/electric,scooter?lock=5",
        ],
        "category": "Other",
    },
    # 7. Clothing / Short description / 1 photo
    {
        "title": "Oversized University Hoodie (Size L)",
        "description": "Warm 320gsm hoodie, 80% cotton. Worn a couple of times, size L (fits oversized).",
        "price": 18.0,
        "images": [
            "https://loremflickr.com/800/600/hoodie,sweatshirt?lock=1",
        ],
        "category": "Other",
    },
    # 8. Services / Long description / No photos
    {
        "title": "IELTS Prep / English Tutoring (C1 level)",
        "description": (
            "One-on-one English lessons and IELTS Academic prep. "
            "My personal IELTS score is 8.0. I'll help with Speaking, Writing (Task 1 & 2), "
            "go through Listening/Reading question types, and fix grammar gaps. "
            "Lessons online or at the campus library."
        ),
        "price": 10.0,
        "images": [],
        "category": "Other",
    },
    # 9. Food / Short description / 1 photo
    {
        "title": "Homemade Pirozhki and Belyashi (min. order 5 pcs)",
        "description": (
            "Fresh homemade pastries with potato, meat, or cabbage filling. Delivery to campus or pickup from Dorm 2."
        ),
        "price": 1.0,
        "images": [
            "https://loremflickr.com/800/600/pastry,baking?lock=1",
        ],
        "category": "Food",
    },
    # 10. Hobby / Short description / 3 photos
    {
        "title": "Monopoly Board Game (Classic Edition)",
        "description": (
            "Complete set with all cards, tokens, and money. Played about 3 times with friends, like-new condition."
        ),
        "price": 12.0,
        "images": [
            "https://loremflickr.com/800/600/boardgame,monopoly?lock=1",
            "https://loremflickr.com/800/600/boardgame,monopoly?lock=2",
            "https://loremflickr.com/800/600/boardgame,monopoly?lock=3",
        ],
        "category": "Other",
    },
    # 11. Electronics / Short description / 2 photos
    {
        "title": "Redragon Kumara K552 Mechanical Keyboard",
        "description": (
            "TKL mechanical keyboard with Outemu Red switches. Customizable RGB backlight, keycaps show no wear."
        ),
        "price": 28.0,
        "images": [
            "https://loremflickr.com/800/600/mechanical,keyboard?lock=1",
            "https://loremflickr.com/800/600/mechanical,keyboard?lock=2",
        ],
        "category": "Other",
    },
    # 12. Electronics / No description / No photos
    {
        "title": "SanDisk 64GB USB 3.0 Flash Drive",
        "description": None,
        "price": 6.0,
        "images": [],
        "category": "Other",
    },
    # 13. Furniture / Short description / 1 photo
    {
        "title": "IKEA TERTIAL Desk Lamp (Black)",
        "description": "Classic clamp-on desk lamp (attaches to the edge of a desk). Includes a 4000K LED bulb.",
        "price": 10.0,
        "images": [
            "https://loremflickr.com/800/600/desk,lamp?lock=1",
        ],
        "category": "Other",
    },
    # 14. Electronics / Long description / 4 photos
    {
        "title": "Sony WH-1000XM4 Headphones (Black)",
        "description": (
            "Top-tier over-ear headphones with active noise cancellation (ANC). "
            "A must-have for studying in a noisy library or coffee shop. LDAC support, "
            "up to 30 hours of battery life. Includes carrying case, AUX cable, and airplane adapter. "
            "Ear cushions in good condition."
        ),
        "price": 220.0,
        "images": [
            "https://loremflickr.com/800/600/headphones,sony?lock=1",
            "https://loremflickr.com/800/600/headphones,sony?lock=2",
            "https://loremflickr.com/800/600/headphones,sony?lock=3",
            "https://loremflickr.com/800/600/headphones,sony?lock=4",
        ],
        "category": "Other",
    },
    # 15. Home Appliances / Short description / 1 photo
    {
        "title": "Tefal 1.7L Electric Kettle",
        "description": "Fast stainless steel disc kettle. Auto shut-off when boiling, boil-dry protection.",
        "price": 15.0,
        "images": [
            "https://loremflickr.com/800/600/electric,kettle?lock=1",
        ],
        "category": "Other",
    },
    # 16. Services / Long description / No photos
    {
        "title": "Laptop Repair & Cleaning / Thermal Paste Replacement",
        "description": (
            "Laptop maintenance service (PC & Mac): "
            "dust cleaning, thermal paste replacement (Arctic MX-4 / Honeywell PTM7950), "
            "RAM and SSD upgrades, Windows / Linux installation, virus removal. "
            "3+ years of experience. Fast and careful, right on campus."
        ),
        "price": 12.0,
        "images": [],
        "category": "Other",
    },
    # 17. Transport / Long description / 4 photos
    {
        "title": 'Stern Motion 2.0 Mountain Bike (29" wheels)',
        "description": (
            'Reliable hardtail with 29-inch wheels, frame size L (19"). '
            "Hydraulic disc brakes, Shimano 3x8 drivetrain, "
            "lockout suspension fork. Rides great on both pavement and dirt. "
            "Serviced at the start of the season."
        ),
        "price": 190.0,
        "images": [
            "https://loremflickr.com/800/600/mountain,bike?lock=1",
            "https://loremflickr.com/800/600/mountain,bike?lock=2",
            "https://loremflickr.com/800/600/mountain,bike?lock=3",
            "https://loremflickr.com/800/600/mountain,bike?lock=4",
        ],
        "category": "Other",
    },
    # 18. Furniture / No description / 1 photo
    {
        "title": "Potted Plant (Ficus Benjamina)",
        "description": None,
        "price": 7.0,
        "images": [
            "https://loremflickr.com/800/600/ficus,plant?lock=1",
        ],
        "category": "Other",
    },
    # 19. Clothing / Long description / 3 photos
    {
        "title": "Thule Crossover 25L City Backpack",
        "description": (
            'High-quality technical backpack from Thule. Padded laptop compartment fits up to 15.6", '
            "impact-resistant SafeZone pocket for sunglasses and phone, water-repellent material. "
            "Plenty of organizer pockets. Condition 9/10."
        ),
        "price": 48.0,
        "images": [
            "https://loremflickr.com/800/600/backpack,thule?lock=1",
            "https://loremflickr.com/800/600/backpack,thule?lock=2",
            "https://loremflickr.com/800/600/backpack,thule?lock=3",
        ],
        "category": "Other",
    },
    # 20. Services / Short description / No photos
    {
        "title": "Python / FastAPI / Postgres Tutoring",
        "description": (
            "I'll help with lab assignments, course projects, and debugging (Python, SQL, Git). One-hour session."
        ),
        "price": 15.0,
        "images": [],
        "category": "Other",
    },
    # 21. Food / Long description / 2 photos
    {
        "title": "Homemade New York Cheesecake (whole, ~2.5 lbs)",
        "description": (
            "I bake classic New York cheesecakes with real cream cheese (no semolina or farmer's cheese). "
            "Crisp shortcrust base and a smooth, creamy texture. Perfect for a birthday or a get-together. "
            "Order 24 hours in advance."
        ),
        "price": 16.0,
        "images": [
            "https://loremflickr.com/800/600/cheesecake,dessert?lock=1",
            "https://loremflickr.com/800/600/cheesecake,dessert?lock=2",
        ],
        "category": "Food",
    },
    # 22. Electronics / Long description / 5 photos
    {
        "title": "Apple MacBook Air M1 8/256GB Space Gray",
        "description": (
            "Laptop in excellent technical and cosmetic condition. "
            "Battery health 89% (lasts 12-14 hours of active use). "
            "Never opened or repaired. Full kit included: original box, "
            "30W USB-C charger, and cable."
        ),
        "price": 700.0,
        "images": [
            "https://loremflickr.com/800/600/macbook,laptop?lock=1",
            "https://loremflickr.com/800/600/macbook,laptop?lock=2",
            "https://loremflickr.com/800/600/macbook,laptop?lock=3",
            "https://loremflickr.com/800/600/macbook,laptop?lock=4",
            "https://loremflickr.com/800/600/macbook,laptop?lock=5",
        ],
        "category": "Other",
    },
    # 23. Clothing / Long description / 3 photos
    {
        "title": "Nike Air Force 1 '07 Sneakers (EU 42)",
        "description": (
            "Classic white leather Air Force 1s. Authentic (open to any checks). "
            "Worn a few times for events, sole is clean with minimal creasing. "
            "Selling because the size didn't quite work out."
        ),
        "price": 55.0,
        "images": [
            "https://loremflickr.com/800/600/sneakers,shoes?lock=1",
            "https://loremflickr.com/800/600/sneakers,shoes?lock=2",
            "https://loremflickr.com/800/600/sneakers,shoes?lock=3",
        ],
        "category": "Other",
    },
    # 24. Furniture / Short description / 2 photos
    {
        "title": "Student Cookware Set (Pot, Pan, Plates)",
        "description": "Ready-to-go kitchen set for a student: 3L deep pot, 24cm non-stick pan, 2 plates and mugs.",
        "price": 20.0,
        "images": [
            "https://loremflickr.com/800/600/cookware,kitchen?lock=1",
            "https://loremflickr.com/800/600/cookware,kitchen?lock=2",
        ],
        "category": "Other",
    },
    # 25. Hobby / Long description / 4 photos
    {
        "title": "Yamaha F310 Acoustic Guitar",
        "description": (
            "The legendary dreadnought acoustic guitar. Deep, rich sound, "
            "low string action (won't hurt your fingers). New D'Addario 11-52 strings installed. "
            "Includes a padded gig bag, picks, and a truss rod wrench."
        ),
        "price": 130.0,
        "images": [
            "https://loremflickr.com/800/600/acoustic,guitar?lock=1",
            "https://loremflickr.com/800/600/acoustic,guitar?lock=2",
            "https://loremflickr.com/800/600/acoustic,guitar?lock=3",
            "https://loremflickr.com/800/600/acoustic,guitar?lock=4",
        ],
        "category": "Other",
    },
    # 26. Clothing / No description / No photos
    {
        "title": "Alpine PartyPlug Noise-Reducing Earplugs",
        "description": None,
        "price": 9.0,
        "images": [],
        "category": "Other",
    },
    # 27. Electronics / Short description / 1 photo
    {
        "title": "Adjustable Aluminum Laptop Stand",
        "description": "Foldable metal stand with 6 tilt levels. Improves laptop cooling.",
        "price": 11.0,
        "images": [
            "https://loremflickr.com/800/600/laptop,stand?lock=1",
        ],
        "category": "Other",
    },
    # 28. Books / Short description / 3 photos
    {
        "title": "Marvel Comics (Spider-Man 5-Volume Set)",
        "description": "Hardcover graphic novel series. Like-new condition, read once.",
        "price": 24.0,
        "images": [
            "https://loremflickr.com/800/600/comics,marvel?lock=1",
            "https://loremflickr.com/800/600/comics,marvel?lock=2",
            "https://loremflickr.com/800/600/comics,marvel?lock=3",
        ],
        "category": "Other",
    },
    # 29. Home Appliances / Long description / 2 photos
    {
        "title": "Polaris PCM 1535E Espresso Machine",
        "description": (
            "Semi-automatic espresso machine with 15-bar pressure. Makes great espresso "
            "and has a manual steam wand for frothing milk. "
            "1.8L water tank. Descaled and ready to use."
        ),
        "price": 62.0,
        "images": [
            "https://loremflickr.com/800/600/espresso,coffeemachine?lock=1",
            "https://loremflickr.com/800/600/espresso,coffeemachine?lock=2",
        ],
        "category": "Other",
    },
    # 30. Hobby / Short description / 2 photos
    {
        "title": "Adjustable Dumbbell Set (2x10 kg)",
        "description": (
            "Pair of adjustable rubber-coated dumbbells. Plates: 4x2.5kg, 4x1.25kg. No rattling, floor-safe."
        ),
        "price": 44.0,
        "images": [
            "https://loremflickr.com/800/600/dumbbells,gym?lock=1",
            "https://loremflickr.com/800/600/dumbbells,gym?lock=2",
        ],
        "category": "Other",
    },
]


def seed_listings(base_url: str, token: str, items: List[Dict[str, Any]] = SEED_ITEMS, dry_run: bool = False) -> None:
    endpoint = f"{base_url.rstrip('/')}/api/v1/items"
    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json",
    }

    total_count = len(items)
    success_count = 0
    fail_count = 0

    print("=" * 70)
    print(f"🚀 Starting test listing generation ({total_count} items)")
    print(f"📍 Endpoint:   {endpoint}")
    print(f"🔑 Token:      Bearer {token[:24]}..." if len(token) > 24 else f"🔑 Token:      Bearer {token}")
    print(f"⚡ Mode:       {'DRY RUN (no HTTP requests)' if dry_run else 'LIVE (sending requests)'}")
    print("=" * 70)

    for index, item in enumerate(items, start=1):
        payload = {
            "title": item["title"],
            "description": item["description"],
            "price": item["price"],
            "images": item["images"],
            "category": item["category"],
        }

        if dry_run:
            print(
                f"[{index}/{total_count}] [DRY-RUN] Would create: '{payload['title']}' "
                f"(${payload['price']}, Category: '{payload['category']}', Images: {len(payload['images'])})"
            )
            success_count += 1
            continue

        try:
            response = requests.post(endpoint, json=payload, headers=headers, timeout=10)
            if response.status_code == 201:
                res_data = response.json()
                item_id = res_data.get("id", "N/A")
                print(f"✅ [{index}/{total_count}] Created: '{payload['title']}' | ID: {item_id}")
                success_count += 1
            else:
                print(
                    f"❌ [{index}/{total_count}] HTTP error {response.status_code} "
                    f"for '{payload['title']}': {response.text}"
                )
                fail_count += 1
        except Exception as err:
            print(f"⚠️ [{index}/{total_count}] Request failed for '{payload['title']}': {err}")
            fail_count += 1

    print("=" * 70)
    print(f"📊 Summary: {success_count}/{total_count} succeeded, {fail_count} failed")
    print("=" * 70)


def main():
    parser = argparse.ArgumentParser(description="Script for seeding the database with test listings.")
    parser.add_argument(
        "--base-url",
        default="https://marketplace-backend-exfdfzcmaa-uc.a.run.app",
        help="FastAPI backend base URL (default: deployed Cloud Run backend)",
    )
    parser.add_argument(
        "--emails",
        default="seller@test.marketplace.dev,buyer@test.marketplace.dev",
        help=(
            "Comma-separated test-domain accounts to log in as; SEED_ITEMS is split evenly "
            "across them so each one ends up owning its own share of listings "
            "(default: seller@test.marketplace.dev,buyer@test.marketplace.dev)"
        ),
    )
    parser.add_argument(
        "--token",
        default=None,
        help="Advanced: skip --emails login and create all items under this single raw Bearer token instead",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Simulate without sending real HTTP requests (skips login too)",
    )

    args = parser.parse_args()

    if args.token:
        seed_listings(base_url=args.base_url, token=args.token, items=SEED_ITEMS, dry_run=args.dry_run)
        return

    emails = [e.strip() for e in args.emails.split(",") if e.strip()]
    chunks = [SEED_ITEMS[i :: len(emails)] for i in range(len(emails))]

    for email, chunk in zip(emails, chunks):
        if args.dry_run:
            token = "dry-run-placeholder"
        else:
            print(f"🔐 Logging in as {email} via email OTP...")
            token = login_with_test_email(email)
            print("✅ Logged in.")

        print(f"👤 Seeding {len(chunk)} listing(s) as {email}")
        seed_listings(base_url=args.base_url, token=token, items=chunk, dry_run=args.dry_run)


if __name__ == "__main__":
    main()
