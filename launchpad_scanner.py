
import base64
import os
import time
import requests

from tonsdk.boc import Cell


ROOT_CONTRACT = (
    "EQBlXgjjZvEjZr0acefeymEq2j53muFkENYjuVdCLHtaX-Kd"
)

TONCENTER_API = "https://toncenter.com/api/v2"
TONCENTER_V3 = "https://toncenter.com/api/v3"

API_KEY = os.getenv("TONCENTER_API_KEY", "").strip()
TIMEOUT = 20
MAX_POOLS_PER_SCAN = 30


def headers():
    result = {}

    if API_KEY:
        result["X-API-Key"] = API_KEY

    return result





_last_api_request = 0


def run_get_method(address, method, stack=None):
    global _last_api_request

    for attempt in range(5):

        elapsed = time.monotonic() - _last_api_request
        wait_time = max(0, 1.3 - elapsed)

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
            retry_after = response.headers.get(
                "Retry-After"
            )

            try:
                delay = float(retry_after)
            except (TypeError, ValueError):
                delay = 2 ** (attempt + 1)

            print(
                f"Rate limited. Waiting {delay} seconds..."
            )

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
        f"{method} failed after 5 attempts due to rate limits"
    )




def stack_value(item):
    if isinstance(item, dict):
        return item.get("value", item.get("bytes"))

    if isinstance(item, (list, tuple)) and len(item) >= 2:
        value = item[1]

        if isinstance(value, dict):
            return value.get("bytes", value.get("value"))

        return value

    raise ValueError("Unknown TON stack format")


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

        token_info = data.get(address, {}).get(
            "token_info", []
        )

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


def timestamp_to_iso(timestamp):
    if not timestamp:
        return None

    from datetime import datetime, timezone

    return datetime.fromtimestamp(
        timestamp, timezone.utc
    ).isoformat()


def fetch_toninu_launchpads():
    projects = []

    try:
        root_stack = run_get_method(
            ROOT_CONTRACT,
            "get_launchpad_data",
        )

        total_pools = stack_number(root_stack[0])

        print("TON INU launchpools:", total_pools)

        start_index = max(
            0, total_pools - MAX_POOLS_PER_SCAN
        )

        now = int(time.time())

        for index in range(total_pools - 1, start_index - 1, -1):
            try:
                pool_stack = run_get_method(
                    ROOT_CONTRACT,
                    "get_launchpool_data",
                    [
                        ["num", str(index)]
                    ],
                )

              print("DEBUG raw pool stack:", repr(pool_stack[:3]))

pool_address = stack_address(pool_stack[0])
created_at = stack_number(pool_stack[2])

print("DEBUG parsed pool address:", pool_address)

if not pool_address:
    print("Pool skipped: address could not be decoded")
    continue

                jetton_stack = run_get_method(
                    pool_address,
                    "get_jetton_data",
                )

                jetton_address = stack_address(
                    jetton_stack[0]
                )

               if not jetton_address:
    print("Pool skipped: jetton address not decoded:", pool_address)
    continue

                timeline = run_get_method(
                    pool_address,
                    "get_timeline_data",
                )

                presale_start = stack_number(timeline[0])
                presale_end = stack_number(timeline[1])
                claim_start = stack_number(timeline[2])

                state_stack = run_get_method(
                    pool_address,
                    "get_launchpool_state",
                )

                state = stack_number(state_stack[0])

                # 0 = initial, 1 = started,
                # 2 = finished, 3 = canceled
                if state in (2, 3):
                    continue

                # Ignore old pools whose presale has ended.
                if presale_end and presale_end < now:
                    continue

                metadata = get_jetton_metadata(
                    jetton_address
                )

                project_name = (
                    metadata.get("name") or "Unknown"
                )

                symbol = (
                    metadata.get("symbol") or "UNKNOWN"
                )

                if presale_start and presale_start > now:
                    status = "presale_upcoming"
                elif state == 1:
                    status = "presale_active"
                else:
                    status = "discovered"

                projects.append({
                    "project_name": project_name,
                    "token_symbol": symbol,
                    "contract_address": jetton_address,
                    "launchpool_address": pool_address,
                    "source": "TON INU Launchpad",
                    "source_url": (
                        f"https://tonviewer.com/{pool_address}"
                    ),
                    "website": "",
                    "telegram": "",
                    "description": metadata.get(
                        "description", ""
                    ),
                    "status": status,
                    "created_at": created_at,
                    "created_at_utc": timestamp_to_iso(
                        created_at
                    ),
                    "presale_start": presale_start,
                    "presale_start_utc": timestamp_to_iso(
                        presale_start
                    ),
                    "presale_end": presale_end,
                    "presale_end_utc": timestamp_to_iso(
                        presale_end
                    ),
                    "claim_start": claim_start,
                    "claim_start_utc": timestamp_to_iso(
                        claim_start
                    ),
                    "risk_flags": [],
                })

                print(
                    f"Found: {project_name} ({symbol})"
                )

                time.sleep(0.25)

            except Exception as error:
                print(
                    f"Pool {index} error: {error}"
                )

    except Exception as error:
        print("TON INU scanner error:", error)

    return projects


if __name__ == "__main__":
    found = fetch_toninu_launchpads()

    print("\nProjects found:", len(found))

    for project in found:
        print(project)
