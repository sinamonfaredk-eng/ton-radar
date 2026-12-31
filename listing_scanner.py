
import re
from datetime import datetime, timezone

import requests

from config import REQUEST_TIMEOUT


BYBIT_API = "https://api.bybit.com/v5/announcements/index"

LISTING_TERMS = [
    "will list",
    "new listing",
    "now listed",
    "spot trading",
    "trading will start",
    "available for trading",
    "listing announcement",
]

TON_TERMS = [
    "ton network",
    "the open network",
    "toncoin",
    "ton blockchain",
    "ton chain",
    "jetton",
]


def contains_term(text, terms):
    text = text.lower()

    return any(
        term in text
        for term in terms
    )


def is_ton_listing_related(text):
    text = text.lower()

    has_ton_reference = contains_term(
        text,
        TON_TERMS
    )

    has_listing_reference = contains_term(
        text,
        LISTING_TERMS
    )

    return has_ton_reference and has_listing_reference


def extract_symbol(text):
    patterns = [
        r"\(([A-Z0-9]{2,15})\)",
        r"\b([A-Z0-9]{2,12})/USDT\b",
        r"\b([A-Z0-9]{2,12})USDT\b",
    ]

    for pattern in patterns:
        match = re.search(pattern, text)

        if match:
            return match.group(1)

    return None


def fetch_bybit_announcements():
    response = requests.get(
        BYBIT_API,
        params={
            "locale": "en-US",
            "page": 1,
            "limit": 50,
        },
        timeout=REQUEST_TIMEOUT
    )

    response.raise_for_status()

    data = response.json()

    if data.get("retCode") != 0:
        raise RuntimeError(
            "Bybit API error: "
            + str(data.get("retMsg"))
        )

    result = data.get("result", {})

    return result.get("list", [])


def scan_bybit_listings():
    announcements = fetch_bybit_announcements()

    projects = []

    for item in announcements:
        title = item.get("title", "")
        description = item.get("description", "")

        content = f"{title} {description}"

        if not is_ton_listing_related(content):
            continue

        symbol = extract_symbol(title)

        timestamp = item.get("dateTimestamp")

        published = ""

        if timestamp:
            published = datetime.fromtimestamp(
                timestamp / 1000,
                tz=timezone.utc
            ).isoformat()

        projects.append({
            "project_name": title,
            "token_symbol": symbol or "UNKNOWN",
            "contract_address": None,
            "website": "",
            "telegram": "",
            "source": "Bybit Official Announcements",
            "listing_exchange": "Bybit",
            "launch_date": published,
            "status": "unverified_listing",
            "risk_flags": [
                "Official exchange announcement detected",
                "TON project association needs verification"
            ],
            "article_url": item.get("url", ""),
            "description": description,
        })

    return projects


def scan_all_listings():
    errors = {}

    try:
        projects = scan_bybit_listings()

        return projects, errors

    except Exception as error:
        errors["Bybit"] = str(error)

        return [], errors
