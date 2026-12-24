"""Task status must distinguish a complete translation from a partial one.

When every request of a chunk fails, the chunk is replaced by its source text and
the export still succeeds. Before this fix the task reported
``error_flag=False`` / ``progress_percent=100`` / ``"翻译完成！"``, so batch callers
could not tell a fully translated file from one whose chunks all fell back to the
original text (issue #62). The failure count was only reachable by reading
``statistics.total.unresolved_errors`` and nothing surfaced it.
"""
import asyncio
import json
import time

import pytest

from docutranslate.agents import agent as agent_module
from docutranslate.core.schemas import MarkdownWorkflowParams
from docutranslate.core.task_status import (
    is_partial,
    stage_statistics,
    task_status,
    task_statistics,
)
from docutranslate.server.core import TranslationService, _create_default_task_state
from test_mcp_workflow_sdk_fixes import fake_mcp_server_module

MARKDOWN = (
    "# Title\n\n"
    + "\n\n".join(f"Paragraph {i} with enough English text to be chunked." for i in range(30))
    + "\n"
).encode()


def _statistics(unresolved: int, requests: int, glossary_errors=None) -> dict:
    def counters(errors, count):
        return {"request_count": count, "unresolved_errors": errors,
                "unresolved_error_rate": errors / count if count else 0.0}

    glossary_requests = 0 if glossary_errors is None else 2
    return {
        "glossary": None if glossary_errors is None else counters(glossary_errors, glossary_requests),
        "translation": counters(unresolved, requests),
        "total": counters(unresolved + (glossary_errors or 0), requests + glossary_requests),
    }


def _register(service, task_id: str) -> dict:
    state = _create_default_task_state()
    state.update(task_start_time=time.time(), original_filename_stem="demo",
                 original_filename="demo.md")
    service.tasks_state[task_id] = state
    service.tasks_log_queues[task_id] = asyncio.Queue()
    service.tasks_log_histories[task_id] = []
    return state


def _payload(**overrides) -> MarkdownWorkflowParams:
    options = dict(
        workflow_type="markdown_based",
        convert_engine="identity",
        base_url="https://example.invalid/v1",
        api_key="test-key",
        model_id="mock-model",
        to_lang="简体中文",
        chunk_size=400,
        concurrent=1,
        timeout=5,
        connect_timeout=2,
        read_timeout=5.0,
        retry=0,
        streaming=False,
        system_proxy_enable=False,
    )
    options.update(overrides)
    return MarkdownWorkflowParams(**options)


@pytest.fixture
def failing_llm(monkeypatch):
    """Route every LLM request to a transport that always answers HTTP 500."""
    import httpx

    transport = httpx.MockTransport(
        lambda request: httpx.Response(
            500, json={"error": {"message": "synthetic"}}, request=request
        )
    )
    real_client = httpx.AsyncClient

    class PatchedClient(real_client):
        def __init__(self, *args, **kwargs):
            kwargs["transport"] = transport
            super().__init__(*args, **kwargs)

    monkeypatch.setattr(agent_module.httpx, "AsyncClient", PatchedClient)
    return transport


@pytest.mark.parametrize("statistics", [None, {}, {"translation": None}, {"total": {"unresolved_errors": 1}}])
def test_missing_translation_statistics_do_not_imply_source_fallback(statistics):
    assert stage_statistics(statistics, "translation") == {
        "request_count": 0, "unresolved_errors": 0, "unresolved_error_rate": 0.0}
    assert not is_partial({"download_ready": True, "statistics": statistics})


@pytest.mark.parametrize("state,expected", [
    ({"is_processing": True}, False),
    ({"cancelled": True, "download_ready": True, "statistics": _statistics(2, 2)}, False),
    ({"error_flag": True, "download_ready": True, "statistics": _statistics(2, 2)}, False),
    ({"download_ready": False, "statistics": _statistics(2, 2)}, False),
    ({"download_ready": True, "statistics": _statistics(0, 2)}, False),
    ({"download_ready": True, "statistics": _statistics(1, 2)}, True),
])
def test_is_partial_only_for_finished_tasks_with_failed_chunks(state, expected):
    assert is_partial(state) is expected


def test_status_stays_completed_so_downloads_keep_working():
    """``is_partial`` must not turn a downloadable result into an error status."""
    state = {"download_ready": True, "statistics": _statistics(2, 2)}
    assert task_status(state) == "completed"
    assert is_partial(state) is True


@pytest.mark.asyncio
async def test_failed_chunks_are_reported_in_status_and_statistics(failing_llm):
    """A task whose chunks all fail keeps its files, but says so."""
    service = TranslationService()
    service.main_event_loop = asyncio.get_running_loop()
    service.httpx_client = None
    task_id = "partial-report-test"
    state = _register(service, task_id)

    await service._perform_translation(task_id, _payload(), MARKDOWN, "demo.md")

    statistics = state["statistics"]
    totals = stage_statistics(statistics, "translation")
    assert totals["request_count"] > 0
    assert totals["unresolved_errors"] == totals["request_count"]

    # Still downloadable and still not an error: degraded output is not a crash.
    assert state["error_flag"] is False
    assert state["download_ready"] is True
    assert state["downloadable_files"]

    message = state["status_message"]
    assert "翻译完成" in message
    assert f"{totals['unresolved_errors']}/{totals['request_count']}" in message
    assert "保留了原文" in message
    assert is_partial(state) is True
    assert task_status(state) == "completed"
    assert task_statistics(state) is statistics

    await service.release_task(task_id)


@pytest.mark.asyncio
@pytest.mark.parametrize("translation_errors", [0, 1])
@pytest.mark.parametrize("glossary_errors", [0, 1])
async def test_stage_failures_reported_separately(
    translation_errors, glossary_errors, fake_mcp_server_module, monkeypatch
):
    import docutranslate.app as app

    statistics = _statistics(translation_errors, 3, glossary_errors)
    service = TranslationService()
    service.main_event_loop = asyncio.get_running_loop()
    service.httpx_client = None
    task_id = "complete-report-test"
    state = _register(service, task_id)

    class Workflow:
        def read_bytes(self, **kwargs):
            pass

        async def translate_async(self):
            pass

        def get_attachment(self):
            return None

        def get_statistics(self):
            return statistics

    service._create_workflow = lambda *args, **kwargs: Workflow()
    service._build_export_map = lambda *args, **kwargs: {
        "markdown": (lambda: "# done", "demo_translated.md", True)
    }

    await service._perform_translation(task_id, _payload(), MARKDOWN, "demo.md")

    assert state["error_flag"] is False
    assert state["download_ready"] is True
    monkeypatch.setattr(app, "translation_service", service)
    http_status = json.loads((await app.service_get_status(task_id)).body)
    server = fake_mcp_server_module.create_mcp_server(translation_service=service)
    mcp_text = await server.tools["get_task_status"](task_id)
    headline = mcp_text.splitlines()[0]
    mcp_status = json.loads(mcp_text.split("Full status details:")[1])
    for status in (http_status, mcp_status):
        assert status["status"] == "completed"
        assert status["is_partial"] is bool(translation_errors)
        assert status["statistics"] == statistics
        assert status["download_ready"] is True
    message = http_status["status_message"]
    assert ("1/3 个正文分块" in message) == bool(translation_errors)
    assert ("保留了原文" in message) == bool(translation_errors)
    assert ("1/2 个术语表提取请求失败" in message) == bool(glossary_errors)
    assert ("1/3 chunks failed" in headline) == bool(translation_errors)
    assert ("1/2 glossary extraction requests failed" in headline) == bool(glossary_errors)
    if not translation_errors and not glossary_errors:
        assert message.startswith("翻译完成！")
        assert headline == "Translation completed successfully!"
    await service.release_task(task_id)
