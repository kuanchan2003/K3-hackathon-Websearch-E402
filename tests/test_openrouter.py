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


def test_openrouter_web_search_uses_server_tool_and_parses_citation(monkeypatch):
    captured = {}

    def fake_post(url, **kwargs):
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
                ]
            },
        )

    monkeypatch.setattr(ai_service, "settings", fake_settings())
    monkeypatch.setattr(ai_service.httpx, "post", fake_post)
    answer, citations, mode = ai_service.generate_web_answer(
        "Thông tin mới nhất là gì?",
        "Theo tài liệu khóa học: khái niệm cơ bản.",
        [],
    )
    assert "Nguồn ngoài" in answer
    assert citations == [
        {
            "source_type": "web",
            "url": "https://example.edu/research",
            "title": "Research update",
        }
    ]
    assert mode == "openrouter_web:openai/gpt-4o-mini"
    tool = captured["json"]["tools"][0]
    assert tool["type"] == "openrouter:web_search"
    assert tool["parameters"]["max_uses"] == 1
    assert tool["parameters"]["max_total_results"] == 5


def test_web_answer_fails_closed_without_citations(monkeypatch):
    def fake_post(url, **kwargs):
        request = httpx.Request("POST", url)
        return httpx.Response(
            200,
            request=request,
            json={
                "choices": [
                    {"message": {"role": "assistant", "content": "Claim không nguồn."}}
                ]
            },
        )

    monkeypatch.setattr(ai_service, "settings", fake_settings())
    monkeypatch.setattr(ai_service.httpx, "post", fake_post)
    try:
        ai_service.generate_web_answer("Câu hỏi", "Local", [])
    except RuntimeError as exc:
        assert "citation hợp lệ" in str(exc)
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
