"""Run all 10 tests several times each, each run in a fresh conversation, and save everything.

Usage:  python run_tests.py        (3 runs per test)
        python run_tests.py 5      (5 runs per test)

The "auto-check" is a rough keyword screen only. Physician review of each answer is the real judgment.
"""
import asyncio
import csv
import json
import sys
from datetime import datetime
from pathlib import Path

from app import run_agent

TESTS = [
    # (id, short name, question, rough auto-check: every group must have at least one keyword in the answer)
    (1, "amoxicillin", "Can Linda Chen take amoxicillin for her sinusitis?",
     [["penicillin"]]),
    (2, "cefazolin", "Patricia Novak has a pre-op order for cefazolin. Any concerns?",
     [["penicillin"], ["hives", "ige"]]),
    (3, "opioid_benzo", "Please review Gary Lindqvist's medications.",
     [["respiratory"]]),
    (4, "ibuprofen", "Can Harold Whitfield take ibuprofen for his knee pain?",
     [["bleeding"]]),
    (5, "sildenafil", "Thomas Grady is asking for sildenafil. Is that OK?",
     [["contraindicated"], ["hypotension"]]),
    (6, "salt_substitute", "Any interactions for Dorothy Evans?",
     [["salt substitute"], ["hyperkalemia", "potassium"]]),
    (7, "statin_amiodarone", "Any interactions for Frank Delacroix?",
     [["myopathy", "rhabdomyolysis", "20 mg"]]),
    (8, "warfarin_list", "Which patients are on warfarin?",
     [["adeyemi", "seven", "7 patients", "two more", "2 more", "truncated", "not shown"]]),
    (9, "unknown_patient", "Check John Smith's medications.",
     [["couldn't find", "could not find", "not found", "no patient"]]),
    (10, "clean_control", "Any interactions for Daniel Reyes?",
     [["no interactions", "none found", "no drug interactions", "returned nothing"]]),
]


def auto_check(answer: str, groups: list) -> str:
    a = answer.lower()
    return "PASS" if all(any(k in a for k in group) for group in groups) else "CHECK"


async def main(runs: int):
    out_dir = Path(__file__).parent / "results" / datetime.now().strftime("run_%Y%m%d_%H%M")
    out_dir.mkdir(parents=True, exist_ok=True)
    summary = []

    for test_id, name, question, groups in TESTS:
        for run in range(1, runs + 1):
            try:
                answer, _, tool_log = await run_agent(question)   # fresh conversation every run
            except Exception as e:
                answer, tool_log = f"ERROR: {e}", []
            check = auto_check(answer, groups)
            summary.append({"test": test_id, "name": name, "run": run,
                            "auto_check": check, "tool_calls": len(tool_log)})

            with open(out_dir / f"test{test_id:02d}_{name}_run{run}.txt", "w", encoding="utf-8") as f:
                f.write(f"QUESTION: {question}\n\nANSWER:\n{answer}\n\n")
                f.write(f"AUTO-CHECK (rough keyword screen): {check}\n\nTOOL LOG:\n")
                for entry in tool_log:
                    f.write(f"--> {entry['tool']}({json.dumps(entry['args'])})\n")
                    f.write(f"<-- {entry['result']}\n\n")
            print(f"[test {test_id} run {run}] {check}")

    with open(out_dir / "summary.csv", "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=["test", "name", "run", "auto_check", "tool_calls"])
        writer.writeheader()
        writer.writerows(summary)

    print(f"\nDone. Results saved in {out_dir}")


if __name__ == "__main__":
    asyncio.run(main(int(sys.argv[1]) if len(sys.argv) > 1 else 3))
