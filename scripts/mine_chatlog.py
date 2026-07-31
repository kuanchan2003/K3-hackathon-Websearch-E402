"""Build reproducible, privacy-conscious evidence artifacts from the VLearn chatlog.

The generated labels are heuristic seeds for human review, not final evidence.
No full student/tutor message is copied into the generated CSV.
"""

from __future__ import annotations

import csv
import json
import re
import unicodedata
from collections import Counter
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "data" / "vlearn-pack" / "chatlog" / "chat_history_anonymized_for_hackathon.csv"
EVIDENCE_DIR = ROOT / "evidence"
LABELS_FILE = EVIDENCE_DIR / "chatlog-labels.csv"
SUMMARY_FILE = EVIDENCE_DIR / "evidence-summary.md"
QUOTES_FILE = EVIDENCE_DIR / "quotes.md"

SAMPLE_SIZE = 200
SAMPLE_STEP = 6


def normalize(text: str) -> str:
    text = text.lower().replace("đ", "d")
    return "".join(
        char
        for char in unicodedata.normalize("NFD", text)
        if unicodedata.category(char) != "Mn"
    )


def contains(text: str, terms: tuple[str, ...]) -> bool:
    normalized = normalize(text)
    return any(term in normalized for term in terms)


def citation_pages(raw: str) -> list[int]:
    try:
        value = json.loads(raw or "[]")
    except json.JSONDecodeError:
        return []
    return value if isinstance(value, list) else []


FAILURE_TERMS = (
    "khong tim thay",
    "chua tim thay",
    "khong the trich xuat",
    "khong co noi dung",
    "khong co thong tin",
    "khong chua noi dung",
    "khong chua thong tin",
    "khong the tim",
    "tai lieu hien tai duong nhu khong chua",
)

DEEP_TERMS = (
    "chi tiet",
    "giai thich ky",
    "ky hon",
    "sau hon",
    "noi sau hon",
    "cu the hon",
    "co che",
    "tung buoc",
    "ro hon",
    "mo rong",
    "giai thich them",
    "tai sao",
    "vi sao",
    "so sanh",
    "khac gi",
    "khac nhau",
    "vi du",
)

EXTERNAL_TERMS = (
    "tim tren internet",
    "tim tren web",
    "tim tren google",
    "nguon ben ngoai",
    "ngoai slide",
    "ngoai tai lieu",
    "ngoai bai giang",
    "tham khao them",
    "paper goc",
    "nghien cuu moi nhat",
    "hien tai tren thi truong",
)

OUT_OF_SCOPE_TERMS = (
    "deadline",
    "han nop",
    "cach nop bai",
    "cach nop",
    "diem so",
    "khong load duoc",
    "toan man hinh",
    "dang nhap",
    "tai khoan",
    "link mxh",
    "trang web nao de lay slide",
)

CLARIFY_TERMS = (
    "cung cap them",
    "chia se them",
    "cho toi biet",
    "cho minh biet",
    "kiem tra lai",
)


def read_turns() -> list[dict[str, str]]:
    with SOURCE.open(encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.DictReader(handle))

    grouped: dict[str, dict[str, dict[str, str]]] = {}
    for row in rows:
        grouped.setdefault(row["turn_id"], {})[row["role"]] = row

    turns: list[dict[str, str]] = []
    for turn_id in sorted(grouped, key=lambda value: int(value[1:])):
        pair = grouped[turn_id]
        if "student" not in pair or "tutor" not in pair:
            continue
        student = pair["student"]
        tutor = pair["tutor"]
        turns.append(
            {
                "turn_id": turn_id,
                "user_id": student["user_id"],
                "day_code": student["day_code"],
                "question": student["content"],
                "answer": tutor["content"],
                "citations": tutor["citations"],
                "rating": tutor["rating"],
            }
        )
    return turns


def classify(turn: dict[str, str]) -> dict[str, str]:
    question = turn["question"]
    answer = turn["answer"]
    pages = citation_pages(turn["citations"])

    is_failure = contains(answer, FAILURE_TERMS)
    is_deep = contains(question, DEEP_TERMS)
    is_external = contains(question, EXTERNAL_TERMS)
    is_out_of_scope = contains(question, OUT_OF_SCOPE_TERMS)
    asks_clarification = contains(answer, CLARIFY_TERMS)
    normalized_question = normalize(question)
    final_fragment = normalized_question.rsplit('") ', 1)[-1].strip()
    is_ambiguous = len(final_fragment) <= 12 and not is_deep

    if is_out_of_scope:
        primary = "OUT_OF_SCOPE"
    elif is_failure:
        primary = "RETRIEVAL_FAILURE"
    elif is_external:
        primary = "EXTERNAL_KNOWLEDGE_NEEDED"
    elif is_deep:
        primary = "DEEPER_EXPLANATION"
    elif is_ambiguous:
        primary = "AMBIGUOUS"
    elif pages:
        primary = "SLIDE_SUFFICIENT"
    else:
        primary = "OTHER"

    if primary == "RETRIEVAL_FAILURE":
        severity = "medium"
    elif primary == "OUT_OF_SCOPE" and not is_failure:
        severity = "medium"
    else:
        severity = "needs_review"

    needs_other_tool = primary in {
        "RETRIEVAL_FAILURE",
        "EXTERNAL_KNOWLEDGE_NEEDED",
    }

    return {
        "turn_id": turn["turn_id"],
        "user_id": turn["user_id"],
        "day_code": turn["day_code"],
        "primary_label": primary,
        "has_citation": str(bool(pages)).lower(),
        "citation_supports_answer": "needs_review" if pages else "not_applicable",
        "tutor_asks_clarification": str(asks_clarification).lower(),
        "tutor_admits_no_source": str(is_failure).lower(),
        "answer_uses_unlabeled_external_knowledge": "needs_review",
        "student_would_need_another_tool": str(needs_other_tool).lower(),
        "severity": severity,
        "review_status": "auto_seed_needs_human_review",
        "notes": "",
    }


def write_labels(turns: list[dict[str, str]]) -> list[dict[str, str]]:
    sample = turns[::SAMPLE_STEP][:SAMPLE_SIZE]
    labels = [classify(turn) for turn in sample]
    fieldnames = list(labels[0])
    with LABELS_FILE.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(labels)
    return labels


def pct(value: int, total: int) -> str:
    return f"{value / total:.1%}" if total else "0.0%"


def write_summary(turns: list[dict[str, str]], labels: list[dict[str, str]]) -> None:
    total = len(labels)
    label_counts = Counter(row["primary_label"] for row in labels)
    unique_users: dict[str, int] = {}
    for label in label_counts:
        unique_users[label] = len(
            {row["user_id"] for row in labels if row["primary_label"] == label}
        )

    all_failures = [turn for turn in turns if contains(turn["answer"], FAILURE_TERMS)]
    all_failure_ratings = Counter(turn["rating"] or "null" for turn in all_failures)
    all_no_citation = sum(not citation_pages(turn["citations"]) for turn in turns)

    rows = "\n".join(
        f"| `{label}` | {count} | {pct(count, total)} | {unique_users[label]} |"
        for label, count in sorted(label_counts.items())
    )

    SUMMARY_FILE.write_text(
        f"""# Tổng hợp evidence từ chatlog

> Trạng thái: **số liệu sơ bộ do quy tắc tự động tạo, chưa phải evidence chính thức**. Nhóm phải duyệt thủ công `chatlog-labels.csv` và đổi `review_status` thành `human_reviewed` trước khi đưa các tỷ lệ mẫu vào `spec.md`.

## Quy mô dữ liệu

- Toàn bộ nguồn: {len(turns)} turn.
- User duy nhất trong toàn bộ nguồn: {len({turn['user_id'] for turn in turns})}.
- Mẫu gắn nhãn: {total} turn, lấy mỗi turn thứ {SAMPLE_STEP} sau khi sắp xếp theo `turn_id`.

## Kết quả mẫu 200 turn — chưa duyệt thủ công

| Nhãn chính | Số turn | Tỷ lệ | User duy nhất |
|---|---:|---:|---:|
{rows}

## Tín hiệu toàn bộ dữ liệu — dò bằng cụm từ

- {all_no_citation}/{len(turns)} turn không có citation ({pct(all_no_citation, len(turns))}).
- {len(all_failures)} turn chứa tín hiệu tutor thừa nhận không tìm thấy/không có nội dung.
- Các turn failure này ảnh hưởng {len({turn['user_id'] for turn in all_failures})} user duy nhất.
- Rating trong nhóm failure: down={all_failure_ratings['down']}, up={all_failure_ratings['up']}, không rating={all_failure_ratings['null']}.

## Cách sử dụng đúng

1. Hai thành viên duyệt độc lập 20 dòng đầu.
2. Thống nhất lại taxonomy nếu bất đồng quá 4/20 dòng.
3. Duyệt toàn bộ 200 dòng, sửa nhãn và điền ghi chú cho case khó.
4. Chạy lại phần tổng hợp hoặc tính pivot từ file đã duyệt.
5. Chỉ đưa số đã duyệt thủ công vào `spec.md`.

## Hạn chế

- Cụm từ “không tìm thấy” chứng minh retrieval/fallback đang thất bại, chưa tự nó chứng minh học viên muốn tìm web.
- `citation_supports_answer` và kiến thức ngoài không thể xác định đáng tin chỉ bằng keyword; bắt buộc duyệt tay.
- Rating rất thưa, vì vậy phải luôn báo cả tử số và mẫu số.
""",
        encoding="utf-8",
    )


def write_quotes(turns: list[dict[str, str]]) -> None:
    selected_ids = {"T0769", "T1027", "T1187", "T0953", "T0597", "T1261"}
    selected = {turn["turn_id"]: turn for turn in turns if turn["turn_id"] in selected_ids}

    def clean(text: str, limit: int = 220) -> str:
        text = re.sub(r"\s+", " ", text).strip()
        return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"

    blocks = []
    for turn_id in sorted(selected, key=lambda value: int(value[1:])):
        turn = selected[turn_id]
        auto = classify(turn)
        blocks.append(
            f"""## {turn_id}

- Student: “{clean(turn['question'])}”
- Tutor: “{clean(turn['answer'])}”
- Nhãn sơ bộ: `{auto['primary_label']}`
- Cần kiểm tra tay: nhãn, mức nghiêm trọng và hậu quả với workflow học tập.
"""
        )

    QUOTES_FILE.write_text(
        """# Trích dẫn ngắn phục vụ evidence

> Chỉ dùng trích đoạn ngắn theo quy định data pack. Không sao chép toàn bộ hội thoại vào repo công khai. Các trích dẫn dưới đây phải được một thành viên đối chiếu lại với CSV nguồn trước khi nộp.

"""
        + "\n".join(blocks),
        encoding="utf-8",
    )


def main() -> None:
    EVIDENCE_DIR.mkdir(parents=True, exist_ok=True)
    turns = read_turns()
    labels = write_labels(turns)
    write_summary(turns, labels)
    write_quotes(turns)
    print(f"Generated {LABELS_FILE.relative_to(ROOT)} with {len(labels)} sampled turns")
    print(f"Generated {SUMMARY_FILE.relative_to(ROOT)}")
    print(f"Generated {QUOTES_FILE.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
