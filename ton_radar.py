
from datetime import datetime, timezone

from database import (
    init_database,
    save_project,
    get_project_count,
    save_scan_history,
    get_unnotified_projects,
    mark_notified,
)

from sources import fetch_all_sources
from listing_scanner import scan_all_listings
from risk_analyzer import analyze_projects
from telegram_bot import send_project_alert, send_text


def make_scan_key(project):
    address = project.get("contract_address")

    if address:
        return "contract:" + address.strip().lower()

    url = project.get("article_url") or project.get("source_url")

    if url:
        return "listing:" + url.strip().lower()

    return (
        str(project.get("source", "unknown"))
        + "|"
        + str(project.get("project_name", "unknown"))
        + "|"
        + str(project.get("launch_date", ""))
    ).lower()


def prepare_for_telegram(row):
    project = dict(row)

    for field in ("risk_flags", "warnings"):
        value = project.get(field)

        if isinstance(value, str):
            project[field] = [
                item.strip()
                for item in value.split("|")
                if item.strip()
            ]

    risk = project.get("risk_score", 0)

    if risk >= 70:
        project["risk_level"] = "HIGH"
    elif risk >= 35:
        project["risk_level"] = "MEDIUM"
    else:
        project["risk_level"] = "LOW"

    return project


def run_radar():
    print("=" * 45)
    print("TON RADAR STARTED")
    print("Time:", datetime.now(timezone.utc).isoformat())
    print("=" * 45)

    init_database()

    all_projects = []
    scan_errors = {}

    # 1. Scan TON token sources
    source_results, source_errors = fetch_all_sources()

    for source_name, projects in source_results.items():
        print(f"{source_name}: {len(projects)} projects")
        all_projects.extend(projects)

    scan_errors.update(source_errors)

    # 2. Scan exchange announcements
    listing_projects, listing_errors = scan_all_listings()

    print("Exchange listings:", len(listing_projects))
    all_projects.extend(listing_projects)

    scan_errors.update(listing_errors)

    # 3. Remove duplicates in this scan
    unique_projects = {}

    for project in all_projects:
        unique_projects[make_scan_key(project)] = project

    all_projects = list(unique_projects.values())

    # 4. Analyze and save discovered projects
    analyzed_projects = analyze_projects(all_projects)

    saved_projects = 0

    for project in analyzed_projects:
        if save_project(project):
            saved_projects += 1

    # 5. Retry every saved project not yet notified
    pending_projects = get_unnotified_projects(limit=100)

    alerts_sent = 0
    failed_alerts = 0

    for row in pending_projects:
        project = prepare_for_telegram(row)

        if send_project_alert(project):
            mark_notified(project["id"])
            alerts_sent += 1
        else:
            failed_alerts += 1

    # 6. Save scan history
    save_scan_history(
        source="TON Radar",
        projects_found=len(analyzed_projects),
        errors=str(scan_errors) if scan_errors else None
    )

    # 7. Send private scan report
    status_message = (
        "📡 TON RADAR | SCAN COMPLETE\n\n"
        f"Projects discovered: {len(analyzed_projects)}\n"
        f"New projects saved: {saved_projects}\n"
        f"Alerts sent: {alerts_sent}\n"
        f"Failed alerts: {failed_alerts}\n"
        f"Pending alerts: {max(0, len(pending_projects) - alerts_sent - failed_alerts)}\n"
        f"Database total: {get_project_count()}\n"
        f"Sources with errors: {len(scan_errors)}"
    )

    if scan_errors:
        status_message += "\n\n⚠️ Source errors:\n"

        for source, error in list(scan_errors.items())[:5]:
            status_message += f"\n• {source}: {str(error)[:180]}"

    print(status_message)
    send_text(status_message)


if __name__ == "__main__":
    run_radar()
