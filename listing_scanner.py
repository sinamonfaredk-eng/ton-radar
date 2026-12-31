
import feedparser
import re
from urllib.parse import urlparse

from config import REQUEST_TIMEOUT


RSS_SOURCES = [
    "https://www.binance.com/en/support/announcement/rss",
    "https://www.bybit.com/en-US/rss/announcement",
    "https://www.okx.com/feeds/announcements",
]

KEYWORDS = [
    "ton listing",
    "ton network",
    "ton ecosystem",
    "ton token",
    "the open network",
    "jetton",
    "new listing",
    "will list",
    "listing announcement",
    "trading will start",
]


def is_ton_listing_related(text):
    text = text.lower()

    ton_terms = [
        "ton",
        "toncoin",
        "the open network",
        "jetton",
    ]

    listing_terms = [
        "listing",
        "list",
        "trading",
        "launch",
        "deposit",
        "withdrawal",
    ]

    return (
        any(term in text for term in ton_terms)
        and any(term in text for term in listing_terms)
    )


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


def scan_listing_feed(url):
    feed = feedparser.parse(url)

    results = []

    for entry in feed.entries:
        title = entry.get("title", "")
        summary = entry.get("summary", "")
        content = f"{title} {summary}"

        if not is_ton_listing_related(content):
            continue

        symbol = extract_symbol(title)

        results.append({
            "project_name": title,
            "token_symbol": symbol or "UNKNOWN",
            "contract_address": None,
            "website": "",
            "telegram": "",
            "source": urlparse(url).netloc,
            "listing_exchange": urlparse(url).netloc,
            "launch_date": entry.get("published", ""),
            "status": "unverified_listing",
            "risk_flags": [
                "Listing announcement requires official verification"
            ],
            "article_url": entry.get("link", ""),
            "description": summary,
        })

    return results


def scan_all_listings():
    all_results = []
    errors = {}

    for url in RSS_SOURCES:
        try:
            results = scan_listing_feed(url)
            all_results.extend(results)

        except Exception as error:
            errors[url] = str(error)

    return all_results, errors
