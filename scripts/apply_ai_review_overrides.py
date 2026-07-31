from __future__ import annotations

import csv
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
INPUT = ROOT / "evidence" / "chatlog-labels-ai-review-v3.csv"
OVERRIDES = ROOT / "evidence" / "chatlog-labels-ai-review-overrides.csv"
OUTPUT = ROOT / "evidence" / "chatlog-labels-ai-review-final.csv"


def read_rows(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def main() -> None:
    rows = read_rows(INPUT)
    overrides = {row["turn_id"]: row for row in read_rows(OVERRIDES)}
    known = {row["turn_id"] for row in rows}
    unknown = set(overrides) - known
    if unknown:
        raise SystemExit(f"Unknown override turn IDs: {sorted(unknown)}")

    fieldnames = [*rows[0].keys(), "override_source"]
    with OUTPUT.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            override = overrides.get(row["turn_id"])
            if override:
                for field in ("ai_primary_label", "severity", "confidence", "rationale"):
                    row[field] = override[field]
                row["override_source"] = "primary_agent_content_audit"
            else:
                row["override_source"] = ""
            writer.writerow(row)
    print(f"Wrote {len(rows)} rows with {len(overrides)} traced overrides to {OUTPUT}")


if __name__ == "__main__":
    main()
