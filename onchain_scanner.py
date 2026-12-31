
import requests

from config import (
    TONCENTER_API_KEY,
    REQUEST_TIMEOUT,
)

BASE_URL = "https://toncenter.com/api/v3"


def get_headers():
    headers = {}

    if TONCENTER_API_KEY:
        headers["X-API-Key"] = TONCENTER_API_KEY

    return headers


def fetch_jetton_masters(limit=100, offset=0):
    response = requests.get(
        f"{BASE_URL}/jetton/masters",
        params={
            "limit": limit,
            "offset": offset
        },
        headers=get_headers(),
        timeout=REQUEST_TIMEOUT
    )

    response.raise_for_status()
    return response.json()


def scan_new_jettons():
    data = fetch_jetton_masters()

    masters = data.get("jetton_masters", [])

    projects = []

    for token in masters:
        address = token.get("address")

        if not address:
            continue

        projects.append({
            "project_name": token.get("name") or "Unknown",
            "token_symbol": token.get("symbol") or "UNKNOWN",
            "contract_address": address,
            "website": "",
            "telegram": "",
            "source": "TON Center On-chain",
            "status": "discovered",
            "risk_flags": [],
            "mintable": token.get("mintable"),
            "total_supply": token.get("total_supply"),
        })

    return projects


def run_onchain_scan():
    try:
        projects = scan_new_jettons()

        return {
            "success": True,
            "projects": projects,
            "count": len(projects),
            "error": None
        }

    except requests.RequestException as error:
        return {
            "success": False,
            "projects": [],
            "count": 0,
            "error": str(error)
        }

    except Exception as error:
        return {
            "success": False,
            "projects": [],
            "count": 0,
            "error": str(error)
        }


if __name__ == "__main__":
    result = run_onchain_scan()

    print("TON On-chain Scanner")
    print("Success:", result["success"])
    print("Projects found:", result["count"])

    if result["error"]:
        print("Error:", result["error"])
