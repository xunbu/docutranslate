"""MinerU 4.1+ Tasks API (/v1/tasks) transport tests for MineruV1."""

from __future__ import annotations

import asyncio
import io
import json
import logging
import zipfile
from pathlib import Path
from types import SimpleNamespace

import httpx
import pytest

from docutranslate.converter.x2md.mineru_v1 import MineruV1


def _make_zip(md: str = "# Markdown\n\nBody") -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("markdown.md", md)
        zf.writestr("images/0.webp", b"fake-webp")
    return buf.getvalue()


def _make_cfg(**kw):
    defaults = dict(
        api_key="secret-mineru-key",
        backend="hybrid-engine",
        effort="medium",
        parse_method="auto",
        start_page_id=0,
        end_page_id=99999,
        formula_enable=True,
        table_enable=True,
        image_analysis=True,
        server_url=None,
        lang_list=None,
    )
    defaults.update(kw)
    return SimpleNamespace(**defaults)


def _make_doc(name="doc.pdf", content=b"%PDF-1.4\npayload\n"):
    return SimpleNamespace(name=name, suffix=Path(name).suffix, content=content)


def _adapter(cfg=None, **kw):
    opts = dict(task_timeout=30, poll_interval=0.01, transfer_timeout=60, logger=logging.getLogger("test"))
    opts.update(kw)
    return MineruV1("http://mineru.local:8000", cfg or _make_cfg(), **opts)


def test_tasks_sync_full_upload_poll_and_zip():
    expected_zip = _make_zip()
    polls = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if url.endswith("/v1/health"):
            return httpx.Response(200, json={
                "features": {"task_output_formats": ["default"], "sources": ["upload", "url"]},
            })
        if url.endswith("/v1/tasks") and request.method == "POST":
            assert request.headers.get("authorization") == "Bearer secret-mineru-key"
            body = json.loads(request.content.decode())
            assert body["tier"] == "standard"
            assert body["output_formats"] == ["default"]
            f = body["files"][0]
            assert f["file_name"] == "doc.pdf" and len(f["sha256sum"]) == 64 and "source" not in f
            assert f.get("page_range") == "all"
            return httpx.Response(202, json={
                "task_id": "job_1", "status": "running",
                "files": [{"upload": {"url": "http://mineru.local:8000/up/1", "headers": {"Content-Type": "application/octet-stream"}}}],
            })
        if url.endswith("/up/1") and request.method == "PUT":
            assert request.headers.get("authorization") == "Bearer secret-mineru-key"
            assert request.content == b"%PDF-1.4\npayload\n"
            return httpx.Response(200, json={})
        if url.endswith("/v1/tasks/job_1"):
            polls["n"] += 1
            if polls["n"] == 1:
                return httpx.Response(200, json={"task_id": "job_1", "status": "running"})
            return httpx.Response(200, json={
                "task_id": "job_1", "status": "completed",
                "files": [{"status": "completed", "file_id": "f1", "result_url": "http://mineru.local:8000/v1/files/f1/content"}],
            })
        if url.endswith("/v1/files/f1/content"):
            return httpx.Response(200, content=expected_zip)
        return httpx.Response(404)

    client = httpx.Client(transport=httpx.MockTransport(handler), follow_redirects=False)
    assert _adapter().run(client, _make_doc()) == expected_zip


def test_tasks_async_cache_hit_and_cross_origin_redirect_no_bearer():
    expected_zip = _make_zip("cached")
    puts = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if request.method == "PUT":
            puts["n"] += 1
        if url.endswith("/v1/health"):
            return httpx.Response(200, json={"features": {"task_output_formats": ["default"], "sources": ["upload"]}})
        if url.endswith("/v1/tasks") and request.method == "POST":
            return httpx.Response(202, json={"task_id": "t_cache", "status": "running", "files": [{"file_id": "fc"}]})
        if url.endswith("/v1/tasks/t_cache"):
            return httpx.Response(200, json={
                "task_id": "t_cache", "status": "completed",
                "files": [{"status": "completed", "file_id": "fc", "result_url": "/v1/files/fc/content"}],
            })
        if url.endswith("/v1/files/fc/content"):
            assert request.headers.get("authorization") == "Bearer secret-mineru-key"
            return httpx.Response(302, headers={"Location": "https://cdn.example.test/signed.zip"})
        if url.startswith("https://cdn.example.test/"):
            assert "authorization" not in {k.lower() for k in request.headers}
            return httpx.Response(200, content=expected_zip)
        return httpx.Response(404)

    async def _run():
        client = httpx.AsyncClient(transport=httpx.MockTransport(handler), follow_redirects=False)
        try:
            return await _adapter().run_async(client, _make_doc())
        finally:
            await client.aclose()

    assert asyncio.run(_run()) == expected_zip
    assert puts["n"] == 0


def test_tasks_failed_job_raises_detail():
    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if url.endswith("/v1/health"):
            return httpx.Response(200, json={"features": {"task_output_formats": ["default"], "sources": ["upload"]}})
        if url.endswith("/v1/tasks") and request.method == "POST":
            return httpx.Response(202, json={"task_id": "t_fail", "status": "pending", "files": []})
        if url.endswith("/v1/tasks/t_fail"):
            return httpx.Response(200, json={"task_id": "t_fail", "status": "failed", "files": [{"status": "failed", "error": {"code": "parse_failed", "message": "corrupt"}}]})
        return httpx.Response(404)

    client = httpx.Client(transport=httpx.MockTransport(handler), follow_redirects=False)
    with pytest.raises(RuntimeError, match="corrupt|t_fail"):
        _adapter().run(client, _make_doc())


def test_tasks_cross_origin_upload_no_bearer_and_result_url_fallback():
    expected_zip = _make_zip("cross-origin upload")

    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if url.endswith("/v1/health"):
            return httpx.Response(200, json={"features": {"task_output_formats": ["default"], "sources": ["upload"]}})
        if url.endswith("/v1/tasks") and request.method == "POST":
            return httpx.Response(202, json={
                "task_id": "t_s3", "status": "running",
                "files": [{"upload": {"url": "https://s3.example.test/bucket/key?sig=abc", "headers": {}}}],
            })
        if url.startswith("https://s3.example.test/"):
            assert "authorization" not in {k.lower() for k in request.headers}, "Bearer leaked to presigned S3 URL"
            return httpx.Response(200)
        if url.endswith("/v1/tasks/t_s3"):
            # No result_url returned -> must fall back to /v1/files/{file_id}/content
            return httpx.Response(200, json={
                "task_id": "t_s3", "status": "completed",
                "files": [{"status": "completed", "file_id": "ff_1"}],
            })
        if url.endswith("/v1/files/ff_1/content"):
            assert request.headers.get("authorization") == "Bearer secret-mineru-key"
            return httpx.Response(200, content=expected_zip)
        return httpx.Response(404)

    client = httpx.Client(transport=httpx.MockTransport(handler), follow_redirects=False)
    assert _adapter().run(client, _make_doc()) == expected_zip


def test_tasks_create_http_error_and_waiting_file_without_url_fail_fast():
    def handler_422(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if url.endswith("/v1/health"):
            return httpx.Response(200, json={"features": {"task_output_formats": ["default"], "sources": ["upload", "url"]}})
        if url.endswith("/v1/tasks") and request.method == "POST":
            return httpx.Response(422, json={"detail": "bad tier"})
        return httpx.Response(404)

    client = httpx.Client(transport=httpx.MockTransport(handler_422), follow_redirects=False)
    with pytest.raises(RuntimeError, match="422"):
        _adapter().run(client, _make_doc())

    def handler_wf(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if url.endswith("/v1/health"):
            return httpx.Response(200, json={"features": {"task_output_formats": ["default"], "sources": ["upload", "url"]}})
        if url.endswith("/v1/tasks") and request.method == "POST":
            return httpx.Response(202, json={"task_id": "t_wf", "status": "waiting-file", "files": [{"file_name": "doc.pdf"}]})
        raise AssertionError("should fail fast instead of polling")

    client2 = httpx.Client(transport=httpx.MockTransport(handler_wf), follow_redirects=False)
    with pytest.raises(RuntimeError, match="waiting-file"):
        _adapter(task_timeout=30).run(client2, _make_doc())
