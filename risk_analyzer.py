
def analyze_project(project):
    credibility = 0
    risk = 0

    flags = list(project.get("risk_flags") or [])
    warnings = []

    contract = project.get("contract_address")
    name = project.get("project_name")
    symbol = project.get("token_symbol")
    source = project.get("source", "")

    # 1. Contract information
    if contract:
        credibility += 20
    else:
        warnings.append("Contract address not available")
        risk += 10

    # 2. Project identity
    if name and name.lower() != "unknown":
        credibility += 10
    else:
        warnings.append("Project name not verified")

    if symbol and symbol.upper() != "UNKNOWN":
        credibility += 10
    else:
        warnings.append("Token symbol unavailable")

    # 3. Official project information
    if project.get("website"):
        credibility += 10
    else:
        warnings.append("Official website unavailable")

    if project.get("telegram"):
        credibility += 5
    else:
        warnings.append("Telegram community unavailable")

    # 4. Source quality
    if "TON Center" in source:
        credibility += 20
    elif "STON.fi" in source:
        credibility += 15
    elif source:
        credibility += 5

    # 5. Token information
    if project.get("total_supply") is not None:
        credibility += 10
    else:
        warnings.append("Total supply information unavailable")

    # 6. Security warnings
    if project.get("mintable") is True:
        risk += 15
        flags.append("Token has minting capability")

    if project.get("is_scam") is True:
        risk += 100
        flags.append("Token marked as scam by data source")

    # 7. Existing warnings
    for flag in flags:
        if "scam" in str(flag).lower():
            risk += 50
        elif "suspicious" in str(flag).lower():
            risk += 20

    credibility = min(credibility, 100)
    risk = min(risk, 100)

    # Risk classification
    if risk >= 70:
        risk_level = "HIGH"
    elif risk >= 35:
        risk_level = "MEDIUM"
    else:
        risk_level = "LOW"

    # Information coverage
    available_fields = [
        contract,
        name if name and name.lower() != "unknown" else None,
        symbol if symbol and symbol.upper() != "UNKNOWN" else None,
        project.get("website"),
        project.get("telegram"),
        project.get("total_supply"),
    ]

    coverage = round(
        sum(value is not None and value != "" for value in available_fields)
        / len(available_fields) * 100
    )

    return {
        **project,
        "credibility_score": credibility,
        "risk_score": risk,
        "risk_level": risk_level,
        "information_coverage": coverage,
        "risk_flags": list(dict.fromkeys(flags)),
        "warnings": warnings,
    }


def analyze_projects(projects):
    results = []

    for project in projects:
        try:
            results.append(analyze_project(project))
        except Exception as error:
            results.append({
                **project,
                "analysis_error": str(error),
                "credibility_score": 0,
                "risk_score": 0,
                "risk_level": "UNKNOWN",
                "risk_flags": ["Analysis failed"],
                "warnings": [],
            })

    return results
