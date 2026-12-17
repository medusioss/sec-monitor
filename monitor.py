import json
import os
from pathlib import Path

import requests
from playwright.sync_api import sync_playwright

URL = "https://eservices.ju.edu.jo/courseQuery/Default.aspx"
BOT_TOKEN = os.environ["BOT_TOKEN"]
CHAT_ID = os.environ["CHAT_ID"]
STATE_FILE = Path("state.json")

TARGETS = {
    "1902310-2": {
        "code": "1902310",
        "section": "2",
        "name": "أطر تطوير المحمول",
    },
    "1902351-1": {
        "code": "1902351",
        "section": "1",
        "name": "الوسائط المتعددة",
    },
    "1905320-2": {
        "code": "1905320",
        "section": "2",
        "name": "الذكاء الاصطناعي",
    },
    "3420101-7": {
        "code": "3420101",
        "section": "7",
        "name": "الريادة والابتكار والقيادة",
    },
    "3202104-3": {
        "code": "3202104",
        "section": "3",
        "name": "مهارات التواصل والمهارات الناعمة باللغة الإنجليزية",
    },
    "3202104-30": {
        "code": "3202104",
        "section": "30",
        "name": "مهارات التواصل والمهارات الناعمة باللغة الإنجليزية",
    },
    "3202104-31": {
        "code": "3202104",
        "section": "31",
        "name": "مهارات التواصل والمهارات الناعمة باللغة الإنجليزية",
    },
}


def send_telegram(message):
    response = requests.post(
        f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage",
        data={"chat_id": CHAT_ID, "text": message},
        timeout=20,
    )
    response.raise_for_status()

    result = response.json()
    if not result.get("ok"):
        raise RuntimeError(f"Telegram API error: {result}")


def load_state():
    if not STATE_FILE.exists():
        return None

    with STATE_FILE.open("r", encoding="utf-8") as file:
        return json.load(file)


def save_state(states):
    temporary_file = STATE_FILE.with_suffix(".tmp")
    with temporary_file.open("w", encoding="utf-8") as file:
        json.dump(states, file, ensure_ascii=False, indent=2)
    temporary_file.replace(STATE_FILE)


def read_courses():
    print("Opening University of Jordan website...")

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True)
        page = browser.new_page()

        try:
            page.goto(URL, wait_until="commit", timeout=60000)

            page.locator("#fac").wait_for(state="visible", timeout=60000)
            page.locator("#fac").select_option("19")
            page.wait_for_timeout(1500)

            page.locator("#sec").select_option("02")
            page.wait_for_timeout(1000)

            page.locator("#deg").select_option("0")
            page.wait_for_timeout(1000)

            page.locator("#Button4").click()
            page.wait_for_load_state("domcontentloaded")
            page.wait_for_timeout(4000)

            page.locator("select[name='Grd_length']").select_option("100")
            page.wait_for_timeout(2000)

            headers = page.locator("table thead tr").first.locator("th").all_inner_texts()
            section_indexes = [
                index
                for index, header in enumerate(headers)
                if "الشعبة" in header.strip()
            ]

            if len(section_indexes) != 1:
                raise RuntimeError(
                    f"Could not identify section column. Headers: {headers}"
                )

            section_index = section_indexes[0]
            current_states = {}

            for key, target in TARGETS.items():
                code = target["code"]
                section = target["section"]

                search_box = page.locator("input[type='search']").first
                search_box.fill(code)
                page.wait_for_timeout(1000)

                rows = page.locator("table tbody tr")
                matches = []

                for row_index in range(rows.count()):
                    row = rows.nth(row_index)
                    cells = [
                        " ".join(cell.inner_text().split())
                        for cell in row.locator("td").all()
                    ]

                    if code not in cells:
                        continue

                    if section_index >= len(cells):
                        continue

                    if cells[section_index] != section:
                        continue

                    is_open = row.locator(".status-badge-open").count()
                    is_closed = row.locator(".status-badge-closed").count()

                    if is_open == 1 and is_closed == 0:
                        matches.append("open")
                    elif is_closed == 1 and is_open == 0:
                        matches.append("closed")
                    else:
                        raise RuntimeError(f"Unknown status for {key}")

                if len(matches) != 1:
                    raise RuntimeError(
                        f"Expected exactly one row for {key}; found {len(matches)}"
                    )

                current_states[key] = matches[0]
                print(f"{key}: {matches[0]}")

            if len(current_states) != 7:
                raise RuntimeError("Not all seven target sections were checked.")

            return current_states

        finally:
            browser.close()


def main():
    previous_states = load_state()
    current_states = read_courses()

    if previous_states is None:
        save_state(current_states)
        print("Initial states saved. No notifications sent.")
        return

    newly_opened = []

    for key, current_status in current_states.items():
        previous_status = previous_states.get(key)

        if previous_status == "closed" and current_status == "open":
            target = TARGETS[key]
            newly_opened.append(
                f"المادة: {target['name']}\n"
                f"رقم المادة: {target['code']}\n"
                f"الشعبة: {target['section']}"
            )

    if newly_opened:
        message = "🎉 شعبة أصبحت مفتوحة!\n\n" + "\n\n".join(newly_opened)
        send_telegram(message)
        print("Telegram notification sent.")
    else:
        print("No new sections opened.")

    save_state(current_states)
    print("State saved successfully.")


if __name__ == "__main__":
    main()
