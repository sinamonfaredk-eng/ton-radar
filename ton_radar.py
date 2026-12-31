
from datetime import datetime, timezone

from database import (
    init_database,
    save_project,
    get_project_count,
    save_scan_history,
    mark_notified,
)

from sources import fetch_all_sources
from listing_scanner import scan_all_listings
from risk_analyzer import analyze_projects
from telegram_bot import send_project_alert, send_text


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

    # 2. Scan centralized exchange listings
    listing_projects, listing_errors = scan_all_listings()

    print("Exchange listings:", len(listing_projects))

    all_projects.extend(listing_projects)
    scan_errors.update(listing_errors)

    # 3. Remove duplicates within this run
    unique_projects = {}
    for project in all_projects:
        address = project.get("contract_address")

        if address:
            key = address.lower()
        else:
            key = (
                project.get("source", "")
                + "|"
                + project.get("project_name", "")
                + "|"
                + project.get("launch_date", "")
            ).lower()

        unique_projects[key] = project

    all_projects = list(unique_projects.values())

    # 4. Analyze projects
    analyzed_projects = analyze_projects(all_projects)

    new_alerts = 0

    # 5. Save and notify
    for project in analyzed_projects:
        address = project.get("contract_address")

        # Listing entries without contract addresses are not
        # stored in the current database schema.
        if not address:
            continue

        before_count = get_project_count()
        save_project(project)
        after_count = get_project_count()

        # Notify only newly inserted contract addresses
        if after_count > before_count:
            success = send_project_alert(project)

            if success:
                new_alerts += 1

    # 6. Record scan results
    save_scan_history(
        source="TON Radar",
        projects_found=len(analyzed_projects),
        errors=str(scan_errors) if scan_errors else None
    )

    # 7. Report scan status
    status_message = (
        "📡 TON RADAR SCAN COMPLETE\n\n"
        f"Projects discovered: {len(analyzed_projects)}\n"
        f"New alerts sent: {new_alerts}\n"
        f"Database total: {get_project_count()}\n"
        f"Sources with errors: {len(scan_errors)}\n"
    )

    if scan_errors:
        status_message += "\n⚠️ Source errors:\n"

        for source, error in list(scan_errors.items())[:5]:
            status_message += f"• {source}: {str(error)[:180]}\n"

    print(status_message)

    # Send a scan summary only if at least one new alert was sent
    if new_alerts:
        send_text(status_message)


if __name__ == "__main__":
    run_radar()
