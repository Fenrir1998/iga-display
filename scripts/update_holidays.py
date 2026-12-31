
import os
import json
import re
import datetime
import pathlib
import urllib.request
import urllib.error
import time

ROOT = pathlib.Path(__file__).resolve().parents[1]
FILE = ROOT / "holidays.json"

URL = (
    "https://internalapi.bahrainbourse.com"
    "/api/data/GetHolidays?variationTitle=en"
)

SOURCE = (
    "https://bahrainbourse.com/en/Corporate%20Profile/"
    "AboutUs/Pages/Official-Holidays.aspx"
)

TRANSLATIONS = {
    "New Year's Day": "رأس السنة الميلادية",
    "Eid Al Fitr": "عيد الفطر",
    "Labour Day": "عيد العمل",
    "Eid Al Adha": "عيد الأضحى",
    "Day of Pledge and Loyalty": "يوم العهد والولاء",
    "Al Hijra New Year": "رأس السنة الهجرية",
    "Ashoora": "عاشوراء",
    "Prophet's Birthday": "المولد النبوي",
    "National Day": "اليوم الوطني",
}


def fetch_holidays():
    token = os.environ.get("BBOURSE_API_KEY", "").strip()

    if not token:
        raise RuntimeError("BBOURSE_API_KEY secret is missing")

    if token.lower().startswith("bearer "):
        token = token[7:].strip()

    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/json",
        "Content-Type": "application/json; charset=utf-8",
        "User-Agent": "iGA-Display-HolidaySync/1.0",
    }

    request = urllib.request.Request(URL, headers=headers)

    for attempt in range(1, 4):
        try:
            print(f"API request: attempt {attempt}/3")

            with urllib.request.urlopen(
                request, timeout=40
            ) as response:
                print(f"HTTP status: {response.status}")
                return json.loads(response.read().decode("utf-8"))

        except urllib.error.HTTPError as error:
            print(f"HTTP error: {error.code}")

            if error.code in (401, 403):
                raise RuntimeError(
                    "API access denied. Verify authorization."
                ) from None

            if error.code != 429 and error.code < 500:
                raise

            if attempt == 3:
                raise

        except (urllib.error.URLError, TimeoutError):
            if attempt == 3:
                raise

        time.sleep(attempt * 5)


def parse_holidays(payload, old):
    if payload.get("status") != 1:
        raise ValueError("API returned an unsuccessful status")

    records = payload.get("data")

    if not isinstance(records, list) or not records:
        raise ValueError("API returned no holiday records")

    translations = {
        key.casefold(): value
        for key, value in TRANSLATIONS.items()
    }

    translations.update({
        h["en"].casefold(): h["ar"]
        for h in old
        if h.get("ar")
    })

    result = []

    for item in records:
        name = re.sub(
            r"\s*-\s*14\d{2}\s*$",
            "",
            item["title"]
        ).strip()

        raw_dates = re.findall(
            r"\b\d{1,2}\s+[A-Za-z]+\s+20\d{2}\b",
            item.get("desc") or ""
        )

        if not raw_dates or not name:
            raise ValueError("Incomplete holiday record")

        days = sorted({
            datetime.datetime.strptime(
                date, "%d %B %Y"
            ).date().isoformat()
            for date in raw_dates
        })

        year = str(item.get("startDate", ""))

        if any(day[:4] != year for day in days):
            raise ValueError(f"Calendar year mismatch: {name}")

        tentative = item.get("isSubjectToChange")

        if not isinstance(tentative, bool):
            raise ValueError(f"Invalid holiday status: {name}")

        result.append({
            "en": name,
            "ar": translations.get(name.casefold(), ""),
            "d": days[0],
            "end": days[-1],
            "tentative": tentative,
        })

        print(f"Validated: {name} | {days[0]} to {days[-1]}")

    if len(result) < 5:
        raise ValueError("Incomplete holiday calendar")

    if not any(
        h["en"].casefold() == "national day"
        for h in result
    ):
        raise ValueError("National Day missing from calendar")

    return sorted(result, key=lambda h: h["d"])


def main():
    old = json.loads(FILE.read_text(encoding="utf-8"))

    payload = fetch_holidays()
    new = parse_holidays(payload, old["holidays"])

    years = {h["d"][:4] for h in new}

    merged = sorted(
        [
            h for h in old["holidays"]
            if h["d"][:4] not in years
        ] + new,
        key=lambda h: h["d"]
    )

    updated = {
        "source": SOURCE,
        "holidays": merged,
    }

    if updated == old:
        print("Calendar is already up to date.")
        return

    temporary = FILE.with_suffix(".tmp")

    temporary.write_text(
        json.dumps(
            updated,
            ensure_ascii=False,
            indent=2
        ) + "\n",
        encoding="utf-8"
    )

    temporary.replace(FILE)

    print(f"SUCCESS: {len(new)} holiday events synchronized.")
    print(f"Calendar years: {', '.join(sorted(years))}")


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        print(f"SYNC FAILED: {error}")
        print("Existing holiday calendar retained.")
        raise SystemExit(1)
