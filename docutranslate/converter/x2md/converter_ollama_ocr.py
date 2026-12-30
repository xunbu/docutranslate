# SPDX-License-Identifier: MPL-2.0
"""Text-only OCR through Ollama's native vision API."""
import asyncio
import base64
from contextlib import closing
from dataclasses import dataclass, field, replace
from io import BytesIO
from threading import Event, Lock
from typing import Callable, Iterator

import httpx
from PIL import Image, ImageOps

from docutranslate.config import OLLAMA_OCR_BASE_URL, OLLAMA_OCR_MODEL, OLLAMA_OCR_PROMPT
from docutranslate.converter.x2md.base import X2MarkdownConverter, X2MarkdownConverterConfig
from docutranslate.core.file_types import PARSER_INPUT_SUFFIXES
from docutranslate.ir.document import Document
from docutranslate.ir.markdown_document import MarkdownDocument


# PDFium cannot be called from multiple threads at once, even for different
# documents. Release the lock before each network call.
_pdf_lock = Lock()
_MAX_SIDE = 2400


@dataclass(kw_only=True)
class ConverterOllamaOCRConfig(X2MarkdownConverterConfig):
    base_url: str = OLLAMA_OCR_BASE_URL
    model: str = OLLAMA_OCR_MODEL
    prompt: str = OLLAMA_OCR_PROMPT
    cancelled: Event | None = field(default=None, repr=False, compare=False)

    def __post_init__(self):
        self.base_url = self.base_url.strip().rstrip("/")
        url = httpx.URL(self.base_url)
        if (url.scheme not in {"http", "https"} or not url.host or url.userinfo
                or url.query or url.fragment or url.path.endswith(("/api", "/api/chat", "/v1"))):
            raise ValueError("请填写 Ollama 服务地址，例如 http://127.0.0.1:11434")
        self.model = self.model.strip()
        if not self.model or not self.prompt.strip():
            raise ValueError("Ollama OCR 模型和提示词不能为空")

    def gethash(self):
        return self.base_url, self.model, self.prompt


async def run_ocr_worker(config: ConverterOllamaOCRConfig,
                         convert: Callable[[ConverterOllamaOCRConfig], MarkdownDocument]):
    """Cancelling a task must not submit remaining pages or cache a partial result."""
    cancelled = Event()
    try:
        return await asyncio.to_thread(convert, replace(config, cancelled=cancelled))
    except asyncio.CancelledError:
        cancelled.set()
        raise


def _png(image: Image.Image) -> bytes:
    buffer = BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


def _pdf_pages(content: bytes) -> Iterator[bytes]:
    try:
        import pypdfium2 as pdfium
    except ImportError as exc:
        raise RuntimeError("使用 Ollama OCR 解析 PDF 请先安装 docutranslate[ollama-ocr]") from exc

    with _pdf_lock:
        pdf = pdfium.PdfDocument(content)
    try:
        with _pdf_lock:
            count = len(pdf)
        for index in range(count):
            with _pdf_lock, closing(pdf[index]) as page:
                # Render at 144 DPI, bounding the bitmap before allocation.
                scale = min(2.0, _MAX_SIDE / max(page.get_size()))
                with closing(page.render(scale=scale)) as bitmap, bitmap.to_pil() as image:
                    data = _png(image)
            yield data
    finally:
        with _pdf_lock:
            pdf.close()


def _images(document: Document) -> Iterator[bytes]:
    if document.suffix.lower() == ".pdf":
        yield from _pdf_pages(document.content)
        return
    with Image.open(BytesIO(document.content)) as source:
        if getattr(source, "n_frames", 1) != 1:
            raise ValueError("Ollama OCR 仅支持单帧图片和 PDF")
        source.thumbnail((_MAX_SIDE, _MAX_SIDE))
        with ImageOps.exif_transpose(source).convert("RGBA") as rgba:
            with Image.new("RGB", rgba.size, "white") as image:
                image.paste(rgba, mask=rgba.getchannel("A"))
                data = _png(image)
    yield data


class ConverterOllamaOCR(X2MarkdownConverter):
    def __init__(self, config: ConverterOllamaOCRConfig):
        super().__init__(config)

    def support_format(self) -> list[str]:
        return sorted(PARSER_INPUT_SUFFIXES)

    def _read_page(self, client: httpx.Client, image: bytes, number: int) -> str:
        message = {"role": "user", "content": self.config.prompt,
                   "images": [base64.b64encode(image).decode("ascii")]}
        try:
            response = client.post(
                self.config.base_url + "/api/chat",
                json={"model": self.config.model, "messages": [message], "stream": False},
            )
            response.raise_for_status()
            body = response.json()
        except (httpx.HTTPError, ValueError) as exc:
            raise RuntimeError(f"Ollama OCR 第 {number} 页请求失败，请检查服务和模型。{exc}") from exc
        result = body.get("message") if isinstance(body, dict) else None
        text = result.get("content") if isinstance(result, dict) else None
        if (not isinstance(text, str) or not text.strip() or body.get("error")
                or body.get("done") is not True or body.get("done_reason") == "length"):
            raise RuntimeError(f"Ollama OCR 第 {number} 页未返回完整文本")
        return text.strip("\r\n")

    def convert(self, document: Document) -> MarkdownDocument:
        if document.suffix.lower() not in PARSER_INPUT_SUFFIXES:
            raise ValueError("Ollama OCR 仅支持图片和 PDF")
        pages = []
        with httpx.Client(trust_env=False, timeout=httpx.Timeout(300, connect=10)) as client, \
                closing(_images(document)) as images:
            for number, image in enumerate(images, 1):
                if self.config.cancelled and self.config.cancelled.is_set():
                    raise asyncio.CancelledError
                self.logger.info("Ollama OCR 正在识别第 %d 页", number)
                pages.append(self._read_page(client, image, number))
                if self.config.cancelled and self.config.cancelled.is_set():
                    raise asyncio.CancelledError
        if not pages:
            raise ValueError("Ollama OCR 未找到可识别的页面")
        return MarkdownDocument.from_bytes("\n\n".join(pages).encode("utf-8"), suffix=".md", stem=document.stem)

    async def convert_async(self, document: Document) -> MarkdownDocument:
        return await run_ocr_worker(self.config, lambda config: ConverterOllamaOCR(config).convert(document))
