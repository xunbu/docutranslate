"""MinerU 4.1+ Tasks API (/v1/tasks) transport tests for MineruV1."""

from __future__ import annotations

import hashlib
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
    body_bytes = b"%PDF-1.4\npayload\n"

    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if url.endswith("/v1/health"):
            assert request.headers.get("authorization") == "Bearer secret-mineru-key"
            return httpx.Response(200, json={
                "features": {"task_output_formats": ["default"], "sources": ["upload", "url"]},
            })
        if url.endswith("/v1/tasks") and request.method == "POST":
            assert request.headers.get("authorization") == "Bearer secret-mineru-key"
            body = json.loads(request.content.decode())
            assert body["tier"] == "standard" and body["ocr_mode"] == "auto"
            assert body["output_formats"] == ["default"]
            f = body["files"][0]
            assert f["file_name"] == "doc.pdf" and f["bytes"] == len(body_bytes)
            assert f["sha256sum"] == hashlib.sha256(body_bytes).hexdigest() and "source" not in f
            assert f.get("page_range") == "all"
            return httpx.Response(202, json={
                "task_id": "job_1", "status": "running",
                "files": [{"upload": {"url": "http://mineru.local:8000/up/1", "headers": {"Content-Type": "application/octet-stream"}}}],
            })
        if url.endswith("/up/1") and request.method == "PUT":
            assert request.headers.get("authorization") == "Bearer secret-mineru-key"
            assert request.content == body_bytes
            return httpx.Response(200, json={})
        if url.endswith("/v1/tasks/job_1"):
            assert request.headers.get("authorization") == "Bearer secret-mineru-key"
            polls["n"] += 1
            if polls["n"] == 1:
                return httpx.Response(200, json={"task_id": "job_1", "status": "running"})
            return httpx.Response(200, json={
                "task_id": "job_1", "status": "completed",
                "files": [{"status": "completed", "file_id": "f1", "result_url": "http://mineru.local:8000/v1/files/f1/content"}],
            })
        if url.endswith("/v1/files/f1/content"):
            assert request.headers.get("authorization") == "Bearer secret-mineru-key"
            return httpx.Response(200, content=expected_zip)
        raise AssertionError(f"unexpected request: {request.method} {url}")

    client = httpx.Client(transport=httpx.MockTransport(handler), follow_redirects=False)
    assert _adapter().run(client, _make_doc()) == expected_zip


@pytest.mark.asyncio
async def test_tasks_async_cache_hit_and_cross_origin_redirect_no_bearer():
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

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler), follow_redirects=False)
    try:
        assert await _adapter().run_async(client, _make_doc()) == expected_zip
    finally:
        await client.aclose()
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
    with pytest.raises(RuntimeError, match=r"status=failed.*corrupt"):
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
            header_names = {k.lower() for k in request.headers}
            assert "authorization" not in header_names, "Bearer leaked to presigned S3 URL"
            assert "content-type" not in header_names, "explicit empty upload headers must be preserved"
            assert request.content == b"%PDF-1.4\npayload\n"
            return httpx.Response(200)
        if url.endswith("/v1/tasks/t_s3"):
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


@pytest.mark.parametrize("case", ["bad_upload_url", "bad_result_url", "files_dict", "files_multi", "features_substring"])
def test_tasks_malformed_response_rejected_before_bad_requests(case):
    """Adversarial mocks REWARD bad requests with 200: any non-validated path either succeeds or times out (not RuntimeError)."""
    bad_requests: list[tuple[str, str]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if url.endswith("/v1/health"):
            feats = {"task_output_formats": "non-default", "sources": "no-upload"} if case == "features_substring" else {"task_output_formats": ["default"], "sources": ["upload"]}
            return httpx.Response(200, json={"features": feats})
        if url.endswith("/v1/tasks") and request.method == "POST":
            if case == "bad_upload_url":
                return httpx.Response(202, json={"task_id": "t1", "status": "running", "files": [{"upload": {"url": True}}]})
            if case == "files_dict":
                return httpx.Response(202, json={"task_id": "t1", "status": "running", "files": {"0": {}}})
            if case == "files_multi":
                return httpx.Response(202, json={"task_id": "t1", "status": "running", "files": [{"upload": {"url": "http://mineru.local:8000/u1"}}, {"upload": {"url": "http://mineru.local:8000/u2"}}]})
            return httpx.Response(202, json={"task_id": "t1", "status": "running", "files": []})
        if url.endswith("/u1") or url.endswith("/u2") or url.endswith("/True"):
            bad_requests.append((request.method, url))
            return httpx.Response(200)  # buggy path is rewarded with success
        if url.endswith("/v1/tasks/t1"):
            if case == "bad_result_url":
                return httpx.Response(200, json={"task_id": "t1", "status": "completed", "files": [{"status": "completed", "file_id": "f1", "result_url": 123}]})
            return httpx.Response(200, json={"task_id": "t1", "status": "running", "files": []})
        if url.endswith("/123"):
            bad_requests.append((request.method, url))
            return httpx.Response(200, content=_make_zip("buggy path reached"))  # buggy path would succeed silently
        raise AssertionError(f"unexpected request in case {case}: {request.method} {url}")

    client = httpx.Client(transport=httpx.MockTransport(handler), follow_redirects=False)
    with pytest.raises(RuntimeError, match="(?i)upload|url|files|features|task_output_formats|multiple"):
        _adapter(task_timeout=0.2).run(client, _make_doc())
    assert bad_requests == [], f"validation must reject before issuing malformed requests: {bad_requests}"


def test_tasks_partial_without_completed_file_includes_error_detail():
    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if url.endswith("/v1/health"):
            return httpx.Response(200, json={"features": {"task_output_formats": ["default"], "sources": ["upload"]}})
        if url.endswith("/v1/tasks") and request.method == "POST":
            return httpx.Response(202, json={"task_id": "tp", "status": "running", "files": []})
        return httpx.Response(200, json={"task_id": "tp", "status": "partial", "files": [{"status": "failed", "error": {"code": "e1", "message": "partial reason"}}]})

    client = httpx.Client(transport=httpx.MockTransport(handler), follow_redirects=False)
    with pytest.raises(RuntimeError, match="partial reason"):
        _adapter().run(client, _make_doc())


def test_task_level_error_message_propagated():
    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if url.endswith("/v1/health"):
            return httpx.Response(200, json={"features": {"task_output_formats": ["default"], "sources": ["upload"]}})
        if url.endswith("/v1/tasks") and request.method == "POST":
            return httpx.Response(202, json={"task_id": "te", "status": "failed", "error": {"code": "engine_dead", "message": "engine exploded"}})
        return httpx.Response(404)

    client = httpx.Client(transport=httpx.MockTransport(handler), follow_redirects=False)
    with pytest.raises(RuntimeError, match="engine exploded"):
        _adapter().run(client, _make_doc())


@pytest.mark.asyncio
async def test_tasks_async_put_upload_flow():
    expected_zip = _make_zip("async upload ok")
    puts = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if url.endswith("/v1/health"):
            return httpx.Response(200, json={"features": {"task_output_formats": ["default"], "sources": ["upload"]}})
        if url.endswith("/v1/tasks") and request.method == "POST":
            return httpx.Response(202, json={"task_id": "ta", "status": "running", "files": [{"upload": {"url": "http://mineru.local:8000/up/a", "headers": {}}}]})
        if url.endswith("/up/a") and request.method == "PUT":
            puts["n"] += 1
            assert "content-type" not in {k.lower() for k in request.headers}
            assert request.headers.get("authorization") == "Bearer secret-mineru-key"
            return httpx.Response(200, json={})
        if url.endswith("/v1/tasks/ta"):
            return httpx.Response(200, json={"task_id": "ta", "status": "completed", "files": [{"status": "completed", "file_id": "fa"}]})
        if url.endswith("/v1/files/fa/content"):
            return httpx.Response(200, content=expected_zip)
        return httpx.Response(404)

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler), follow_redirects=False)
    try:
        assert await _adapter().run_async(client, _make_doc()) == expected_zip
    finally:
        await client.aclose()
    assert puts["n"] == 1


def test_converter_deploy_end_to_end_integration(monkeypatch):
    """Full ConverterMineruDeploy path: 3.x probe 404 -> /v1/health -> /v1/tasks -> ZIP & image inlining."""
    from docutranslate.converter.x2md import converter_mineru_deploy as md_mod
    from docutranslate.converter.x2md.converter_mineru_deploy import ConverterMineruDeploy, ConverterMineruDeployConfig
    from docutranslate.ir.document import Document

    png_1x1 = bytes.fromhex(
        "89504e470d0a1a0a0000000d49484452000000010000000108060000001f15c489"
        "0000000d49444154789c6364000100000500015c0f30fd0000000049454e44ae426082"
    )

    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if url.endswith("/v1/health"):
            return httpx.Response(200, json={"features": {"task_output_formats": ["default"], "sources": ["upload"]}})
        if url.endswith("/tasks") and not url.endswith("/v1/tasks") and request.method == "POST":
            return httpx.Response(404, json={"detail": "Not Found"})
        if url.endswith("/v1/tasks") and request.method == "POST":
            return httpx.Response(202, json={"task_id": "int_1", "status": "waiting-file", "files": [{"upload": {"url": "http://mineru.local:8000/up/i1", "headers": {"Content-Type": "application/octet-stream"}}}]})
        if url.endswith("/up/i1"):
            return httpx.Response(200, json={})
        if url.endswith("/v1/tasks/int_1"):
            return httpx.Response(200, json={"task_id": "int_1", "status": "completed", "files": [{"status": "completed", "file_id": "fi1", "result_url": "http://mineru.local:8000/v1/files/fi1/content"}]})
        if url.endswith("/v1/files/fi1/content"):
            buf = io.BytesIO()
            with zipfile.ZipFile(buf, "w") as zf:
                zf.writestr("markdown.md", "# 标题\n\n正文段落\n\n![img](images/p.png)\n")
                zf.writestr("images/p.png", png_1x1)
            return httpx.Response(200, content=buf.getvalue(), headers={"content-type": "application/zip"})
        return httpx.Response(404)

    fake_client = httpx.Client(transport=httpx.MockTransport(handler), trust_env=False)
    monkeypatch.setattr(md_mod, "client", fake_client)
    cfg = ConverterMineruDeployConfig(base_url="http://mineru.local:8000", api_key="secret-mineru-key", backend="hybrid-engine")
    conv = ConverterMineruDeploy(cfg)
    out = conv.convert(Document.from_bytes(b"%PDF-1.4\nintegration\n", suffix=".pdf", stem="integration"))
    assert "正文段落" in out.content.decode()
    assert conv.attachments, "expected mineru ZIP attachment to be recorded"
