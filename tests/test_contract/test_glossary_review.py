"""Review terms without translating the source or submitting it twice."""
import asyncio
import base64
import csv
import json
from pathlib import Path
from unittest.mock import AsyncMock

import httpx
import pytest
from pydantic import ValidationError

from docutranslate.core.params import resolve_payload
from docutranslate.sdk import Client
from docutranslate.server.core import TranslationService
from test_mcp_workflow_sdk_fixes import FakeService, fake_mcp_server_module


OPTIONS = dict(base_url="http://127.0.0.1:11434/v1", model_id="mock", streaming=False,
               glossary_generate_enable=True, glossary_only=True, concurrent=1, retry=0)


@pytest.fixture
def model(monkeypatch):
    calls = []

    def handler(request):
        payload = json.loads(request.content)
        calls.append(payload)
        system, user = payload["messages"]
        if "glossary extractor" in system["content"]:
            terms = [{"src": "Mars", "dst": "待修订"}] if "Mars" in user["content"] else []
            answer = json.dumps(terms)
        else:
            answer = "地球和火星"
        return httpx.Response(200, json={"choices": [
            {"message": {"content": answer}, "finish_reason": "stop"}
        ]})

    original = httpx.AsyncClient
    monkeypatch.setattr(httpx, "AsyncClient", lambda **kw: original(
        **kw, transport=httpx.MockTransport(handler)
    ))
    return calls


@pytest.mark.asyncio
@pytest.mark.parametrize("name", ["plan.md", "plan.txt"])
async def test_review_only_offers_a_glossary_and_skips_html_probe(model, name):
    service = TranslationService()
    probe = AsyncMock()
    service.initialize(probe, asyncio.get_running_loop())
    payload = resolve_payload({**OPTIONS, "glossary_dict": {"Earth": "地球"}}, name)
    await service.start_translation("review", payload, b"Earth and Mars", name)
    state = service.tasks_state["review"]
    try:
        await state["current_task_ref"]
        assert state["download_ready"] and not state["error_flag"], state["status_message"]
        assert state["downloadable_files"] == {}
        assert "正文未翻译" in state["status_message"]
        probe.head.assert_not_awaited()
        assert len(model) == 1
        assert state["statistics"]["glossary"]["request_count"] == 1
        assert state["statistics"]["translation"] is None
        attachment = Path(state["attachment_files"]["glossary"]["path"])
        with attachment.open(encoding="utf-8-sig", newline="") as stream:
            assert list(csv.reader(stream)) == [
                ["src", "dst"], ["Earth", "地球"], ["mars", "待修订"]
            ]
    finally:
        await service.release_task("review")
    assert not attachment.exists()


@pytest.mark.asyncio
async def test_empty_extraction_does_not_report_a_translated_document(model):
    service = TranslationService()
    service.main_event_loop = asyncio.get_running_loop()
    payload = resolve_payload(OPTIONS, "plan.txt")
    await service.start_translation("empty", payload, b"Hello", "plan.txt")
    state = service.tasks_state["empty"]
    try:
        await state["current_task_ref"]
        assert len(model) == 1
        assert state["error_flag"] and not state["download_ready"]
        assert "术语表" in state["status_message"]
        assert not state["downloadable_files"]
    finally:
        await service.release_task("empty")


def test_sdk_review_then_translate_uses_corrected_terms(tmp_path, model):
    source = tmp_path / "plan.md"
    source.write_text("Earth and Mars", encoding="utf-8")
    client = Client()
    result = client.translate(str(source), **OPTIONS)
    assert result.supported_formats == []
    assert "glossary" in result.attachments.attachment_dict
    with pytest.raises(ValueError):
        result.export()
    result = client.translate(str(source), **{**OPTIONS, "glossary_only": False,
                                             "glossary_generate_enable": False,
                                             "glossary_dict": {"mars": "火星"}})
    assert "markdown" in result.supported_formats
    assert len(model) == 2
    assert "mars=>火星" in model[1]["messages"][-1]["content"]


@pytest.mark.parametrize("conflict", [{"skip_translate": True}, {"glossary_generate_enable": False}])
def test_review_requires_explicit_generation_and_model_access(conflict):
    with pytest.raises(ValidationError, match="glossary_only"):
        resolve_payload({**OPTIONS, **conflict}, "plan.md")


@pytest.mark.asyncio
@pytest.mark.parametrize("endpoint", ["json", "file", "flat"])
async def test_review_request_reaches_service(monkeypatch, endpoint):
    import docutranslate.app as module

    submit = AsyncMock(return_value={"task_started": True, "task_id": "review"})
    monkeypatch.setattr(module.translation_service, "start_translation", submit)
    monkeypatch.setattr(module.translation_service, "get_task_state", lambda _: {"download_ready": True})
    transport = httpx.ASGITransport(app=module.app)
    payload = {**OPTIONS, "workflow_type": "auto"}
    files = {"file": ("plan.md", b"Mars")}
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        if endpoint == "json":
            response = await client.post("/service/translate", json={
                "file_name": "plan.md", "file_content": base64.b64encode(b"Mars").decode(),
                "payload": payload,
            })
        elif endpoint == "file":
            response = await client.post("/service/translate/file", files=files,
                                         data={"payload": json.dumps(payload)})
        else:
            response = await client.post("/service/flat-translate", files=files, data=payload)
    assert response.status_code == 200, response.text
    assert submit.await_args.kwargs["payload"].glossary_only


@pytest.mark.asyncio
async def test_mcp_can_submit_review_only(fake_mcp_server_module, tmp_path):
    service = FakeService()
    server = fake_mcp_server_module.create_mcp_server(translation_service=service)
    source = tmp_path / "review.md"
    source.write_bytes(b"Mars")
    response = await server.tools["submit_task"](str(source), **OPTIONS)
    assert response.startswith("Translation task submitted"), response
    assert service.payloads[-1].glossary_only
