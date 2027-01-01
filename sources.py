
import requests

from config import (
    TONCENTER_API_KEY,
    REQUEST_TIMEOUT,
)

TONCENTER_BASE = "https://toncenter.com/api/v3"
STONFI_BASE = "https://api.ston.fi/v1"


def get_json(url, params=None, headers=None):
    response = requests.get(
        url,
        params=params,
        headers=headers,
        timeout=REQUEST_TIMEOUT
    )
    response.raise_for_status()
    return response.json()


def get_headers():
    headers = {}

    if TONCENTER_API_KEY:
        headers["X-API-Key"] = TONCENTER_API_KEY

    return headers


def fetch_toncenter_jettons(limit=100, offset=0):
    masters_data = get_json(
        f"{TONCENTER_BASE}/jetton/masters",
        params={
            "limit": limit,
            "offset": offset
        },
        headers=get_headers()
    )

    masters = masters_data.get("jetton_masters", [])

    if not masters:
        return []

    addresses = [
        token["address"]
        for token in masters
        if token.get("address")
    ]

    metadata = {}

    if addresses:
        metadata = get_json(
            f"{TONCENTER_BASE}/metadata",
            params=[
                ("address", address)
                for address in addresses
            ],
            headers=get_headers()
        )

    projects = []

    for token in masters:
        address = token.get("address")

        if not address:
            continue

        token_metadata = metadata.get(address, {})
        token_info_list = token_metadata.get("token_info", [])

        info = {}

        for item in token_info_list:
            if item.get("type") == "jetton_masters":
                info = item
                break

        flags = []

        if info.get("is_scam") is True:
            flags.append("TON Center marks token as scam")

        if token.get("mintable") is True:
            flags.append("Token has minting capability")

        projects.append({
            "project_name": info.get("name") or "Unknown",
            "token_symbol": info.get("symbol") or "UNKNOWN",
            "contract_address": address,
            "website": "",
            "telegram": "",
            "source": "TON Center",
            "status": "discovered",
            "risk_flags": flags,
            "description": info.get("description", ""),
            "mintable": token.get("mintable"),
            "total_supply": token.get("total_supply"),
            "is_scam": info.get("is_scam", False),
        })

    return projects



def normalize_stonfi_asset(asset):
    address = (
        asset.get("contract_address")
        or asset.get("contractAddress")
        or asset.get("address")
    )

    if not address:
        return None

    return {
        "project_name": (
            asset.get("display_name")
            or asset.get("displayName")
            or asset.get("name")
            or "Unknown"
        ),
        "token_symbol": asset.get("symbol") or "UNKNOWN",
        "contract_address": address,
        "website": asset.get("website") or "",
        "telegram": asset.get("telegram") or "",
        "source": "STON.fi",
        "status": "discovered",
        "risk_flags": [],
        "description": asset.get("description", ""),
        "decimals": asset.get("decimals"),
        "source_url": "",
    }


def fetch_stonfi_assets():
    data = get_json(f"{STONFI_BASE}/assets")

    if isinstance(data, list):
        assets = data

    elif isinstance(data, dict):
        assets = (
            data.get("asset_list")
            or data.get("assets")
            or data.get("data")
            or []
        )

    else:
        assets = []

    projects = []

    for asset in assets:
        if not isinstance(asset, dict):
            continue

        project = normalize_stonfi_asset(asset)

        if project:
            projects.append(project)

    return projects


def fetch_all_sources():
    results = {
        "TON Center": [],
        "STON.fi": [],
    }

    errors = {}

    sources = {
        "TON Center": fetch_toncenter_jettons,
        "STON.fi": fetch_stonfi_assets,
    }

    for source_name, fetch_function in sources.items():
        try:
            results[source_name] = fetch_function()

        except Exception as error:
            errors[source_name] = str(error)

    return results, errors
