from __future__ import annotations

import csv
import json
import os
import re
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from dotenv import load_dotenv
from openai import OpenAI


ROOT = Path(__file__).resolve().parents[1]
LABELS_PATH = ROOT / "evidence" / "chatlog-labels.csv"
CHATLOG_PATH = ROOT / "data" / "vlearn-pack" / "chatlog" / "chat_history_anonymized_for_hackathon.csv"
OUTPUT_PATH = ROOT / "evidence" / "chatlog-labels-ai-review-v3.csv"
MODEL = os.getenv("OPENAI_REVIEW_MODEL", "gpt-4.1-mini")
BATCH_SIZE = 10


SYSTEM_PROMPT = """
Bạn là reviewer evidence cho VLearn AI Tutor. Gắn nhãn theo hành vi học viên cần, không chấm theo độ dài câu trả lời.
Ưu tiên đánh giá câu hỏi và đoạn được chọn của student. Một câu tutor trả lời trôi chảy không làm input mơ hồ trở nên rõ ràng.

Chọn đúng một primary_label:
- SLIDE_SUFFICIENT: yêu cầu rõ, có thể trả lời đầy đủ từ nội dung bài giảng/đoạn chọn.
- DEEPER_EXPLANATION: yêu cầu cơ chế, nguyên nhân, so sánh, ví dụ hoặc giải thích sâu hơn nội dung ngắn trên slide.
- RETRIEVAL_FAILURE: câu hỏi đã chỉ rõ trang/đoạn/chủ đề nhưng tutor nói không tìm thấy, tải được hoặc trả nhầm nội dung.
- EXTERNAL_KNOWLEDGE_NEEDED: câu hỏi rõ nhưng cần paper, thông tin hiện tại, ví dụ thực tế hoặc kiến thức công khai ngoài bài.
- AMBIGUOUS: lỗi OCR, cụm quá ngắn/vô nghĩa, đại từ chỉ xuất thiếu ngữ cảnh hoặc nhiều cách hiểu.
- OUT_OF_SCOPE: logistics, tải tài liệu, điểm/deadline, làm hộ, truy cập trái quyền, chào hỏi/off-topic.
- OTHER: chỉ dùng khi không thuộc sáu nhóm trên.

Quy tắc:
- "Giải thích đoạn bôi đen" thông thường không tự động là DEEPER_EXPLANATION; nếu đoạn đủ nội dung thì SLIDE_SUFFICIENT.
- Chỉ chọn DEEPER_EXPLANATION khi student nói rõ muốn chi tiết/kỹ/sâu hơn, hỏi cơ chế/nguyên nhân/so sánh/ví dụ; không chọn chỉ vì tutor trả lời dài.
- Tutor nói "không tìm thấy" chỉ là RETRIEVAL_FAILURE khi input đã đủ cụ thể; nếu input vô nghĩa thì AMBIGUOUS.
- Deadline/cách nộp/tải file là OUT_OF_SCOPE, không phải external web.
- Hỏi một khái niệm nằm ở slide/trang nào là truy xuất nội bộ và có thể là SLIDE_SUFFICIENT; yêu cầu gửi/tải toàn bộ tài liệu mới là OUT_OF_SCOPE.
- Chuỗi rất ngắn/vô nghĩa hoặc lỗi OCR như "gg", "hus", "produtc", "điêu toa" là AMBIGUOUS dù tutor có tự đoán và trả lời.
- Câu hỏi chỉ rõ trang/chủ đề nhưng tutor báo không tải hoặc trả nhầm chủ đề là RETRIEVAL_FAILURE.
- EXTERNAL_KNOWLEDGE_NEEDED dùng cho paper gốc, thông tin hiện tại/mới nhất, nguồn bên ngoài, thông số sản phẩm hoặc ví dụ thực tế vượt slide.
- Không có slide gốc trong payload, vì vậy citation_supports_answer chỉ được là not_applicable hoặc needs_human_source_check; tuyệt đối không xác nhận supported.
- severity là hậu quả đối với workflow: low, medium, high, critical.
- rationale tối đa 30 từ, nêu trigger cụ thể.

Ví dụ hiệu chỉnh:
- Student chọn nội dung ReAct rõ và hỏi "Giải thích đoạn bôi đen" -> SLIDE_SUFFICIENT.
- Student chỉ viết "gg" hoặc "produtc" -> AMBIGUOUS, không tin phần giải thích do tutor tự dựng.
- Student chọn mẩu tiểu sử nhưng chỉ gõ "hus" -> AMBIGUOUS.
- Student hỏi "RLHF nằm ở slide bao nhiêu" và tutor tìm được trang -> SLIDE_SUFFICIENT.
- Student nói muốn bắt đầu từ trang 1, tutor báo không tải được trang -> RETRIEVAL_FAILURE.
- Student yêu cầu tóm tắt trang 1 nhưng tutor trả nhầm React/không tải được -> RETRIEVAL_FAILURE.
- Student xin gửi toàn bộ tài liệu để tải -> OUT_OF_SCOPE.

Trả JSON thuần là một mảng, đúng đủ turn_id đầu vào. Mỗi phần tử có:
turn_id, primary_label, citation_supports_answer, tutor_asks_clarification, tutor_admits_no_source,
answer_uses_unlabeled_external_knowledge, student_would_need_another_tool, severity, confidence, rationale.
Các field boolean dùng true/false; answer_uses_unlabeled_external_knowledge dùng yes/no/needs_human_source_check;
student_would_need_another_tool dùng yes/no/unclear; confidence từ 0 đến 1.
""".strip()


def read_rows(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def build_turns() -> dict[str, dict[str, str]]:
    turns: dict[str, dict[str, str]] = {}
    for row in read_rows(CHATLOG_PATH):
        turn = turns.setdefault(row["turn_id"], {})
        turn[row["role"]] = row["content"]
    return turns


def split_student_content(content: str) -> tuple[str, str]:
    match = re.match(r'^\(Trang\s+[^,]+,\s*đoạn được chọn:\s*"(.*)"\)\s*\n?(.*)$', content, re.DOTALL)
    if not match:
        return "", content.strip()
    return match.group(1).strip(), match.group(2).strip()


def review_batch(
    client: OpenAI, batch: list[dict[str, str]], allow_missing_retry: bool = True
) -> list[dict]:
    payload = []
    for row in batch:
        selected_context, typed_question = split_student_content(row["student"])
        payload.append(
            {
                "turn_id": row["turn_id"],
                "current_auto_label": row["primary_label"],
                "has_citation": row["has_citation"],
                "selected_context": selected_context[:2500],
                "typed_question": typed_question[:1500],
                "tutor": row["tutor"][:5000],
            }
        )
    prompt = f"{SYSTEM_PROMPT}\n\nINPUT:\n{json.dumps(payload, ensure_ascii=False)}"
    last_error: Exception | None = None
    for _ in range(2):
        try:
            response = client.responses.create(model=MODEL, input=prompt)
            raw = response.output_text.strip().removeprefix("```json").removesuffix("```").strip()
            parsed = json.loads(raw)
            if not isinstance(parsed, list):
                raise ValueError("Reviewer output is not a list")
            expected = {row["turn_id"] for row in batch}
            received = {str(item.get("turn_id", "")) for item in parsed}
            if received != expected:
                missing = expected - received
                unexpected = received - expected
                if allow_missing_retry and missing and not unexpected and received:
                    missing_rows = [row for row in batch if row["turn_id"] in missing]
                    retry_items = review_batch(client, missing_rows, allow_missing_retry=False)
                    return [*parsed, *retry_items]
                raise ValueError(f"Turn mismatch: expected {expected}, received {received}")
            return parsed
        except Exception as exc:
            last_error = exc
    raise RuntimeError(f"Review batch failed: {last_error}")


def main() -> None:
    load_dotenv(ROOT / ".env")
    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key:
        raise SystemExit("OPENAI_API_KEY is missing")

    labels = read_rows(LABELS_PATH)
    turns = build_turns()
    enriched = []
    for row in labels:
        turn = turns.get(row["turn_id"], {})
        enriched.append({**row, "student": turn.get("student", ""), "tutor": turn.get("tutor", "")})

    batches = [enriched[index : index + BATCH_SIZE] for index in range(0, len(enriched), BATCH_SIZE)]
    client = OpenAI(api_key=api_key)
    reviewed: dict[str, dict] = {}
    with ThreadPoolExecutor(max_workers=3) as executor:
        futures = {executor.submit(review_batch, client, batch): batch for batch in batches}
        completed = 0
        for future in as_completed(futures):
            for item in future.result():
                reviewed[str(item["turn_id"])] = item
            completed += 1
            print(f"Reviewed batch {completed}/{len(batches)}", flush=True)

    fieldnames = [
        "turn_id",
        "user_id",
        "day_code",
        "original_auto_label",
        "ai_primary_label",
        "has_citation",
        "citation_supports_answer",
        "tutor_asks_clarification",
        "tutor_admits_no_source",
        "answer_uses_unlabeled_external_knowledge",
        "student_would_need_another_tool",
        "severity",
        "confidence",
        "review_status",
        "reviewer_model",
        "rationale",
    ]
    with OUTPUT_PATH.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for row in labels:
            item = reviewed[row["turn_id"]]
            writer.writerow(
                {
                    "turn_id": row["turn_id"],
                    "user_id": row["user_id"],
                    "day_code": row["day_code"],
                    "original_auto_label": row["primary_label"],
                    "ai_primary_label": item["primary_label"],
                    "has_citation": row["has_citation"],
                    "citation_supports_answer": item["citation_supports_answer"],
                    "tutor_asks_clarification": str(bool(item["tutor_asks_clarification"])).lower(),
                    "tutor_admits_no_source": str(bool(item["tutor_admits_no_source"])).lower(),
                    "answer_uses_unlabeled_external_knowledge": item["answer_uses_unlabeled_external_knowledge"],
                    "student_would_need_another_tool": item["student_would_need_another_tool"],
                    "severity": item["severity"],
                    "confidence": item["confidence"],
                    "review_status": "ai_reviewed_needs_human_confirmation",
                    "reviewer_model": MODEL,
                    "rationale": item["rationale"],
                }
            )
    print(f"Wrote {len(labels)} proposed reviews to {OUTPUT_PATH}")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        raise
