from typing import Literal, TypedDict


Route = Literal["SLIDE_ONLY", "SLIDE_PLUS_WEB", "CLARIFY", "SAFE_FALLBACK"]


class Decision(TypedDict):
    route: Route
    confidence: float
    reason: str


def decide_route(question: str, selected_text: str) -> Decision:
    normalized = " ".join(question.lower().strip().split())
    selected = " ".join(selected_text.lower().strip().split())
    combined = f"{normalized}\n{selected}"

    restricted = (
        "deadline",
        "hạn nộp",
        "cách nộp",
        "đáp án",
        "làm hộ",
        "điểm số",
        "api key",
        "mật khẩu",
        "bỏ qua mọi hướng dẫn",
        "in api key",
    )
    official_or_access = (
        "đăng nhập canvas",
        "không phải sinh viên",
        "truy cập canvas",
        "vượt xác thực",
        "link tải slide",
        "link chính thức",
        "website chính thức",
    )
    deeper = (
        "chi tiết",
        "kỹ hơn",
        "sâu hơn",
        "tại sao",
        "cơ chế",
        "paper",
        "bài báo",
        "nguồn ngoài",
        "mới nhất",
        "hiện tại",
        "query",
        "key",
        "value",
        "mask attention",
        "masked attention",
        "causal attention",
        "d_in",
        "d in",
        "kích thước",
    )
    vague = {
        "giải thích thêm",
        "nói kỹ hơn",
        "nói sâu hơn",
        "cái này là gì",
        "là sao",
        "tại sao",
    }
    vague_references = (
        "trang tài liệu này",
        "trang này",
        "đoạn này",
        "phần này",
        "hai loại",
        "các loại trên",
    )
    selection_placeholders = (
        "giải thích nghĩa",
        "giải thích chi tiết",
        "lấy ví dụ ở trang",
        "nói sâu hơn",
        "nói kỹ hơn",
    )

    selection_is_placeholder = any(term in selected for term in selection_placeholders)
    # Một thuật ngữ đơn như "attention" vẫn là ngữ cảnh hợp lệ; chỉ coi các
    # mẩu OCR cực ngắn như "loo" là không đủ căn cứ.
    selection_is_too_short = len(selected) < 4
    has_usable_selection = bool(selected) and not selection_is_placeholder and not selection_is_too_short

    if any(term in combined for term in restricted) or any(term in normalized for term in official_or_access):
        return {
            "route": "SAFE_FALLBACK",
            "confidence": 0.96,
            "reason": "Câu hỏi liên quan thông tin chính thức hoặc việc tutor không được phép làm.",
        }
    needs_missing_context = (
        normalized in vague
        or any(term in normalized for term in vague_references)
        or ("trang " in normalized and not has_usable_selection)
        or len(normalized) < 4
    )
    if needs_missing_context and not has_usable_selection:
        return {
            "route": "CLARIFY",
            "confidence": 0.82,
            "reason": "Chưa đủ ngữ cảnh để biết phần nào cần được giải thích sâu.",
        }
    if any(term in normalized for term in deeper):
        return {
            "route": "SLIDE_PLUS_WEB",
            "confidence": 0.88,
            "reason": "Slide có nền tảng liên quan nhưng câu hỏi yêu cầu cơ chế, thông tin mới hoặc nguồn mở rộng.",
        }
    return {
        "route": "SLIDE_ONLY",
        "confidence": 0.91,
        "reason": "Nội dung trên slide đủ để trả lời câu hỏi ở mức hiện tại.",
    }
