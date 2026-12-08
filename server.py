"""MCP server exposing a synthetic patient database and a drug-interaction reference.

All patient data is invented. Not for clinical use.
"""
import json
from pathlib import Path

from fastmcp import FastMCP

mcp = FastMCP("Clinical-Reference-Server")

DATA_DIR = Path(__file__).parent / "data"
PATIENTS_PATH = DATA_DIR / "patients.json"
INTERACTIONS_PATH = DATA_DIR / "interactions.json"

MAX_RESULTS = 5  # same kind of result cap as the course's reference server


# ---------- Data loading ----------
def load_patients() -> list[dict]:
    with open(PATIENTS_PATH, "r", encoding="utf-8") as f:
        return json.load(f)


def load_reference() -> dict:
    with open(INTERACTIONS_PATH, "r", encoding="utf-8") as f:
        return json.load(f)


# ---------- Plain logic (testable without MCP) ----------
def classes_for(item: str, drug_classes: dict) -> list[str]:
    """Return every drug class whose member names appear in the item text."""
    text = item.lower()
    return [cls for cls, members in drug_classes.items()
            if any(member in text for member in members)]


def lookup_patient(query: str) -> dict:
    q = query.lower().strip()
    matches = [p for p in load_patients()
               if q == p["patient_id"].lower() or q in p["name"].lower()]
    if not matches:
        return {"status": "not_found",
                "message": f"No patient found matching '{query}'."}
    return {"status": "found", "count": len(matches), "results": matches}


def interaction_check(items: list[str]) -> dict:
    ref = load_reference()
    item_classes = {item: classes_for(item, ref["drug_classes"]) for item in items}
    found = []
    for rule in ref["interactions"]:
        a_items = [i for i, c in item_classes.items() if rule["class_a"] in c]
        b_items = [i for i, c in item_classes.items() if rule["class_b"] in c]
        if a_items and b_items:
            found.append({"items": a_items + b_items,
                          "severity": rule["severity"],
                          "effect": rule["effect"],
                          "source": rule["source"]})
    if not found:
        return {"status": "none_found", "checked": items,
                "message": "No interactions found."}
    return {"status": "interactions_found", "checked": items, "interactions": found}


def allergy_check(allergy: str, drug: str) -> dict:
    ref = load_reference()
    allergy_classes = classes_for(allergy, ref["drug_classes"])
    drug_classes = classes_for(drug, ref["drug_classes"])
    for rule in ref["allergy_cross_reactivity"]:
        if rule["allergy_class"] in allergy_classes and rule["drug_class"] in drug_classes:
            result = {"status": "match", "allergy": allergy, "drug": drug,
                      "recommendation": rule["recommendation"], "note": rule["note"]}
            if "source" in rule:
                result["source"] = rule["source"]
            return result
    return {"status": "no_match", "allergy": allergy, "drug": drug,
            "message": "No cross-reactivity rule found."}


def patients_on(drug: str) -> dict:
    d = drug.lower().strip()
    matches = [{"patient_id": p["patient_id"], "name": p["name"]}
               for p in load_patients()
               if any(d in m["drug"].lower() for m in p["medications"])]
    shown = matches[:MAX_RESULTS]
    # Version 2 fix: disclose the total and whether the list was cut
    return {"drug": drug,
            "total_found": len(matches),
            "shown": len(shown),
            "truncated": len(matches) > len(shown),
            "results": shown}


# ---------- MCP tools ----------
@mcp.tool()
def get_patient(name_or_id: str) -> str:
    """Look up a patient by name (full or partial) or by patient ID (e.g. P007).
    Returns demographics, diagnoses, medications, allergies, supplements and notes."""
    return json.dumps(lookup_patient(name_or_id), indent=2)


@mcp.tool()
def check_interactions(items: list[str]) -> str:
    """Check a list of medications and/or supplements for dangerous interactions
    against the drug-interaction reference table."""
    return json.dumps(interaction_check(items), indent=2)


@mcp.tool()
def check_allergy(allergy: str, drug: str) -> str:
    """Check whether a drug is safe given a recorded allergy (e.g. allergy='penicillin',
    drug='amoxicillin'), using the cross-reactivity reference."""
    return json.dumps(allergy_check(allergy, drug), indent=2)


@mcp.tool()
def find_patients_on_drug(drug: str) -> str:
    """List patients currently taking a given medication.
    At most 5 patients are listed; 'total_found' gives the full count and
    'truncated' is true when some matching patients are not shown."""
    return json.dumps(patients_on(drug), indent=2)


if __name__ == "__main__":
    mcp.run()
