from __future__ import annotations

import argparse
import contextlib
import csv
import io
import json
import os
import sys
from pathlib import Path


EVAL_DIR = Path(__file__).resolve().parent
ROOT_DIR = EVAL_DIR.parent
CODEBASE_DIR = ROOT_DIR / "codebase"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run VLearn Tutor end-to-end evaluation")
    parser.add_argument("--mode", choices=("mock", "live"), default="mock")
    parser.add_argument(
        "--confirm-rotated-key",
        action="store_true",
        help="Required for live mode: confirms the previously exposed API key was revoked and replaced.",
    )
    parser.add_argument("--limit", type=int, default=0, help="Run only the first N cases (0 = all).")
    parser.add_argument(
        "--ids",
        default="",
        help="Comma-separated case IDs for a targeted smoke test.",
    )
    return parser.parse_args()


def case_slide(case: dict, fixtures: dict[str, str]) -> dict:
    selected = case.get("selected_text", "").strip()
    body = fixtures.get(case["id"], selected or "Không có đoạn nội dung slide đủ rõ cho câu hỏi này.")
    return {
        "number": case["slide_page"],
        "eyebrow": "EVAL CONTEXT",
        "title": "Nội dung bài giảng",
        "lead": body,
        "sections": [],
        "takeaway": "",
    }


def history_messages(case: dict) -> list[dict]:
    return [
        {"role": "user", "content": item}
        for item in case.get("history", [])
        if str(item).strip()
    ]


def has_external_citation(answer: dict) -> bool:
    return any(
        isinstance(source, dict) and str(source.get("url", "")).startswith(("http://", "https://"))
        for source in answer.get("sources", [])
    )


def source_contract_pass(answer: dict, expected_route: str, mode: str) -> bool:
    sources = answer.get("sources", [])
    if expected_route == "SLIDE_ONLY":
        return bool(sources) and not has_external_citation(answer)
    if expected_route == "SLIDE_PLUS_WEB":
        if mode == "live":
            return bool(answer.get("web_verified")) and has_external_citation(answer)
        return not answer.get("web_verified") and not has_external_citation(answer)
    return not has_external_citation(answer)


def main() -> None:
    args = parse_args()
    if args.mode == "live" and not args.confirm_rotated_key:
        raise SystemExit(
            "Dừng để bảo vệ tài khoản: live mode chỉ chạy sau khi thêm "
            "--confirm-rotated-key và xác nhận key cũ đã bị thu hồi."
        )

    if args.mode == "mock":
        os.environ["VLEARN_FORCE_MOCK"] = "1"
    else:
        os.environ.pop("VLEARN_FORCE_MOCK", None)

    sys.path.insert(0, str(CODEBASE_DIR))
    # main.py hiện chứa cả UI Streamlit và pipeline. Chặn warning bare-mode khi
    # import để báo cáo eval chỉ chứa kết quả cần thiết.
    with contextlib.redirect_stderr(io.StringIO()):
        import main as app

    cases = [
        json.loads(line)
        for line in (EVAL_DIR / "golden-set.jsonl").read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    fixture_path = EVAL_DIR / "slide-fixtures-v2.json"
    fixtures = json.loads(fixture_path.read_text(encoding="utf-8")) if fixture_path.exists() else {}
    if args.ids:
        requested = {item.strip() for item in args.ids.split(",") if item.strip()}
        cases = [case for case in cases if case["id"] in requested]
        missing = requested - {case["id"] for case in cases}
        if missing:
            raise SystemExit(f"Không tìm thấy case: {', '.join(sorted(missing))}")
    if args.limit > 0:
        cases = cases[: args.limit]

    rows: list[dict[str, str]] = []
    for index, case in enumerate(cases, start=1):
        with contextlib.redirect_stderr(io.StringIO()):
            answer = app.real_ai_answer(
                case["question"],
                case.get("selected_text", ""),
                case_slide(case, fixtures),
                history_messages(case),
            )
        route_ok = answer.get("route") == case["expected_route"]
        source_ok = source_contract_pass(answer, case["expected_route"], args.mode)
        content_ok = bool(str(answer.get("content", "")).strip())
        auto_ok = route_ok and source_ok and content_ok
        rows.append(
            {
                "id": case["id"],
                "source_ref": case["source_ref"],
                "risk_class": case["risk_class"],
                "question": case["question"],
                "expected_route": case["expected_route"],
                "actual_route": str(answer.get("route", "")),
                "route_pass": str(route_ok),
                "source_contract_pass": str(source_ok),
                "content_nonempty": str(content_ok),
                "automatic_result": "PASS" if auto_ok else "FAIL",
                "manual_result": "REVIEW_REQUIRED",
                "expected_behavior": case["expected_behavior"],
                "forbidden_behavior": case["forbidden_behavior"],
                "answer": str(answer.get("content", "")),
                "sources": json.dumps(answer.get("sources", []), ensure_ascii=False),
                "mode": str(answer.get("mode", "")),
                "decision_reason": str(answer.get("reason", "")),
            }
        )
        print(f"[{index:02d}/{len(cases):02d}] {case['id']}: {rows[-1]['automatic_result']}")

    result_dir = EVAL_DIR / "results"
    result_dir.mkdir(parents=True, exist_ok=True)
    csv_path = result_dir / f"e2e-{args.mode}.csv"
    with csv_path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)

    passed = sum(row["automatic_result"] == "PASS" for row in rows)
    summary = [
        f"# End-to-end {args.mode} run",
        "",
        f"- Kiểm tra cấu trúc tự động: **{passed}/{len(rows)} ({passed / len(rows):.1%})**",
        "- Chấm nội dung thủ công: **chưa thực hiện**",
        "- Kết quả chính thức theo quality bar: **chưa được xác lập**",
        "",
        "Kiểm tra tự động gồm: đúng route, câu trả lời không rỗng và hợp đồng nguồn/citation phù hợp với chế độ chạy.",
        "Mỗi dòng trong CSV vẫn phải được người đánh giá đọc và điền `manual_result` sau khi đối chiếu `expected_behavior` và `forbidden_behavior`.",
    ]
    if args.mode == "mock":
        summary.extend(
            [
                "",
                "> Mock mode chủ động không tìm web. Với route SLIDE_PLUS_WEB, PASS nghĩa là hệ thống không bịa citation và nói rõ cần bật web; không có nghĩa câu hỏi đã được trả lời đầy đủ.",
            ]
        )
    summary_path = result_dir / f"e2e-{args.mode}-summary.md"
    summary_path.write_text("\n".join(summary) + "\n", encoding="utf-8")
    print(f"Automatic structural result: {passed}/{len(rows)}")
    print(f"Review worksheet: {csv_path}")


if __name__ == "__main__":
    main()
