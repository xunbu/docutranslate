"""Local protocol and workflow coverage. No model downloads or network services."""
import asyncio
import base64
import json
import sys
from io import BytesIO
from threading import Event
from unittest.mock import AsyncMock

import httpx
import pytest
from PIL import Image
from pypdf import PdfWriter

from docutranslate.cacher import MDBasedCovertCacher
from docutranslate.core.factory import create_workflow_from_payload
from docutranslate.core.params import resolve_payload
from docutranslate.sdk import Client
from test_mcp_workflow_sdk_fixes import FakeService, fake_mcp_server_module


OPTIONS = {
    "convert_engine": "ollama_ocr",
    "ollama_ocr_base_url": "http://127.0.0.1:11435/",
    "ollama_ocr_model": "test-vision",
    "ollama_ocr_prompt": "Read the text.\nKeep headings.",
    "skip_translate": True,
}


def picture(width=21, height=13, fmt="PNG"):
    out = BytesIO()
    with Image.new("RGBA", (width, height), (0, 0, 0, 0)) as image:
        image.putpixel((0, 0), (1, 2, 3, 255))
        image.save(out, format=fmt)
    return out.getvalue()


def pdf():
    writer = PdfWriter()
    writer.add_blank_page(width=50, height=75)
    writer.add_blank_page(width=70, height=80)
    writer.add_blank_page(width=3600, height=120)
    out = BytesIO()
    writer.write(out)
    return out.getvalue()


def response(text):
    return httpx.Response(200, json={"done": True, "message": {"role": "assistant", "content": text}})


@pytest.fixture(autouse=True)
def cache(monkeypatch):
    cache = MDBasedCovertCacher()
    monkeypatch.setattr("docutranslate.workflow.md_based_workflow.md_based_convert_cacher", cache)
    return cache


@pytest.fixture
def ollama(monkeypatch):
    requests = []

    def send(request):
        requests.append(request)
        return response(f"## Page {len(requests)}")

    original = httpx.Client
    monkeypatch.setattr(httpx, "Client", lambda **kw: original(**kw, transport=httpx.MockTransport(send)))
    return requests


@pytest.mark.parametrize("use_async", [False, True])
def test_sdk_submits_one_native_vision_request_for_an_image(tmp_path, ollama, use_async):
    source = tmp_path / "scan.PNG"
    source.write_bytes(picture())
    client = Client(**OPTIONS, api_key="translation-only", mineru_token="mineru-only")
    result = asyncio.run(client.translate_async(str(source))) if use_async else client.translate(str(source))
    assert base64.b64decode(result.export("markdown")) == b"## Page 1"
    assert result.statistics["total"]["request_count"] == 0  # no translation model
    assert len(ollama) == 1
    request = ollama[0]
    assert request.method == "POST" and request.url == "http://127.0.0.1:11435/api/chat"
    assert "authorization" not in request.headers
    payload = json.loads(request.content)
    image = payload["messages"][0]["images"][0]
    assert payload == {
        "model": "test-vision", "stream": False,
        "messages": [{"role": "user", "content": OPTIONS["ollama_ocr_prompt"], "images": [image]}],
    }
    with Image.open(BytesIO(base64.b64decode(image, validate=True))) as rendered:
        assert rendered.format == "PNG" and rendered.size == (21, 13)
        assert rendered.getpixel((0, 0)) == (1, 2, 3)
        assert rendered.getpixel((1, 1)) == (255, 255, 255)


def test_pdf_pages_are_bounded_and_kept_in_order(tmp_path, ollama):
    pytest.importorskip("pypdfium2")
    source = tmp_path / "scan.pdf"
    source.write_bytes(pdf())
    result = Client().translate(str(source), **OPTIONS)
    assert base64.b64decode(result.export("markdown")) == b"## Page 1\n\n## Page 2\n\n## Page 3"
    sizes = []
    for request in ollama:
        encoded, = json.loads(request.content)["messages"][0]["images"]
        with Image.open(BytesIO(base64.b64decode(encoded))) as image:
            sizes.append(image.size)
    assert sizes == [(100, 150), (140, 160), (2400, 80)]


@pytest.mark.asyncio
async def test_direct_async_converter_and_format_validation(ollama):
    from docutranslate.converter.x2md.converter_ollama_ocr import ConverterOllamaOCR, ConverterOllamaOCRConfig
    from docutranslate.ir.document import Document
    converter = ConverterOllamaOCR(ConverterOllamaOCRConfig())
    assert {".pdf", ".png", ".webp"} <= set(converter.support_format())
    result = await converter.convert_async(Document.from_bytes(picture(), ".png", "page"))
    assert result.content == b"## Page 1" and result.name == "page.md"
    with pytest.raises(ValueError, match="Ollama OCR"):
        converter.convert(Document.from_bytes(b"sample", ".docx", "file"))
    assert len(ollama) == 1


def test_multiple_frames_are_not_silently_discarded(tmp_path, ollama):
    source = tmp_path / "animation.gif"
    with Image.new("RGB", (3, 3), "white") as a, Image.new("RGB", (3, 3), "black") as b:
        a.save(source, save_all=True, append_images=[b])
    with pytest.raises(ValueError, match="单帧"):
        Client().translate(str(source), **OPTIONS)
    assert not ollama


def test_missing_pdf_extra_does_not_block_image_ocr(monkeypatch, tmp_path, ollama):
    monkeypatch.setitem(sys.modules, "pypdfium2", None)
    source = tmp_path / "scan.pdf"
    source.write_bytes(pdf())
    with pytest.raises(RuntimeError, match=r"docutranslate\[ollama-ocr\]"):
        Client().translate(str(source), **OPTIONS)
    assert not ollama
    image = tmp_path / "scan.png"
    image.write_bytes(picture(4800, 32))
    Client().translate(str(image), **OPTIONS)
    with Image.open(BytesIO(base64.b64decode(json.loads(ollama[0].content)["messages"][0]["images"][0]))) as output:
        assert output.size == (2400, 16)


@pytest.mark.parametrize("name", ["source.md", "source.markdown"])
def test_markdown_bypasses_ocr_even_if_selected(tmp_path, ollama, name):
    source = tmp_path / name
    source.write_text("Original", encoding="utf-8")
    result = Client().translate(str(source), **OPTIONS)
    assert base64.b64decode(result.export("markdown")) == b"Original"
    assert not ollama


def test_auto_routing_and_cache_respect_model_url_and_prompt(monkeypatch, tmp_path, ollama):
    import docutranslate.core.params as params
    monkeypatch.setattr(params, "CONVERT_ENGINE", "ollama_ocr")
    source = tmp_path / "scan.png"
    source.write_bytes(picture())
    client = Client(skip_translate=True)
    first = client.translate(str(source))
    assert first.workflow.convert_engine == "ollama_ocr"
    again = client.translate(str(source))
    assert first.export("markdown") == again.export("markdown")
    assert len(ollama) == 1
    for field in ["ollama_ocr_base_url", "ollama_ocr_model", "ollama_ocr_prompt"]:
        client.translate(str(source), **{field: OPTIONS[field]})
    assert len(ollama) == 4


@pytest.mark.parametrize("options", [
    {"ollama_ocr_model": " "}, {"ollama_ocr_prompt": "\n"},
    {"ollama_ocr_base_url": "http://127.0.0.1:11434/v1"},
    {"ollama_ocr_base_url": "http://127.0.0.1:11434/api/chat"},
    {"ollama_ocr_base_url": "file:///tmp"},
])
def test_invalid_configuration_is_rejected_before_submission(options, ollama):
    with pytest.raises(ValueError, match="Ollama"):
        create_workflow_from_payload(resolve_payload({**OPTIONS, **options}, "scan.png"))
    assert not ollama


@pytest.mark.parametrize("bad", [
    httpx.Response(404, json={"error": "model missing"}),
    httpx.Response(200, text="not json"), httpx.Response(200, json=None),
    httpx.Response(200, json={"done": True, "error": "failure"}),
    httpx.Response(200, json={"done": False, "message": {"content": "partial"}}),
    httpx.Response(200, json={"done": True, "done_reason": "length", "message": {"content": "partial"}}),
    response("  "),
])
def test_failure_reports_page_and_does_not_cache_partial_output(monkeypatch, bad, cache):
    from docutranslate.converter.x2md import converter_ollama_ocr as ocr
    replies = iter((response("One"), bad))
    monkeypatch.setattr(ocr, "_images", lambda _: iter_page_data())
    original = httpx.Client
    monkeypatch.setattr(httpx, "Client", lambda **kw: original(
        **kw, transport=httpx.MockTransport(lambda _: next(replies))
    ))
    workflow = create_workflow_from_payload(resolve_payload(OPTIONS, "scan.pdf"))
    workflow.read_bytes(content=b"synthetic", stem="scan", suffix=".pdf")
    with pytest.raises(RuntimeError, match="第 2 页"):
        workflow.translate()
    assert not cache.cache_dict


def iter_page_data():
    yield b"first"
    yield b"second"


@pytest.mark.asyncio
async def test_cancelling_does_not_submit_the_next_page(monkeypatch, cache):
    from docutranslate.converter.x2md import converter_ollama_ocr as ocr
    loop = asyncio.get_running_loop()
    started = asyncio.Event()
    closed = asyncio.Event()
    resume = Event()
    calls = []

    def pages(_):
        try:
            yield from iter_page_data()
        finally:
            loop.call_soon_threadsafe(closed.set)

    def handler(request):
        calls.append(request)
        loop.call_soon_threadsafe(started.set)
        assert resume.wait(timeout=5)
        return response("done")

    monkeypatch.setattr(ocr, "_images", pages)
    original = httpx.Client
    monkeypatch.setattr(httpx, "Client", lambda **kw: original(**kw, transport=httpx.MockTransport(handler)))
    workflow = create_workflow_from_payload(resolve_payload(OPTIONS, "scan.pdf"))
    workflow.read_bytes(content=b"synthetic", stem="scan", suffix=".pdf")
    task = asyncio.create_task(workflow.translate_async())
    try:
        await asyncio.wait_for(started.wait(), timeout=3)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
    finally:
        resume.set()
    await asyncio.wait_for(closed.wait(), timeout=3)
    assert len(calls) == 1 and not cache.cache_dict


@pytest.mark.asyncio
@pytest.mark.parametrize("endpoint", ["json", "file", "flat"])
async def test_api_exposes_and_forwards_ollama_ocr(monkeypatch, endpoint):
    import docutranslate.app as module
    submit = AsyncMock(return_value={"task_started": True, "task_id": "test"})
    monkeypatch.setattr(module.translation_service, "start_translation", submit)
    monkeypatch.setattr(module.translation_service, "get_task_state", lambda _: {"download_ready": True})
    transport = httpx.ASGITransport(app=module.app)
    options = {**OPTIONS, "workflow_type": "auto"}
    files = {"file": ("scan.png", picture())}
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        assert "ollama_ocr" in (await client.get("/service/engin-list")).json()
        if endpoint == "json":
            result = await client.post("/service/translate", json={
                "file_name": "scan.png", "file_content": base64.b64encode(picture()).decode(), "payload": options,
            })
        elif endpoint == "file":
            result = await client.post("/service/translate/file", files=files, data={"payload": json.dumps(options)})
        else:
            result = await client.post("/service/flat-translate", files=files, data=options)
    assert result.status_code == 200, result.text
    payload = submit.await_args.kwargs["payload"]
    for key, value in OPTIONS.items():
        assert getattr(payload, key) == value


@pytest.mark.asyncio
async def test_mcp_configuration_and_per_task_override(tmp_path, fake_mcp_server_module):
    service = FakeService()
    server = fake_mcp_server_module.create_mcp_server(translation_service=service)
    source = tmp_path / "scan.png"
    source.write_bytes(picture())
    await server.tools["configure_client"](**{k: v for k, v in OPTIONS.items() if k != "skip_translate"})
    result = await server.tools["submit_task"](str(source), skip_translate=True, ollama_ocr_model="custom")
    assert result.startswith("Translation task submitted"), result
    payload = service.payloads[-1]
    assert payload.convert_engine == "ollama_ocr"
    assert payload.ollama_ocr_model == "custom"
    assert payload.ollama_ocr_base_url == OPTIONS["ollama_ocr_base_url"]
    assert payload.ollama_ocr_prompt == OPTIONS["ollama_ocr_prompt"]
