from types import SimpleNamespace

import httpx

from codebase.backend import ai_service, embedding_service


def fake_settings():
    return SimpleNamespace(
        openrouter_api_key="or-test-key",
        openrouter_model="openai/gpt-4o-mini",
        openrouter_base_url="https://openrouter.ai/api/v1",
        openrouter_site_url="http://localhost:8000",
        openrouter_app_name="VLearn Deep Dive Test",
        web_search_enabled=True,
        web_search_kill_switch=False,
        ai_enabled=True,
    )


def test_openrouter_generation_uses_requested_model(monkeypatch):
    captured = {}

    def fake_post(url, **kwargs):
        captured["url"] = url
        captured.update(kwargs)
        request = httpx.Request("POST", url)
        return httpx.Response(
            200,
            request=request,
            json={
                "choices": [
                    {
                        "message": {
                            "role": "assistant",
                            "content": "Câu trả lời local. [E1]",
                        }
                    }
                ]
            },
        )

    monkeypatch.setattr(ai_service, "settings", fake_settings())
    monkeypatch.setattr(ai_service.httpx, "post", fake_post)
    answer, mode = ai_service.generate_local_answer(
        "Self-attention là gì?",
        [
            {
                "document_id": "doc_1",
                "file_name": "attention.pdf",
                "page_start": 1,
                "page_end": 1,
                "text": "Self-attention cho phép token nhìn các token liên quan.",
            }
        ],
    )
    assert answer == "Câu trả lời local. [E1]"
    assert mode == "openrouter:openai/gpt-4o-mini"
    assert captured["url"] == "https://openrouter.ai/api/v1/chat/completions"
    assert captured["json"]["model"] == "openai/gpt-4o-mini"
    assert captured["headers"]["Authorization"] == "Bearer or-test-key"


def test_openrouter_generation_repairs_missing_local_citation(monkeypatch):
    captured = []

    def fake_post(url, **kwargs):
        captured.append(kwargs["json"])
        request = httpx.Request("POST", url)
        content = (
            "Bản nháp chưa có citation."
            if len(captured) == 1
            else "Câu trả lời đã được sửa và bám đúng nguồn. [E1]"
        )
        return httpx.Response(
            200,
            request=request,
            json={
                "choices": [
                    {
                        "message": {
                            "role": "assistant",
                            "content": content,
                        }
                    }
                ]
            },
        )

    monkeypatch.setattr(ai_service, "settings", fake_settings())
    monkeypatch.setattr(ai_service.httpx, "post", fake_post)
    answer, mode = ai_service.generate_local_answer(
        "Tóm tắt slide này",
        [
            {
                "document_id": "doc_1",
                "file_name": "attention.pdf",
                "page_start": 1,
                "page_end": 1,
                "text": "Self-attention cho phép token nhìn các token liên quan.",
            }
        ],
    )

    assert len(captured) == 2
    assert answer.endswith("[E1]")
    assert mode == "openrouter:openai/gpt-4o-mini"
    assert "OUTPUT_CONTRACT" in captured[0]["messages"][1]["content"]
    assert "Valid IDs: E1" in captured[1]["messages"][-1]["content"]


def test_local_citation_validator_rejects_uncited_claim_block():
    evidence = [{"evidence_id": "E1"}]

    assert (
        ai_service._used_evidence(
            "Ý đầu tiên chưa có nguồn.\n\nÝ thứ hai có nguồn. [E1]",
            evidence,
        )
        is None
    )
    assert ai_service._used_evidence(
        "- Ý đầu tiên có nguồn. [E1]\n- Ý thứ hai có nguồn. [E1]",
        evidence,
    ) == evidence


def test_single_evidence_citation_repair_covers_uncited_intro():
    repaired = ai_service._repair_single_evidence_citations(
        (
            "Trang này trình bày hai nhóm nội dung.\n\n"
            "### Nhóm thứ nhất\n"
            "1. Ý đã có citation. [E1]\n"
            "2. Ý còn thiếu citation."
        ),
        "E1",
    )

    assert "Trang này trình bày hai nhóm nội dung. [E1]" in repaired
    assert "2. Ý còn thiếu citation. [E1]" in repaired
    assert ai_service._used_evidence(
        repaired,
        [{"evidence_id": "E1"}],
    ) == [{"evidence_id": "E1"}]
    assert (
        ai_service._repair_single_evidence_citations(
            "Nội dung gắn nhầm nguồn. [E999]",
            "E1",
        )
        == "Nội dung gắn nhầm nguồn. [E999]"
    )


def test_crawled_only_answer_gets_required_source_heading():
    assert ai_service._ensure_grounded_source_heading(
        "Nguồn đã crawl cung cấp nội dung. [E1]",
        [{"source_type": "web_crawl"}],
    ).startswith("## Nội dung web đã crawl\n\n")
    local_answer = "Nội dung PDF. [E1]"
    assert (
        ai_service._ensure_grounded_source_heading(
            local_answer,
            [{"source_type": "local_pdf"}],
        )
        == local_answer
    )


def test_openrouter_web_search_uses_server_tool_and_parses_citation(monkeypatch):
    captured = []

    def fake_post(url, **kwargs):
        captured.append(kwargs)
        request = httpx.Request("POST", url)
        if not kwargs["json"].get("tools"):
            return httpx.Response(
                200,
                request=request,
                json={
                    "choices": [
                        {
                            "message": {
                                "role": "assistant",
                                "content": (
                                    "### Kết quả từ nguồn bên ngoài\n"
                                    "Nghiên cứu có thông tin cập nhật. [W1]"
                                ),
                            }
                        }
                    ],
                    "usage": {"input_tokens": 20, "output_tokens": 10},
                },
            )
        return httpx.Response(
            200,
            request=request,
            json={
                "choices": [
                    {
                        "message": {
                            "role": "assistant",
                            "content": "Theo PDF: ...\n\nNguồn ngoài: ...",
                            "annotations": [
                                {
                                    "type": "url_citation",
                                    "url_citation": {
                                        "url": "https://example.edu/research",
                                        "title": "Research update",
                                        "content": "Evidence",
                                    },
                                }
                            ],
                        }
                    }
                ],
                "usage": {
                    "server_tool_use": {"web_search_requests": 1},
                    "input_tokens": 10,
                    "output_tokens": 5,
                },
            },
        )

    monkeypatch.setattr(ai_service, "settings", fake_settings())
    monkeypatch.setattr(ai_service.httpx, "post", fake_post)
    answer, citations, mode = ai_service.generate_web_answer(
        "Thông tin mới nhất là gì?",
        "Theo tài liệu khóa học: khái niệm cơ bản.",
        [],
    )
    assert "Nghiên cứu có thông tin cập nhật" in answer
    assert citations[0]["source_type"] == "web"
    assert citations[0]["evidence_id"] == "W1"
    assert citations[0]["url"] == "https://example.edu/research"
    assert citations[0]["title"] == "Research update"
    assert citations[0]["relationship"] == "updates"
    assert mode == "openrouter_web:openai/gpt-4o-mini"
    assert len(captured) == 2
    tool = captured[0]["json"]["tools"][0]
    assert tool["type"] == "openrouter:web_search"
    assert tool["parameters"]["max_uses"] == 1
    assert tool["parameters"]["max_total_results"] == 5
    assert "tools" not in captured[1]["json"]


def test_web_answer_fails_closed_without_citations(monkeypatch):
    def fake_post(url, **kwargs):
        request = httpx.Request("POST", url)
        return httpx.Response(
            200,
            request=request,
            json={
                "choices": [
                    {"message": {"role": "assistant", "content": "Claim không nguồn."}}
                ],
                "usage": {"server_tool_use": {"web_search_requests": 1}},
            },
        )

    monkeypatch.setattr(ai_service, "settings", fake_settings())
    monkeypatch.setattr(ai_service.httpx, "post", fake_post)
    try:
        ai_service.generate_web_answer("Câu hỏi", "Local", [])
    except ai_service.OpenRouterError as exc:
        assert exc.code == "WEB_NO_TRUSTED_SOURCES"
    else:
        raise AssertionError("Web answer without citations must be rejected")


def test_openrouter_dense_embedding_contract(monkeypatch):
    captured = {}

    def fake_post(url, **kwargs):
        captured["url"] = url
        captured.update(kwargs)
        request = httpx.Request("POST", url)
        return httpx.Response(
            200,
            request=request,
            json={
                "data": [
                    {"index": 0, "embedding": [0.1, 0.2, 0.3]},
                    {"index": 1, "embedding": [0.4, 0.5, 0.6]},
                ],
                "model": "openai/text-embedding-3-small",
            },
        )

    monkeypatch.setattr(
        embedding_service,
        "settings",
        SimpleNamespace(
            openrouter_api_key="or-test-key",
            openrouter_base_url="https://openrouter.ai/api/v1",
            openrouter_site_url="http://localhost:8000",
            openrouter_app_name="VLearn Test",
            embedding_model="openai/text-embedding-3-small",
            dense_retrieval_enabled=True,
        ),
    )
    monkeypatch.setattr(embedding_service.httpx, "post", fake_post)
    vectors = embedding_service.embed_texts(["xin chào", "hello"])
    assert vectors == [[0.1, 0.2, 0.3], [0.4, 0.5, 0.6]]
    assert captured["url"] == "https://openrouter.ai/api/v1/embeddings"
    assert captured["json"]["model"] == "openai/text-embedding-3-small"
    assert captured["json"]["input_type"] == "search_document"
