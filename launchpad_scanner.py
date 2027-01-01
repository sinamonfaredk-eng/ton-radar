
import os
import time
import json
import base64
import logging
import requests

from datetime import datetime, timezone
from tonsdk.boc import Cell


# =====================================
# CONFIG
# =====================================

ROOT_ADDRESS = "EQBlXgjjZvEjZr0acefeymEq2j53muFkENYjuVdCLHtaX-Kd"

TONCENTER_API_KEY = os.getenv("TONCENTER_API_KEY", "").strip()

TONCENTER_V2 = "https://toncenter.com/api/v2"
TONCENTER_V3 = "https://toncenter.com/api/v3"

REQUEST_TIMEOUT = 25
REQUEST_INTERVAL = 1.15
MAX_RETRIES = 5

# تعداد استخرهای جدیدی که در هر اجرا بررسی می‌شوند
MAX_RECENT_POOLS_PER_SCAN = 30

OUTPUT_FILE = "toninu_launchpads.json"

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s"
)

session = requests.Session()

HEADERS = {}
if TONCENTER_API_KEY:
    HEADERS["X-API-Key"] = TONCENTER_API_KEY

_last_request_time = 0.0


# =====================================
# HTTP + RATE LIMIT
# =====================================

def request_with_retry(method, url, **kwargs):
    global _last_request_time

    kwargs.setdefault("timeout", REQUEST_TIMEOUT)

    request_headers = dict(HEADERS)
    request_headers.update(kwargs.pop("headers", {}))
    kwargs["headers"] = request_headers

    for attempt in range(MAX_RETRIES):

        elapsed = time.monotonic() - _last_request_time

        if elapsed < REQUEST_INTERVAL:
            time.sleep(REQUEST_INTERVAL - elapsed)

        try:
            response = session.request(
                method,
                url,
                **kwargs
            )

            _last_request_time = time.monotonic()

            if response.status_code == 429:
                retry_after = response.headers.get("Retry-After")

                try:
                    wait_time = float(retry_after)
                except (TypeError, ValueError):
                    wait_time = min(5 * (2 ** attempt), 60)

                logging.warning(
                    "Rate limit 429. Waiting %.1f seconds.",
                    wait_time
                )

                time.sleep(wait_time)
                continue

            if response.status_code in (500, 502, 503, 504):
                wait_time = min(3 * (2 ** attempt), 30)

                logging.warning(
                    "Server error %s. Waiting %s seconds.",
                    response.status_code,
                    wait_time
                )

                time.sleep(wait_time)
                continue

            response.raise_for_status()
            return response

        except requests.RequestException as exc:

            if attempt == MAX_RETRIES - 1:
                raise

            wait_time = min(3 * (2 ** attempt), 30)

            logging.warning(
                "Request error: %s | retry in %s seconds",
                exc,
                wait_time
            )

            time.sleep(wait_time)

    raise RuntimeError("Request failed after maximum retries.")


# =====================================
# STACK PARSING
# =====================================

def stack_item_value(item):

    if isinstance(item, dict):
        return item.get("value", item.get("bytes"))

    if isinstance(item, (list, tuple)) and len(item) >= 2:
        return item[1]

    return item


def stack_number(item):

    value = stack_item_value(item)

    if isinstance(value, dict):
        value = value.get("value", value.get("bytes"))

    if isinstance(value, int):
        return value

    if value is None:
        return 0

    value = str(value).strip()

    if value.startswith("0x"):
        return int(value, 16)

    return int(value)


def stack_address(item):

    value = stack_item_value(item)

    if isinstance(value, dict):
        value = value.get("bytes") or value.get("value")

    if not value:
        return None

    if isinstance(value, str) and (
        value.startswith("EQ")
        or value.startswith("UQ")
        or value.startswith("0:")
    ):
        return value

    try:
        boc = base64.b64decode(value)

        cell = Cell.one_from_boc(boc)

        address = cell.begin_parse().read_msg_addr()

        if address is None:
            return None

        return address.to_string(
            is_user_friendly=True,
            is_url_safe=True,
            is_bounceable=True
        )

    except Exception as exc:

        logging.warning(
            "Address decoding failed: %s",
            exc
        )

        return None


def timestamp_to_iso(timestamp):

    if not timestamp:
        return None

    try:
        return datetime.fromtimestamp(
            int(timestamp),
            tz=timezone.utc
        ).isoformat()

    except (ValueError, TypeError, OSError):
        return None


# =====================================
# TON CENTER GET METHOD
# =====================================

def run_get_method(address, method, stack=None):

    url = f"{TONCENTER_V2}/runGetMethod"

    payload = {
        "address": address,
        "method": method,
        "stack": stack or []
    }

    response = request_with_retry(
        "POST",
        url,
        json=payload
    )

    data = response.json()

    if not data.get("ok", False):
        raise RuntimeError(
            f"TON Center API error for {method}: {data}"
        )

    result = data.get("result", {})

    if not isinstance(result, dict):
        raise RuntimeError(
            f"Invalid result structure for {method}"
        )

    if result.get("exit_code") != 0:
        raise RuntimeError(
            f"Contract method failed: {method}, "
            f"exit_code={result.get('exit_code')}"
        )

    result_stack = result.get("stack")

    if result_stack is None:
        raise RuntimeError(
            f"No stack returned for {method}"
        )

    return result_stack


# =====================================
# ROOT CONTRACT
# =====================================

def get_launchpad_counts():

    stack = run_get_method(
        ROOT_ADDRESS,
        "get_launchpad_data"
    )

    if len(stack) < 2:
        raise RuntimeError(
            "Unexpected get_launchpad_data response."
        )

    total_pools = stack_number(stack[0])
    active_pools = stack_number(stack[1])

    return total_pools, active_pools


def get_pool_by_index(index):

    stack = run_get_method(
        ROOT_ADDRESS,
        "get_launchpool_data",
        [["num", hex(index)]]
    )

    if len(stack) < 3:
        raise RuntimeError(
            f"Unexpected launchpool response at index {index}"
        )

    pool_address = stack_address(stack[0])
    owner_address = stack_address(stack[1])
    created_at = stack_number(stack[2])

    if not pool_address:
        raise RuntimeError(
            f"Could not decode pool address at index {index}"
        )

    return {
        "pool_address": pool_address,
        "owner_address": owner_address,
        "created_at": created_at,
        "pool_index": index
    }


# =====================================
# LAUNCHPOOL DATA
# =====================================

def get_pool_jetton(pool_address):

    stack = run_get_method(
        pool_address,
        "get_jetton_data"
    )

    if not stack:
        return None

    return stack_address(stack[0])


def get_pool_timeline(pool_address):

    stack = run_get_method(
        pool_address,
        "get_timeline_data"
    )

    if len(stack) < 3:
        return {
            "presale_start": 0,
            "presale_end": 0,
            "claim_start": 0
        }

    return {
        "presale_start": stack_number(stack[0]),
        "presale_end": stack_number(stack[1]),
        "claim_start": stack_number(stack[2])
    }


def get_pool_state(pool_address):

    stack = run_get_method(
        pool_address,
        "get_launchpool_state"
    )

    if not stack:
        return None

    return {
        "state": stack_number(stack[0]),
        "presale_jettons": (
            stack_number(stack[1]) if len(stack) > 1 else 0
        ),
        "jettons_left": (
            stack_number(stack[2]) if len(stack) > 2 else 0
        ),
        "listing_jettons": (
            stack_number(stack[3]) if len(stack) > 3 else 0
        ),
        "contributors": (
            stack_number(stack[4]) if len(stack) > 4 else 0
        ),
        "total_contributions": (
            stack_number(stack[5]) if len(stack) > 5 else 0
        )
    }


# =====================================
# METADATA
# =====================================


def to_raw_address(address):
    if not address:
        return None

    address = str(address).strip()

    if ":" in address:
        return address.lower()

    try:
        decoded = base64.urlsafe_b64decode(
            address + "=" * (-len(address) % 4)
        )

        if len(decoded) != 36:
            return None

        workchain = int.from_bytes(
            decoded[1:2],
            byteorder="big",
            signed=True
        )

        account_id = decoded[2:34].hex()

        return f"{workchain}:{account_id}".lower()

    except Exception:
        return None


def get_jetton_metadata_batch(jetton_addresses):

    addresses = list(dict.fromkeys(
        address for address in jetton_addresses if address
    ))

    if not addresses:
        return {}

    url = f"{TONCENTER_V3}/metadata"

    response = request_with_retry(
        "GET",
        url,
        params=[
            ("address", address)
            for address in addresses
        ]
    )

    data = response.json()

    if not isinstance(data, dict):
        raise RuntimeError("Unexpected metadata response.")

    # تبدیل کلیدهای پاسخ به قالب استاندارد raw
    normalized_data = {}

    for key, value in data.items():
        raw_key = to_raw_address(key)

        if raw_key:
            normalized_data[raw_key] = value

    result = {}

    for address in addresses:

        raw_address = to_raw_address(address)

        item = normalized_data.get(raw_address)

        if not isinstance(item, dict):
            continue

        token_info = item.get("token_info", [])

        if not token_info:
            continue

        token = token_info[0]

        result[address] = {
            "name": token.get("name") or "Unknown",
            "symbol": token.get("symbol") or "UNKNOWN",
            "description": token.get("description") or "",
            "image": token.get("image") or "",
            "is_scam": token.get("is_scam"),
            "is_nsfw": token.get("is_nsfw"),
            "metadata_valid": token.get("valid"),
            "is_indexed": item.get("is_indexed")
        }

    logging.info(
        "Metadata matched: %s/%s",
        len(result),
        len(addresses)
    )

    return result



# =====================================
# PRESALE STATUS
# =====================================

def get_pool_status(
    state,
    presale_start,
    presale_end,
    claim_start
):

    now = int(time.time())

    if state == 3:
        return "cancelled"

    if state == 2:
        return "finished"

    if state == 0:

        if presale_start and presale_start > now:
            return "presale_upcoming"

        if presale_end and presale_end < now:
            return "initial_expired_not_started"

        return "initial_pending"

    if state == 1:

        if presale_start and presale_start > now:
            return "started_before_scheduled_time"

        if presale_end and presale_end > now:
            return "presale_active"

        if claim_start and claim_start > now:
            return "presale_ended_claim_pending"

        if claim_start and claim_start <= now:
            return "claim_open_or_passed"

        return "presale_ended_claim_unknown"

    return "unknown_state"


# =====================================
# MAIN SCANNER
# =====================================

def fetch_toninu_launchpads():

    logging.info(
        "Starting TON INU recent launchpool scan..."
    )

    total_pools, active_pools = get_launchpad_counts()

    logging.info("Total launchpools: %s", total_pools)
    logging.info(
        "Contract active pool count: %s",
        active_pools
    )

    if total_pools <= 0:
        logging.warning("No launchpools found.")
        return []

    start_index = max(
        0,
        total_pools - MAX_RECENT_POOLS_PER_SCAN
    )

    indexes = list(
        range(total_pools - 1, start_index - 1, -1)
    )

    logging.info(
        "Scanning newest %s pools. Index range: %s to %s",
        len(indexes),
        indexes[0],
        indexes[-1]
    )

    projects = []
    jetton_addresses = []

    for position, index in enumerate(indexes, start=1):

        try:

            pool_data = get_pool_by_index(index)

            pool_address = pool_data["pool_address"]

            logging.info(
                "[%s/%s] Checking pool index %s: %s",
                position,
                len(indexes),
                index,
                pool_address
            )

            jetton_address = get_pool_jetton(
                pool_address
            )

            timeline = get_pool_timeline(
                pool_address
            )

            state_data = get_pool_state(
                pool_address
            )

            if not state_data:
                raise RuntimeError(
                    "Could not read launchpool state."
                )

            status = get_pool_status(
                state_data["state"],
                timeline["presale_start"],
                timeline["presale_end"],
                timeline["claim_start"]
            )

            project = {
                "project_key": f"toninu:{pool_address}",
                "source": "TON_INU_LAUNCHPAD",

                "name": "Unknown",
                "symbol": "UNKNOWN",

                "pool_index": index,
                "pool_address": pool_address,
                "owner_address": pool_data["owner_address"],
                "jetton_address": jetton_address,

                "pool_created_at": timestamp_to_iso(
                    pool_data["created_at"]
                ),

                "presale_start": timestamp_to_iso(
                    timeline["presale_start"]
                ),

                "presale_end": timestamp_to_iso(
                    timeline["presale_end"]
                ),

                "claim_start": timestamp_to_iso(
                    timeline["claim_start"]
                ),

                "state_code": state_data["state"],
                "status": status,

                "presale_jettons": state_data["presale_jettons"],
                "jettons_left": state_data["jettons_left"],
                "listing_jettons": state_data["listing_jettons"],
                "contributors": state_data["contributors"],
                "total_contributions": state_data["total_contributions"],

                "is_scam": None,
                "is_nsfw": None,
                "metadata_valid": None,

                "description": "",
                "image": ""
            }

            projects.append(project)

            if jetton_address:
                jetton_addresses.append(jetton_address)

        except Exception as exc:

            logging.exception(
                "Failed to scan pool index %s: %s",
                index,
                exc
            )

    # دریافت متادیتا فقط برای آدرس‌های یکتا
    unique_jettons = list(
        dict.fromkeys(jetton_addresses)
    )

    logging.info(
        "Unique jettons for metadata: %s",
        len(unique_jettons)
    )

    metadata = {}

    try:

        metadata = get_jetton_metadata_batch(
            unique_jettons
        )

    except Exception as exc:

        logging.error(
            "Batch metadata request failed: %s",
            exc
        )

    for project in projects:

        address = project.get("jetton_address")

        token_data = metadata.get(address, {})

        project["name"] = token_data.get(
            "name",
            "Unknown"
        )

        project["symbol"] = token_data.get(
            "symbol",
            "UNKNOWN"
        )

        project["description"] = token_data.get(
            "description",
            ""
        )

        project["image"] = token_data.get(
            "image",
            ""
        )

        project["is_scam"] = token_data.get(
            "is_scam"
        )

        project["is_nsfw"] = token_data.get(
            "is_nsfw"
        )

        project["metadata_valid"] = token_data.get(
            "metadata_valid"
        )

        project["metadata_status"] = (
            "received" if token_data else "not_received"
        )

    logging.info(
        "Projects successfully scanned: %s",
        len(projects)
    )

    return projects


# =====================================
# REPORT
# =====================================

def print_report(projects):

    print("\n" + "=" * 70)
    print("TON INU RECENT LAUNCHPAD SCAN REPORT")
    print("=" * 70)

    status_counts = {}

    for project in projects:

        status = project.get(
            "status",
            "unknown"
        )

        status_counts[status] = (
            status_counts.get(status, 0) + 1
        )

    print("\nSTATUS SUMMARY:")

    for status, count in sorted(status_counts.items()):
        print(f"{status}: {count}")

    print("\nPROJECT DETAILS:")

    for project in projects:

        print("\n" + "-" * 70)

        print(f"Index: {project['pool_index']}")
        print(f"Name: {project['name']}")
        print(f"Symbol: {project['symbol']}")
        print(f"Status: {project['status']}")

        print(f"Pool: {project['pool_address']}")
        print(f"Owner: {project['owner_address']}")
        print(f"Jetton: {project['jetton_address']}")

        print(
            f"Pool created: {project['pool_created_at']}"
        )

        print(
            f"Presale start: {project['presale_start']}"
        )

        print(
            f"Presale end: {project['presale_end']}"
        )

        print(
            f"Claim start: {project['claim_start']}"
        )

        print(
            f"Contributors: {project['contributors']}"
        )

        print(
            f"Total contributions: {project['total_contributions']}"
        )

        print(
            f"Metadata status: {project['metadata_status']}"
        )

        print(
            f"Scam assessment: {project['is_scam']}"
        )

    print("\n" + "=" * 70)

    with open(
        OUTPUT_FILE,
        "w",
        encoding="utf-8"
    ) as file:

        json.dump(
            projects,
            file,
            ensure_ascii=False,
            indent=2
        )

    print(f"Saved report: {OUTPUT_FILE}")


# =====================================
# ENTRY POINT
# =====================================

if __name__ == "__main__":

    try:

        projects = fetch_toninu_launchpads()

        print_report(projects)

    except Exception as exc:

        logging.exception(
            "Scanner failed: %s",
            exc
        )

        raise
