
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


def normalize_toncenter_token(token, metadata):
    address = token.get("address")

    if not address:
        return None

    meta = metadata.get(address, {})
    token_info = meta.get("token_info", [])

    info = token_info[0] if token_info else {}
    
    risk_flags = []

    if info.get("is_scam") is True:
        risk_flags.append("TON Center marks token as scam")

    if token.get("mintable") is True:
        risk_flags.append("Token is mintable")

    return {
        "project_name": info.get("name", "Unknown"),
        "token_symbol": info.get("symbol", "UNKNOWN"),
        "contract_address": address,
        "website": "",
        "telegram": "",
        "source": "TON Center",
        "status": "discovered",
        "risk_flags": risk_flags,
        "description": info.get("description", ""),
        "mintable": token.get("mintable"),
        "total_supply": token.get("total_supply"),
    }


def fetch_toncenter_jettons(limit=100, offset=0):
    url = f"{TONCENTER_BASE}/jetton/masters"

    headers = {}

    if TONCENTER_API_KEY:
        headers["X-API-Key"] = TONCENTER_API_KEY

    params = {
        "limit": limit,
        "offset": offset
    }

    data = get_json(
        url,
        params=params,
        headers=headers
    )

    tokens = data.get("jetton_masters", [])
    metadata = data.get("metadata", {})

    projects = []

    for token in tokens:
        project = normalize_toncenter_token(
            token,
            metadata
        )

        if project:
            projects.append(project)

    return projects


def normalize_stonfi_asset(asset):
    address = (
        asset.get("contractAddress")
        or asset.get("address")
        or asset.get("contract_address")
    )

    if not address:
        return None

    name = (
        asset.get("displayName")
        or asset.get("name")
        or asset.get("symbol")
        or "Unknown"
    )

    symbol = asset.get("symbol", "UNKNOWN")

    return {
        "project_name": name,
        "token_symbol": symbol,
        "contract_address": address,
        "website": "",
        "telegram": "",
        "source": "STON.fi",
        "status": "discovered",
        "risk_flags": [],
    }


def fetch_stonfi_assets():
    url = f"{STONFI_BASE}/assets"

    data = get_json(url)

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
