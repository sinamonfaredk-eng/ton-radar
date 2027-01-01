
import base64
import os
import time
import requests

from datetime import datetime, timezone
from tonsdk.boc import Cell


ROOT_CONTRACT = (
    "EQBlXgjjZvEjZr0acefeymEq2j53muFkENYjuVdCLHtaX-Kd"
)

TONCENTER_API = "https://toncenter.com/api/v2"
TONCENTER_V3 = "https://toncenter.com/api/v3"

API_KEY = os.getenv("TONCENTER_API_KEY", "").strip()

TIMEOUT = 25
MAX_POOLS_PER_SCAN = 30
REQUEST_INTERVAL = 1.3

_last_api_request = 0


def headers():
    result = {}

    if API_KEY:
        result["X-API-Key"] = API_KEY

    return result


def run_get_method(address, method, stack=None):
    global _last_api_request

    for attempt in range(5):

        elapsed = time.monotonic() - _last_api_request
        wait_time = max(0, REQUEST_INTERVAL - elapsed)

        if wait_time:
            time.sleep(wait_time)

        _last_api_request = time.monotonic()

        response = requests.post(
            f"{TONCENTER_API}/runGetMethod",
            json={
                "address": address,
                "method": method,
                "stack": stack or [],
            },
            headers=headers(),
            timeout=TIMEOUT,
        )

        if response.status_code == 429:
            retry_after = response.headers.get("Retry-After")

            try:
                delay = float(retry_after)
            except (TypeError, ValueError):
                delay = 2 ** (attempt + 1)

            print(f"Rate limited. Waiting {delay} seconds...")
            time.sleep(delay)
            continue

        response.raise_for_status()

        data = response.json()

        if not data.get("ok"):
            raise RuntimeError(
                f"{method} failed: {data.get('error', data)}"
            )

        result = data.get("result", {})

        if result.get("exit_code") != 0:
            raise RuntimeError(
                f"{method} exit code: {result.get('exit_code')}"
            )

        return result.get("stack", [])

    raise RuntimeError(
        f"{method} failed after 5 attempts"
    )


def stack_value(item):

    if isinstance(item, dict):
        return item.get("value", item.get("bytes"))

    if isinstance(item, (list, tuple)) and len(item) >= 2:
        value = item[1]

        if isinstance(value, dict):
            return value.get("bytes", value.get("value"))

        return value

    raise ValueError(
        f"Unknown TON stack format: {repr(item)}"
    )


def stack_number(item):

    value = stack_value(item)

    if isinstance(value, int):
        return value

    value = str(value)

    if value.startswith("-0x"):
        return -int(value[3:], 16)

    if value.startswith("0x"):
        return int(value, 16)

    return int(value)


def stack_address(item):

    value = stack_value(item)

    if isinstance(value, dict):
        value = value.get("bytes") or value.get("value")

    if not value:
        return None

    cell = Cell.one_from_boc(
        base64.b64decode(value)
    )

    address = cell.begin_parse().read_msg_addr()

    if address is None:
        return None

    return address.to_string(
        is_user_friendly=True,
        is_url_safe=True,
        is_bounceable=True,
        is_test_only=False,
    )


def timestamp_to_iso(timestamp):

    if not timestamp:
        return None

    return datetime.fromtimestamp(
        timestamp,
        timezone.utc
    ).isoformat()


def get_jetton_metadata(address):

    try:
        response = requests.get(
            f"{TONCENTER_V3}/metadata",
            params={"address": address},
            headers=headers(),
            timeout=TIMEOUT,
        )

        response.raise_for_status()

        data = response.json()

        token_data = data.get(address, {})

        if not token_data and isinstance(data, dict):
            for value in data.values():
                if isinstance(value, dict) and value.get("token_info"):
                    token_data = value
                    break

        token_info = token_data.get("token_info", [])

        for item in token_info:

            if item.get("type") == "jetton_masters":

                return {
                    "name": item.get("name"),
                    "symbol": item.get("symbol"),
                    "description": item.get("description"),
                }

    except Exception as error:
        print("Metadata error:", error)

    return {}


def get_pool_status(state, presale_start, presale_end, now):

    if state == 3:
        return "cancelled"

    if state == 2:
        return "finished"

    if presale_start and presale_start > now:
        return "presale_upcoming"

    if presale_end and presale_end < now:
        return "presale_ended"

    if state == 1:
        return "presale_active"

    return "initial"


def fetch_toninu_launchpads():

    projects = []

    now = int(time.time())

    print("Connecting to TON INU Launchpad...")
    print("Root contract:", ROOT_CONTRACT)

    try:

        root_stack = run_get_method(
            ROOT_CONTRACT,
            "get_launchpad_data"
        )

        print("Root raw stack:", repr(root_stack))

        if len(root_stack) < 2:
            raise RuntimeError(
                "Unexpected root contract response"
            )

        total_pools = stack_number(root_stack[0])
        active_pools = stack_number(root_stack[1])

        print("Total launchpools:", total_pools)
        print("Active launchpools:", active_pools)

    except Exception as error:

        print("Root contract error:", error)
        return projects

    if total_pools <= 0:
        print("No launchpools found.")
        return projects

    start_index = max(
        0,
        total_pools - MAX_POOLS_PER_SCAN
    )

    print(
        f"Scanning indexes {start_index} to {total_pools - 1}"
    )

    for index in range(
        total_pools - 1,
        start_index - 1,
        -1
    ):

        print(f"\nChecking pool index: {index}")

        try:

            pool_stack = run_get_method(
                ROOT_CONTRACT,
                "get_launchpool_data",
                [["num", str(index)]]
            )

            if index == total_pools - 1:
                print(
                    "DEBUG first pool raw stack:",
                    repr(pool_stack)
                )

            if len(pool_stack) < 3:
                print("Pool skipped: incomplete response")
                continue

            pool_address = stack_address(pool_stack[0])
            owner_address = stack_address(pool_stack[1])
            created_at = stack_number(pool_stack[2])

            print("Pool address:", pool_address)
            print("Created at:", timestamp_to_iso(created_at))

            if not pool_address:
                print("Pool skipped: address unavailable")
                continue

            jetton_stack = run_get_method(
                pool_address,
                "get_jetton_data"
            )

            if len(jetton_stack) < 1:
                print("Pool skipped: no jetton data")
                continue

            jetton_address = stack_address(jetton_stack[0])

            if not jetton_address:
                print("Pool skipped: jetton address unavailable")
                continue

            timeline = run_get_method(
                pool_address,
                "get_timeline_data"
            )

            if len(timeline) < 3:
                print("Pool skipped: incomplete timeline")
                continue

            presale_start = stack_number(timeline[0])
            presale_end = stack_number(timeline[1])
            claim_start = stack_number(timeline[2])

            state_stack = run_get_method(
                pool_address,
                "get_launchpool_state"
            )

            if len(state_stack) < 1:
                print("Pool skipped: state unavailable")
                continue

            state = stack_number(state_stack[0])

            status = get_pool_status(
                state,
                presale_start,
                presale_end,
                now
            )

            metadata = get_jetton_metadata(jetton_address)

            project_name = metadata.get("name") or "Unknown"
            symbol = metadata.get("symbol") or "UNKNOWN"

            project = {
                "project_name": project_name,
                "token_symbol": symbol,
                "contract_address": jetton_address,
                "launchpool_address": pool_address,
                "owner_address": owner_address,

                "source": "TON INU Launchpad",
                "source_url": f"https://tonviewer.com/{pool_address}",

                "website": "",
                "telegram": "",
                "description": metadata.get("description") or "",

                "status": status,
                "contract_state": state,

                "created_at": created_at,
                "created_at_utc": timestamp_to_iso(created_at),

                "presale_start": presale_start,
                "presale_start_utc": timestamp_to_iso(presale_start),

                "presale_end": presale_end,
                "presale_end_utc": timestamp_to_iso(presale_end),

                "claim_start": claim_start,
                "claim_start_utc": timestamp_to_iso(claim_start),

                "risk_flags": [],
            }

            projects.append(project)

            print(
                f"FOUND: {project_name} ({symbol}) | {status}"
            )

        except Exception as error:

            print(
                f"Pool {index} error: {type(error).__name__}: {error}"
            )

    print("\nScan completed.")
    print("Projects found:", len(projects))

    return projects


if __name__ == "__main__":

    found = fetch_toninu_launchpads()

    print("\n========== RESULTS ==========")

    for project in found:
        print(project)

    print("\nTotal projects:", len(found))
