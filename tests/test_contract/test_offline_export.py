"""Offline HTML export must neither contact a CDN nor depend on adjacent fonts."""
import asyncio
import base64
from pathlib import Path

import httpx
import pytest

from docutranslate.core import factory
from docutranslate.core.schemas import MarkdownWorkflowParams
from docutranslate.server.core import TranslationService
from docutranslate.utils.resource_utils import resource_path


@pytest.mark.parametrize("default, override, use_cdn", [
    (True, False, False),
    (False, None, False),
    (False, True, True),
    (True, None, True),
])
async def test_markdown_export_respects_cdn_setting(monkeypatch, default, override, use_cdn):
    monkeypatch.setattr(factory, "HTML_CDN", default, raising=False)
    calls = []

    def probe(request):
        calls.append(request.method)
        return httpx.Response(200)

    monkeypatch.setattr(httpx, "get", lambda url, **kw: probe(httpx.Request("GET", url)))
    payload = MarkdownWorkflowParams(
        workflow_type="markdown_based", skip_translate=True, convert_engine="identity",
        md2docx_engine=None,
        html_exporter_options=None if override is None else {"cdn": override},
    )
    service = TranslationService()
    async with httpx.AsyncClient(transport=httpx.MockTransport(probe)) as client:
        service.initialize(client, asyncio.get_running_loop())
        await service.start_translation("offline", payload, b"# Sample\n\n$x^2$", "sample.md")
        state = service.get_task_state("offline")
        try:
            await state["current_task_ref"]
            assert state["download_ready"], state["status_message"]
            html = Path(state["downloadable_files"]["html"]["path"]).read_text(encoding="utf-8")
        finally:
            await service.release_task("offline")

    assert "<h1>Sample</h1>" in html
    if use_cdn:
        assert "s4.zstatic.net" in html
        assert calls
    else:
        assert calls == []
        assert "s4.zstatic.net" not in html
        assert "url(fonts/" not in html
        font = resource_path("static/katex/fonts/KaTeX_Main-Regular.woff2").read_bytes()
        assert "data:font/woff2;base64," + base64.b64encode(font).decode("ascii") in html
