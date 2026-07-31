from __future__ import annotations

import os

from openai import OpenAI

from router import Decision
from source_validator import (
    TRUSTED_WEB_DOMAINS,
    citation_is_trusted,
    rejected_citation_domains,
    web_citations,
)


WEB_SEARCH_MODEL = os.getenv("OPENAI_WEB_SEARCH_MODEL", "gpt-4.1-mini")


def trusted_search_hint(question: str) -> str:
    normalized = question.lower()
    if "react" in normalized:
        return "ReAct Synergizing Reasoning and Acting in Language Models original paper arxiv"
    if "d_in" in normalized or "d in" in normalized or "kích thước" in normalized:
        return "GPT-4 Technical Report architecture size not disclosed OpenAI official"
    if "hướng nghiên cứu" in normalized or "nghiên cứu ai" in normalized:
        return "Stanford AI Index report current AI research trends official"
    if "transformer" in normalized or "token" in normalized:
        return "Attention Is All You Need BERT contextual token representation original papers arxiv"
    if "attention" in normalized or "head" in normalized:
        return "Attention Is All You Need original Transformer paper arxiv multi-head causal mask"
    return f"{question} original paper official documentation"


def web_answer(
    client: OpenAI,
    decision: Decision,
    *,
    resolved_question: str,
    selected_text: str,
    slide_content: str,
    conversation: str,
    slide_source: dict[str, str],
    router_model: str,
) -> dict:
    prompt = f"""
Bạn là AI Tutor VLearn. Bắt buộc dùng web search trước khi trả lời.

Nhiệm vụ:
1. Chỉ viết phần kiến thức mở rộng từ kết quả web search. Không viết phần "Theo bài giảng";
   chương trình sẽ tự ghép phần đó từ slide để tránh trộn nguồn.
2. Trả lời trực tiếp câu hỏi trong phần kiến thức mở rộng.
3. Chỉ dùng paper gốc, tài liệu chính thức, trường đại học hoặc tổ chức nghiên cứu.
4. Nếu thông số của một model không được công khai, phải nói rõ; không suy ra từ model khác.
5. Không tạo URL. Giữ citation do web search cung cấp.
6. Khi tìm kiếm, chỉ chấp nhận các domain sau: {', '.join(TRUSTED_WEB_DOMAINS)}.
   Nếu không tìm được nguồn trong danh sách này, nói rằng chưa đủ nguồn thay vì dùng wiki/blog.
7. Citation phải trực tiếp hỗ trợ phát biểu ngay trước nó. Với khái niệm nền tảng, ưu tiên
   paper giới thiệu kiến trúc hoặc tài liệu framework chính thức; không dùng paper ứng dụng
   về chủ đề khác chỉ vì có cùng từ khóa.
8. Dùng truy vấn định hướng sau và không mở rộng sang nghiên cứu lệch chủ đề:
   {trusted_search_hint(resolved_question)}

Slide: {slide_content}
Đoạn được chọn: {selected_text or '[không có]'}
Hội thoại gần nhất:
{conversation}
Câu hỏi đã làm rõ theo hội thoại:
{resolved_question}

Trả lời tiếng Việt, không thêm tiêu đề và không nhắc lại nội dung slide.
"""
    response = client.responses.create(
        model=WEB_SEARCH_MODEL,
        tools=[
            {
                "type": "web_search",
                "search_context_size": "medium",
            }
        ],
        tool_choice="required",
        input=prompt,
    )
    citations = web_citations(response)
    citations_are_trusted = bool(citations) and all(
        citation_is_trusted(item) for item in citations
    )
    if not citations_are_trusted:
        retry_prompt = f"""
Lần tìm kiếm trước không trả nguồn trực tiếp đủ tin cậy. Hãy tìm lại để trả lời đúng câu hỏi:
{resolved_question}

Bắt buộc giới hạn truy vấn vào một hoặc nhiều domain sau:
{', '.join(TRUSTED_WEB_DOMAINS)}

Truy vấn tìm kiếm gợi ý: {trusted_search_hint(resolved_question)}

Ưu tiên paper gốc hoặc tài liệu chính thức định nghĩa trực tiếp khái niệm. Không dùng wiki,
blog tổng hợp hoặc paper ứng dụng lệch chủ đề. Chỉ viết phần kiến thức mở rộng, không viết
tiêu đề và không diễn đạt lại slide.
"""
        response = client.responses.create(
            model=WEB_SEARCH_MODEL,
            tools=[{"type": "web_search", "search_context_size": "high"}],
            tool_choice="required",
            input=retry_prompt,
        )
        citations = web_citations(response)
        citations_are_trusted = bool(citations) and all(
            citation_is_trusted(item) for item in citations
        )
    if not citations_are_trusted:
        rejected_domains = rejected_citation_domains(citations)
        return {
            "role": "assistant",
            "content": (
                "Mình xác định câu hỏi cần kiến thức ngoài bài giảng nhưng chưa nhận được "
                "nguồn có thể kiểm chứng. Mình sẽ không trả lời từ trí nhớ model. Bạn có thể "
                "thử lại hoặc chuyển câu hỏi cho TA."
            ),
            "route": "SAFE_FALLBACK",
            "confidence": decision["confidence"],
            "reason": (
                "Web search không trả citation hợp lệ từ nguồn học thuật/chính thức. "
                f"Domain bị loại: {', '.join(rejected_domains) or 'không có citation'}."
            ),
            "sources": [],
            "mode": f"AI thật · {router_model}",
            "web_verified": False,
        }
    return {
        "role": "assistant",
        "content": (
            f"**Theo bài giảng**\n\n{slide_content}\n\n"
            f"**Kiến thức mở rộng**\n\n{response.output_text.strip()}"
        ),
        "route": "SLIDE_PLUS_WEB",
        "confidence": decision["confidence"],
        "reason": decision["reason"],
        "sources": [slide_source, *citations],
        "mode": f"Router {router_model} · Web {WEB_SEARCH_MODEL}",
        "web_verified": True,
    }
