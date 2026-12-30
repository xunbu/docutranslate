"""MinerU 4.x V1 transport, shared by synchronous and asynchronous callers."""

import asyncio
import hashlib
import mimetypes
import time
from urllib.parse import quote, urljoin, urlsplit


TIERS = {"flash", "basic", "standard", "advanced"}
NATIVE_SUFFIXES = {
    ".doc", ".docx", ".ppt", ".pptx", ".xls", ".xlsx", ".rtf",
    ".odt", ".ods", ".odp", ".epub", ".ofd", ".html", ".htm", ".csv", ".tsv",
}


def _origin(url):
    parts = urlsplit(url)
    if parts.scheme not in {"http", "https"} or not parts.hostname:
        raise RuntimeError("MinerU V1 returned an invalid HTTP URL")
    return parts.scheme, parts.hostname, parts.port or (443 if parts.scheme == "https" else 80)


def _field(payload, name):
    value = payload.get(name) if isinstance(payload, dict) else None
    if not isinstance(value, str) or not value:
        raise RuntimeError(f"MinerU V1 response missing {name}")
    return value


def _json(response):
    if not response.is_success:
        raise RuntimeError(f"MinerU V1 HTTP {response.status_code}: {response.text}")
    try:
        payload = response.json()
    except ValueError as exc:
        raise RuntimeError("MinerU V1 returned invalid JSON") from exc
    if not isinstance(payload, dict):
        raise RuntimeError("MinerU V1 returned invalid JSON")
    return payload


class MineruV1:
    def __init__(self, base_url, config, *, task_timeout, poll_interval, transfer_timeout, logger):
        self.base_url = base_url.rstrip("/")
        self.config = config
        self.task_timeout = task_timeout
        self.poll_interval = poll_interval
        self.transfer_timeout = transfer_timeout
        self.logger = logger

    def _request(self, method, path, **kwargs):
        url = urljoin(self.base_url + "/", path)
        target_origin = _origin(url)
        headers = dict(kwargs.pop("headers", {}) or {})
        if self.config.api_key and target_origin == _origin(self.base_url):
            headers.setdefault("Authorization", f"Bearer {self.config.api_key}")
        # Never forward a bearer key through an upload redirect.
        return method, url, {"headers": headers, "follow_redirects": False, **kwargs}

    def job_payload(self, document, file_id):
        tier = self._tier_for(document)
        entry = {"source": {"type": "file_id", "file_id": file_id}}
        page_range = self._page_range_for(document)
        if page_range is not None:
            entry["page_range"] = page_range
        return {"files": [entry], "tier": tier, "ocr_mode": self.config.parse_method, "output_formats": ["zip"]}

    def _tier_for(self, document):
        backend = self.config.backend
        native = document.suffix.lower() in NATIVE_SUFFIXES
        if native:
            tier = "flash"
        elif backend in TIERS:
            tier = backend
        elif backend == "pipeline":
            tier = "basic"
        else:
            tier = "advanced" if backend.startswith("hybrid-") and self.config.effort == "high" else "standard"
        return tier

    def _page_range_for(self, document):
        if document.suffix.lower() == ".pdf":
            start, end = self.config.start_page_id, self.config.end_page_id
            if start < 0 or end < start:
                raise ValueError("MinerU page range must satisfy 0 <= start_page_id <= end_page_id")
            # The old inclusive zero-based sentinel means through the last page.
            return ("all" if start == 0 else f"{start + 1}-r1") if end == 99999 else f"{start + 1}-{end + 1}"
        return None

    def _warn_legacy_options_ignored(self):
        if (not self.config.formula_enable or not self.config.table_enable
                or not self.config.image_analysis or self.config.server_url or self.config.lang_list):
            self.logger.warning("MinerU 4.x 不接受旧版公式/表格/图像/语言/模型地址参数；这些选项由服务端配置及解析档位决定")

    def _tasks_body(self, document):
        # MinerU 4.1+ Tasks API takes file bytes metadata directly and returns
        # per-file upload URLs; output format is "default" (a ZIP with markdown).
        entry = {
            "file_name": document.name,
            "bytes": len(document.content),
            "sha256sum": hashlib.sha256(document.content).hexdigest(),
        }
        page_range = self._page_range_for(document)
        if page_range is not None:
            entry["page_range"] = page_range
        return {
            "files": [entry],
            "tier": self._tier_for(document),
            "ocr_mode": self.config.parse_method,
            "output_formats": ["default"],
        }

    def _task_files(self, task):
        files = task.get("files")
        if files is None:
            return []
        if not isinstance(files, list):
            raise RuntimeError("MinerU Tasks response has invalid files")
        if len(files) > 1:
            raise RuntimeError("MinerU Tasks response returned multiple files for a single-file request")
        return files

    def _tasks_flow(self, document, features):
        formats = features.get("task_output_formats")
        sources = features.get("sources")
        if not isinstance(formats, list) or not isinstance(sources, list):
            raise RuntimeError("MinerU Tasks service returned invalid task_output_formats or sources")
        if "default" not in formats:
            raise RuntimeError("MinerU Tasks service does not support default ZIP output required for Markdown and images")
        if "upload" not in sources:
            raise RuntimeError("MinerU Tasks service does not support uploaded file sources")
        self.logger.info("检测到 MinerU 4.1+ Tasks API，使用 /v1/tasks 任务协议")
        self._warn_legacy_options_ignored()
        body = self._tasks_body(document)

        response = yield self._request("POST", "v1/tasks", json=body)
        task = _json(response)
        task_id = _field(task, "task_id")
        q_id = quote(task_id, safe="")

        create_files = self._task_files(task)
        for item in create_files:
            upload = item.get("upload") if isinstance(item, dict) else None
            if not (isinstance(upload, dict) and upload.get("url")):
                continue
            raw_upload_url = upload.get("url")
            if not isinstance(raw_upload_url, str):
                raise RuntimeError("MinerU Tasks upload.url must be a string")
            method = upload.get("method") or "PUT"
            if method != "PUT":
                raise RuntimeError(f"MinerU Tasks unsupported upload method: {method}")
            upload_headers = upload.get("headers")
            headers = dict(upload_headers) if isinstance(upload_headers, dict) else {"Content-Type": "application/octet-stream"}
            response = yield self._request("PUT", raw_upload_url, headers=headers,
                                           content=document.content, timeout=self.transfer_timeout)
            if not response.is_success:
                raise RuntimeError(f"MinerU Tasks byte upload failed: HTTP {response.status_code}: {response.text[:200]}")

        has_upload_urls = any(
            isinstance(item, dict) and isinstance(item.get("upload"), dict) and item["upload"].get("url")
            for item in create_files
        )
        deadline = time.monotonic() + self.task_timeout
        status = task.get("status")
        if status == "waiting-file" and not has_upload_urls:
            raise RuntimeError(f"MinerU Tasks task {task_id} is waiting-file but response has no upload URL")
        while status in {"waiting-file", "pending", "running", "queued", "processing"}:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise TimeoutError(f"MinerU Tasks task {task_id} exceeded {self.task_timeout} seconds")
            yield min(self.poll_interval, remaining)
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise TimeoutError(f"MinerU Tasks task {task_id} exceeded {self.task_timeout} seconds")
            response = yield self._request("GET", f"v1/tasks/{q_id}", timeout=remaining)
            task = _json(response)
            files_now = self._task_files(task)
            status = task.get("status")
            if status == "waiting-file" and not has_upload_urls:
                raise RuntimeError(f"MinerU Tasks task {task_id} is waiting-file but no upload URL was provided")

        detail = task.get("error") or ""
        for item in self._task_files(task):
            if isinstance(item, dict) and item.get("error"):
                detail = item["error"]
                break
        if status not in ("completed", "partial"):
            raise RuntimeError(f"MinerU Tasks task {task_id} status={status}: {detail or task.get('files', [])}")

        entry = next(
            (f for f in self._task_files(task) if isinstance(f, dict) and f.get("status") == "completed"),
            None,
        )
        if entry is None:
            raise RuntimeError(f"MinerU Tasks task {task_id} status={status} has no completed file result: {detail or self._task_files(task)}")
        if entry.get("result_url"):
            if not isinstance(entry["result_url"], str):
                raise RuntimeError("MinerU Tasks result_url must be a string")
            target = entry["result_url"]
        else:
            file_id = quote(_field(entry, "file_id"), safe="")
            target = f"v1/files/{file_id}/content"

        response = yield self._request("GET", target, timeout=self.transfer_timeout)
        for _ in range(5):
            if not response.is_redirect:
                break
            location = response.headers.get("location")
            if not location:
                raise RuntimeError("MinerU Tasks download redirect missing Location")
            next_url = urljoin(str(response.url), location)
            response = yield self._request("GET", next_url, timeout=self.transfer_timeout)
        if response.is_redirect:
            raise RuntimeError("MinerU Tasks download exceeded redirect limit")
        if not response.is_success:
            raise RuntimeError(f"MinerU Tasks download failed: HTTP {response.status_code}")
        if response.content[:2] != b"PK":
            raise RuntimeError("MinerU Tasks result is not a ZIP archive")
        return response.content

    def _flow(self, document):
        health_response = yield self._request("GET", "v1/health")
        if health_response.status_code in {404, 405}:
            return None
        health = _json(health_response)
        features = health.get("features", {})
        if not isinstance(features, dict):
            raise RuntimeError("MinerU V1 response has invalid features")
        # MinerU 4.1+ replaced /v1/uploads and /v1/parse/jobs with /v1/tasks.
        if features.get("task_output_formats") is not None:
            return (yield from self._tasks_flow(document, features))
        if "zip" not in (features.get("output_formats") or []):
            raise RuntimeError("MinerU V1 service does not support ZIP output required for Markdown and images")
        if "file_id" not in (features.get("sources") or []):
            raise RuntimeError("MinerU V1 service does not support uploaded file sources")
        self.logger.info("检测到 MinerU V1，使用 4.x 上传及解析任务协议")
        self._warn_legacy_options_ignored()
        # Validate page selection before creating a remote resource.
        self.job_payload(document, "pending")
        response = yield self._request("POST", "v1/uploads", json={
            "filename": document.name, "bytes": len(document.content),
            "mime_type": mimetypes.guess_type(document.name)[0] or "application/octet-stream",
            "purpose": "parse", "sha256sum": hashlib.sha256(document.content).hexdigest(),
        })
        upload = _json(response)
        upload_id = quote(_field(upload, "id"), safe="")
        if upload.get("status") == "pending":
            method = upload.get("upload_method") or "PUT"
            if method != "PUT":
                raise RuntimeError(f"MinerU V1 unsupported upload method: {method}")
            response = yield self._request(method, _field(upload, "upload_url"),
                headers=upload.get("upload_headers"), content=document.content, timeout=self.transfer_timeout)
            if not response.is_success:
                raise RuntimeError(f"MinerU V1 byte upload failed: HTTP {response.status_code}")
            response = yield self._request("POST", f"v1/uploads/{upload_id}/complete", json={})
            upload = _json(response)
        if upload.get("status") != "completed":
            raise RuntimeError("MinerU V1 upload did not complete")
        file_id = _field(upload.get("file"), "id")
        response = yield self._request("POST", "v1/parse/jobs", json=self.job_payload(document, file_id))
        job = _json(response)
        job_id = quote(_field(job, "job_id"), safe="")
        deadline = time.monotonic() + self.task_timeout
        while job.get("status") in {"queued", "running"}:
            if time.monotonic() >= deadline:
                raise TimeoutError(f"MinerU V1 job {job_id} exceeded {self.task_timeout} seconds")
            yield min(self.poll_interval, max(0, deadline - time.monotonic()))
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise TimeoutError(f"MinerU V1 job {job_id} exceeded {self.task_timeout} seconds")
            response = yield self._request("GET", f"v1/parse/jobs/{job_id}", timeout=remaining)
            job = _json(response)
        if job.get("status") != "completed":
            raise RuntimeError(f"MinerU V1 job {job_id} status={job.get('status')}: {job.get('files', [])}")
        files = job.get("files")
        if (not isinstance(files, list) or len(files) != 1
                or not isinstance(files[0], dict) or files[0].get("status") != "completed"):
            raise RuntimeError("MinerU V1 job has no completed file result")
        outputs = files[0].get("output_files")
        if not isinstance(outputs, dict):
            raise RuntimeError("MinerU V1 response has invalid output_files")
        output = outputs.get("zip")
        result_id = quote(_field(output, "file_id"), safe="")
        response = yield self._request("GET", f"v1/files/{result_id}/content", timeout=self.transfer_timeout)
        for _ in range(5):
            if not response.is_redirect:
                break
            location = response.headers.get("location")
            if not location:
                raise RuntimeError("MinerU V1 download redirect missing Location")
            target = urljoin(str(response.url), location)
            # Re-evaluate every hop: same-origin downloads may require auth,
            # but object-store redirects must not receive the service key.
            response = yield self._request("GET", target, timeout=self.transfer_timeout)
        if response.is_redirect:
            raise RuntimeError("MinerU V1 ZIP download exceeded redirect limit")
        if not response.is_success:
            raise RuntimeError(f"MinerU V1 ZIP download failed: HTTP {response.status_code}")
        return response.content

    def run(self, client, document):
        flow, response = self._flow(document), None
        try:
            while True:
                action = flow.send(response)
                if isinstance(action, (float, int)):
                    time.sleep(action)
                    response = None
                else:
                    method, url, kwargs = action
                    response = client.request(method, url, **kwargs)
        except StopIteration as result:
            return result.value
        finally:
            flow.close()

    async def run_async(self, client, document):
        flow, response = self._flow(document), None
        try:
            while True:
                try:
                    action = flow.send(response)
                except StopIteration as result:
                    return result.value
                if isinstance(action, (float, int)):
                    await asyncio.sleep(action)
                    response = None
                else:
                    method, url, kwargs = action
                    response = await client.request(method, url, **kwargs)
        finally:
            flow.close()
