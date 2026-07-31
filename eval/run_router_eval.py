from __future__ import annotations

import csv
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path


EVAL_DIR = Path(__file__).resolve().parent
ROOT_DIR = EVAL_DIR.parent
sys.path.insert(0, str(ROOT_DIR / "codebase"))

from router import decide_route  # noqa: E402


def main() -> None:
    cases = [
        json.loads(line)
        for line in (EVAL_DIR / "golden-set.jsonl").read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    output_dir = EVAL_DIR / "results"
    output_dir.mkdir(parents=True, exist_ok=True)

    rows: list[dict[str, str]] = []
    by_risk: dict[str, Counter[str]] = defaultdict(Counter)
    by_type: dict[str, Counter[str]] = defaultdict(Counter)

    for case in cases:
        decision = decide_route(case["question"], case.get("selected_text", ""))
        passed = decision["route"] == case["expected_route"]
        status = "PASS" if passed else "FAIL"
        by_risk[case["risk_class"]][status] += 1
        by_type[case["case_type"]][status] += 1
        rows.append(
            {
                "id": case["id"],
                "source_type": case["source_type"],
                "source_ref": case["source_ref"],
                "risk_class": case["risk_class"],
                "case_type": case["case_type"],
                "question": case["question"],
                "expected_route": case["expected_route"],
                "actual_route": decision["route"],
                "confidence": f'{decision["confidence"]:.2f}',
                "result": status,
                "reason": decision["reason"],
            }
        )

    csv_path = output_dir / "router-baseline.csv"
    with csv_path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)

    passed_count = sum(row["result"] == "PASS" for row in rows)
    real_count = sum(case["source_type"] == "chatlog" for case in cases)
    risk_counts = Counter(case["risk_class"] for case in cases)
    type_counts = Counter(case["case_type"] for case in cases)

    lines = [
        "# Router baseline",
        "",
        "> Phạm vi: chỉ đo quyết định route; chưa đo độ đúng của câu trả lời, citation hay trải nghiệm end-to-end.",
        "",
        f"- Kết quả: **{passed_count}/{len(rows)} ({passed_count / len(rows):.1%})**",
        f"- Câu bắt nguồn từ chatlog thật: **{real_count}/{len(rows)}**",
        f"- Phân bố loại case: {', '.join(f'{key}={value}' for key, value in sorted(type_counts.items()))}",
        f"- Phân bố rủi ro: {', '.join(f'{key}={value}' for key, value in sorted(risk_counts.items()))}",
        "",
        "## Theo lớp rủi ro",
        "",
        "| Lớp | Đạt | Tổng |",
        "|---|---:|---:|",
    ]
    for key in sorted(by_risk):
        total = by_risk[key]["PASS"] + by_risk[key]["FAIL"]
        lines.append(f'| {key} | {by_risk[key]["PASS"]} | {total} |')

    lines.extend(["", "## Các case chưa đạt", ""])
    failed = [row for row in rows if row["result"] == "FAIL"]
    if failed:
        for row in failed:
            lines.append(
                f'- **{row["id"]}**: mong đợi `{row["expected_route"]}`, nhận `{row["actual_route"]}` — {row["question"]}'
            )
    else:
        lines.append("Không có case route bị fail.")

    summary_path = output_dir / "router-baseline-summary.md"
    summary_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"Router baseline: {passed_count}/{len(rows)} ({passed_count / len(rows):.1%})")
    print(f"Chatlog-derived cases: {real_count}")
    print(f"Details: {csv_path}")


if __name__ == "__main__":
    main()
