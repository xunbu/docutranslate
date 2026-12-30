# SPDX-FileCopyrightText: 2025 QinHan
# SPDX-License-Identifier: MPL-2.0
# docutranslate.core.schemas.py

import json
from typing import (
    List,
    Dict,
    Optional,
    Literal,
    Union,
    Annotated,
)

from pydantic import (
    BaseModel,
    Field,
    model_validator,
    field_validator,
    AliasChoices,
    ConfigDict,
)

from docutranslate.agents.agent import ThinkingMode
from docutranslate.agents.thinking.thinking_factory import ProviderType
from docutranslate.config import (
    # BaseWorkflowParams defaults
    CHUNK_SIZE, CONCURRENT, TEMPERATURE, TOP_P, TIMEOUT,
    CONNECT_TIMEOUT, READ_TIMEOUT, WRITE_TIMEOUT, POOL_TIMEOUT,
    THINKING, RETRY, SYSTEM_PROXY_ENABLE,
    # Env defaults for empty fields
    API_KEY, BASE_URL, MODEL_ID, TO_LANG, PROVIDER,
    # Force override flag and env set tracker
    ENV_FORCE_OVERRIDE, ENV_SET,
    # Additional BaseWorkflowParams defaults
    CUSTOM_PROMPT, FORCE_JSON, RPM, TPM, EXTRA_BODY, GLOSSARY_GENERATE_ENABLE,
    # MarkdownWorkflowParams defaults
    CONVERT_ENGINE, MD2DOCX_ENGINE, MINERU_TOKEN, MINERU_DEPLOY_BASE_URL, MINERU_DEPLOY_API_KEY,
    MODEL_VERSION, FORMULA_OCR, MINERU_LANGUAGE,
    MINERU_DEPLOY_BACKEND, MINERU_DEPLOY_PARSE_METHOD,
    MINERU_DEPLOY_EFFORT, MINERU_DEPLOY_TABLE_ENABLE,
    MINERU_DEPLOY_FORMULA_ENABLE, MINERU_DEPLOY_IMAGE_ANALYSIS,
    MINERU_DEPLOY_START_PAGE_ID, MINERU_DEPLOY_END_PAGE_ID, MINERU_DEPLOY_SERVER_URL,
    # TextWorkflowParams defaults
    INSERT_MODE, SEPARATOR, SEGMENT_MODE,
    LLM_STREAMING, STREAM_IDLE_TIMEOUT, NON_STREAM_TIMEOUT,
)

# --- 公共类型定义 ---
WorkflowType = Literal[
    "auto", "markdown_based", "txt", "json", "xlsx", "docx",
    "srt", "epub", "html", "ass", "pptx"
]
InsertMode = Literal["replace", "append", "prepend"]


class GlossaryAgentConfigPayload(BaseModel):
    base_url: str = Field(
        ...,
        validation_alias=AliasChoices("base_url", "baseurl"),
        description="用于术语表生成的Agent的LLM API基础URL。",
        examples=["https://api.openai.com/v1"],
    )
    api_key: str = Field(
        default="xx",
        validation_alias=AliasChoices("api_key", "key"),
        description="用于术语表生成的Agent的LLM API密钥（默认为xx）。",
        examples=["sk-agent-api-key"],
    )

    @field_validator("api_key")
    @classmethod
    def set_default_glossary_api_key(cls, v: str) -> str:
        return v if v and v.strip() else "xx"

    model_id: str = Field(
        ..., description="用于术语表生成的Agent的模型ID。", examples=["gpt-4-turbo"]
    )
    to_lang: str = Field(
        ..., description="术语表生成的目标语言。", examples=["简体中文", "English"]
    )
    temperature: float = Field(
        default=0.7, description="用于术语表生成的Agent的温度参数。"
    )
    top_p: float = Field(
        default=0.9, description="用于术语表生成的Agent的核采样参数。"
    )
    concurrent: int = Field(default=30, description="Agent的最大并发请求数。")
    timeout: int = Field(
        default=TIMEOUT, description="非流式分片的兼容硬总时限（秒）；流式模式使用独立的滑动空闲超时。"
    )
    connect_timeout: float = Field(
        default=CONNECT_TIMEOUT, description="每次建立TCP/TLS连接的超时时间（秒）。"
    )
    read_timeout: Optional[float] = Field(
        default=READ_TIMEOUT, description="非流式两次网络读取之间允许的最大静默时间（秒）。"
    )
    write_timeout: float = Field(
        default=WRITE_TIMEOUT, description="单次网络写入操作的超时时间（秒）。"
    )
    pool_timeout: float = Field(
        default=POOL_TIMEOUT, description="等待HTTP连接池空闲连接的超时时间（秒）。"
    )
    thinking: ThinkingMode = Field(default="default", description="Agent的思考模式。")
    retry: int = Field(
        default=RETRY, description="分块失败后的最大重试次数。"
    )
    system_proxy_enable: bool = Field(
        default=SYSTEM_PROXY_ENABLE,
        description="是否使用系统代理",
        examples=[True, False],
    )
    # 修改: 默认值改为 "" 以避免 Swagger 显示 "string"
    custom_prompt: Optional[str] = Field(
        default="", description="生成术语表的用户自定义提示词"
    )
    force_json: bool = Field(
        default=False, description="强制Agent输出JSON格式的术语表。"
    )
    # 修改: 增加 examples=[None]
    rpm: Optional[int] = Field(
        default=None, description="RPM限制 (Requests Per Minute)", examples=[None]
    )
    tpm: Optional[int] = Field(
        default=None, description="TPM限制 (Tokens Per Minute)", examples=[None]
    )
    provider: Optional[ProviderType] = Field(
        default=None, description="LLM供应商标识", examples=[None]
    )
    extra_body: Optional[str] = Field(
        default="", description="JSON字符串格式的额外请求体参数，会合并到API请求中"
    )

    streaming: bool = LLM_STREAMING
    stream_idle_timeout: float = STREAM_IDLE_TIMEOUT
    non_stream_timeout: Optional[float] = NON_STREAM_TIMEOUT


# 1. 定义所有工作流共享的基础参数
class HTMLExportOptions(BaseModel):
    model_config = ConfigDict(extra="forbid")
    cdn: Optional[bool] = None
    include_hidden_slides: Optional[bool] = None


class EpubExportOptions(BaseModel):
    """Opt in with an empty object to use the first heading or filename."""
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    title: str | None = Field(None, max_length=512)
    author: str | None = Field(None, max_length=512)
    language: str = Field("und", pattern=r"^[A-Za-z]{2,8}(-[A-Za-z0-9]{1,8})*$", max_length=64)
    cover_image: str | None = Field(None, max_length=700000, repr=False)

    @field_validator("cover_image")
    @classmethod
    def validate_cover_image(cls, value):
        if value is not None:
            from docutranslate.exporter.md.md2epub_exporter import decode_image
            image = decode_image(value)
            if not image or image[0] not in ("jpeg", "png") or len(image[1]) > 512 * 1024:
                raise ValueError("EPUB cover must be an inline JPEG or PNG up to 512 KiB")
        return value


class BaseWorkflowParams(BaseModel):
    html_exporter_options: Optional[HTMLExportOptions] = None
    skip_translate: bool = Field(
        default=False,
        description="是否跳过翻译步骤。如果为True，则仅执行文档解析和格式转换。",
    )
    # 修改: 默认值改为 ""
    base_url: Optional[str] = Field(
        default="",
        validation_alias=AliasChoices("base_url", "baseurl"),
        description="LLM API的基础URL。当 `skip_translate` 为 `False` 时必填。",
        examples=["https://api.openai.com/v1"],
    )
    api_key: str = Field(
        default="xx",
        validation_alias=AliasChoices("api_key", "key"),
        description="LLM API的密钥（可选，默认为xx）。",
        examples=["sk-xxxxxxxxxxxxxxxxxxxxxxxxxxxx"],
    )

    @field_validator("api_key")
    @classmethod
    def set_default_api_key(cls, v: str) -> str:
        return v if v and v.strip() else "xx"

    # 修改: 默认值改为 ""
    model_id: Optional[str] = Field(
        default="",
        description="要使用的LLM模型ID。当 `skip_translate` 为 `False` 时必填。",
        examples=["gpt-4o"],
    )
    to_lang: str = Field(
        default=TO_LANG, description="目标翻译语言。", examples=["简体中文", "English"]
    )
    chunk_size: int = Field(
        default=CHUNK_SIZE, description="文本分割的块大小（UTF-8 字节，不是字符数）。"
    )
    concurrent: int = Field(
        default=CONCURRENT, description="并发请求数。"
    )
    temperature: float = Field(
        default=TEMPERATURE, description="LLM温度参数。"
    )
    top_p: float = Field(
        default=TOP_P, description="LLM核采样参数。"
    )
    timeout: int = Field(
        default=TIMEOUT, description="非流式分片的兼容硬总时限（秒）；流式模式使用独立的滑动空闲超时。"
    )
    connect_timeout: float = Field(
        default=CONNECT_TIMEOUT, description="每次建立TCP/TLS连接的超时时间（秒）。"
    )
    read_timeout: Optional[float] = Field(
        default=READ_TIMEOUT, description="非流式两次网络读取之间允许的最大静默时间（秒）。"
    )
    write_timeout: float = Field(
        default=WRITE_TIMEOUT, description="单次网络写入操作的超时时间（秒）。"
    )
    pool_timeout: float = Field(
        default=POOL_TIMEOUT, description="等待HTTP连接池空闲连接的超时时间（秒）。"
    )
    thinking: ThinkingMode = Field(
        default=THINKING,
        description="Agent的思考模式。",
        examples=["default", "enable", "disable"],
    )
    retry: int = Field(
        default=RETRY,
        description="某个分块翻译失败后的最大重试次数。",
    )
    system_proxy_enable: bool = Field(
        default=SYSTEM_PROXY_ENABLE,
        description="是否使用系统代理",
        examples=[True, False],
    )
    # 修改: 默认值改为 ""
    custom_prompt: Optional[str] = Field(
        default=CUSTOM_PROMPT, description="用户自定义的翻译Prompt。", alias="custom_prompt"
    )
    glossary_dict: Optional[Dict[str, str]] = Field(
        None, description="术语表字典，key为原文，value为译文。", examples=[None]
    )
    glossary_generate_enable: bool = Field(
        default=GLOSSARY_GENERATE_ENABLE, description="是否开启术语表自动生成。"
    )
    glossary_agent_config: Optional[GlossaryAgentConfigPayload] = Field(
        None,
        description="用于术语表生成的Agent的配置。如果 `glossary_generate_enable` 为 `True`，此项必填。",
        examples=[None],
    )
    force_json: bool = Field(
        default=FORCE_JSON, description="应输出json格式时强制ai输出json"
    )
    rpm: Optional[int] = Field(
        default=RPM, description="RPM限制 (Requests Per Minute)", examples=[None]
    )
    tpm: Optional[int] = Field(
        default=TPM, description="TPM限制 (Tokens Per Minute)", examples=[None]
    )
    provider: Optional[ProviderType] = Field(
        default=PROVIDER, description="LLM供应商标识", examples=[None]
    )
    extra_body: Optional[str] = Field(
        default=EXTRA_BODY, description="JSON字符串格式的额外请求体参数，会合并到API请求中"
    )

    streaming: bool = LLM_STREAMING
    stream_idle_timeout: float = STREAM_IDLE_TIMEOUT
    non_stream_timeout: Optional[float] = NON_STREAM_TIMEOUT

    @model_validator(mode="before")
    @classmethod
    def check_translation_fields(cls, values):
        # 修复: 当使用 FastAPI Form + Json 时，Pydantic V2 mode='before' 验证器可能会接收到 JSON 字符串
        if isinstance(values, str):
            try:
                values = json.loads(values)
            except ValueError:
                pass

        if isinstance(values, dict):
            values = dict(values)
            if not values.get("skip_translate"):
                # 环境变量值映射
                env_values = {
                    "base_url": BASE_URL,
                    "model_id": MODEL_ID,
                    "api_key": API_KEY,
                    "provider": PROVIDER,
                    "to_lang": TO_LANG,
                    "thinking": THINKING,
                    "chunk_size": CHUNK_SIZE,
                    "concurrent": CONCURRENT,
                    "temperature": TEMPERATURE,
                    "top_p": TOP_P,
                    "timeout": TIMEOUT,
                    "connect_timeout": CONNECT_TIMEOUT,
                    "read_timeout": READ_TIMEOUT,
                    "write_timeout": WRITE_TIMEOUT,
                    "pool_timeout": POOL_TIMEOUT,
                    "retry": RETRY,
                    "system_proxy_enable": SYSTEM_PROXY_ENABLE,
                    "custom_prompt": CUSTOM_PROMPT,
                    "force_json": FORCE_JSON,
                    "rpm": RPM,
                    "tpm": TPM,
                    "extra_body": EXTRA_BODY,
                }

                if ENV_FORCE_OVERRIDE:
                    # 强制覆盖模式：仅当 .env 中实际设置了值时才覆盖前端传参
                    for field, env_value in env_values.items():
                        if ENV_SET.get(field):
                            values[field] = env_value
                else:
                    # 默认模式：补缺省值，并保留显式的 false、0 和空文本
                    for field, env_value in env_values.items():
                        # Empty credentials retain their historical environment fallback;
                        # explicit false, zero and empty text options are valid overrides.
                        missing = field not in values or (values[field] is None and field != "read_timeout")
                        if field in {"base_url", "model_id", "api_key", "provider", "to_lang"}:
                            missing = missing or values[field] == ""
                        aliases = {"base_url": "baseurl", "api_key": "key"}
                        if field in aliases and values.get(aliases[field]):
                            missing = False
                        if missing and env_value is not None:
                            values[field] = env_value

                # 验证：如果填充后仍为空，则报错（Auto 模式除外）
                if not (values.get("base_url") or values.get("baseurl")):
                    if values.get("workflow_type") != "auto":
                        raise ValueError(
                            "当 `skip_translate` 为 `False` 时, `base_url` 或 `baseurl` 字段是必须的。"
                        )
                if not values.get("model_id"):
                    if values.get("workflow_type") != "auto":
                        raise ValueError(
                            "当 `skip_translate` 为 `False` 时, `model_id` 字段是必须的。"
                        )
        return values


# --- 定义通用参数 Mixin，用于 Auto 模式透传 ---
# 这是必须添加的关键部分，让 Auto 模式能够显式识别这些参数
class UniversalParamsMixin(BaseModel):
    # Markdown/PDF 相关
    epub_exporter_options: EpubExportOptions | None = None
    convert_engine: Optional[Literal["identity", "mineru", "mineru_deploy"]] = None
    mineru_token: Optional[str] = None
    model_version: Optional[Literal["pipeline", "vlm", "MinerU-HTML"]] = None
    formula_ocr: Optional[bool] = None
    mineru_language: Optional[Literal[
        "ch", "ch_server", "en", "japan", "korean", "chinese_cht",
        "ta", "te", "ka", "el", "th", "latin", "arabic", "cyrillic",
        "east_slavic", "devanagari"
    ]] = None

    # MinerU Deploy 相关 - 设置默认值避免 None 导致的验证错误
    mineru_deploy_base_url: Optional[str] = None
    mineru_deploy_api_key: Optional[str] = Field(default=None, repr=False)
    mineru_deploy_backend: Optional[Literal[
        "flash", "basic", "standard", "advanced", "pipeline", "vlm-engine", "vlm-http-client",
        "hybrid-engine", "hybrid-http-client",
        "vlm-auto-engine", "hybrid-auto-engine"
    ]] = None
    mineru_deploy_effort: Optional[Literal["medium", "high"]] = None
    mineru_deploy_parse_method: Optional[Literal["auto", "txt", "ocr"]] = None
    mineru_deploy_table_enable: Optional[bool] = None
    mineru_deploy_formula_enable: Optional[bool] = None
    mineru_deploy_image_analysis: Optional[bool] = None
    mineru_deploy_start_page_id: Optional[int] = None
    mineru_deploy_end_page_id: Optional[int] = None
    mineru_deploy_lang_list: Optional[List[str]] = None
    mineru_deploy_server_url: Optional[str] = None

    # Text/Excel/Common 相关
    insert_mode: Optional[Literal["replace", "append", "prepend"]] = None
    separator: Optional[str] = None
    translate_regions: Optional[List[str]] = None
    segment_mode: Optional[Literal["line", "paragraph", "none"]] = None

    # Docx/Xlsx 密码相关
    office_password: Optional[str] = None

    # Json 相关
    json_paths: Optional[List[str]] = None


# 2. 修改 AutoWorkflowParams，使其继承 UniversalParamsMixin
class AutoWorkflowParams(BaseWorkflowParams, UniversalParamsMixin):
    workflow_type: Literal["auto"] = Field(..., description="根据文件后缀自动选择工作流。")
    model_config = ConfigDict(extra="allow")


class MarkdownWorkflowParams(BaseWorkflowParams):
    epub_exporter_options: EpubExportOptions | None = None
    workflow_type: Literal["markdown_based"] = Field(
        ..., description="指定使用基于Markdown的翻译工作流。"
    )
    convert_engine: Literal[
        "identity", "mineru", "mineru_deploy"
    ] = Field(
        CONVERT_ENGINE,
        description="选择将文件解析为markdown的引擎。'mineru_deploy' 适用于本地部署的 MinerU 服务。如果输入文件是.md，此项可为`identity`或不传。",
        examples=["identity", "mineru", "mineru_deploy"],
    )
    md2docx_engine: Literal["python", "pandoc", "auto"] | None = Field(
        MD2DOCX_ENGINE,
        description="选择将markdown导出为docx的引擎。'python'使用纯Python实现，'pandoc'使用pandoc命令，'auto'自动选择（优先使用pandoc），None表示不生成docx。",
        examples=["python", "pandoc", "auto"],
    )

    # --- Engine-Specific Parameters ---

    # -- For "mineru" (Cloud API) --
    # 修改: 默认值改为 ""
    mineru_token: Optional[str] = Field(
        default=MINERU_TOKEN or "",
        description="[仅当 convert_engine='mineru'] 必填的API令牌。",
    )
    model_version: Literal["pipeline", "vlm", "MinerU-HTML"] = Field(
        MODEL_VERSION, description="[仅当 convert_engine='mineru'] Mineru Cloud模型的版本。"
    )
    formula_ocr: bool = Field(
        FORMULA_OCR,
        description="[仅当 convert_engine='mineru'] 是否对公式进行OCR识别。",
    )
    mineru_language: Literal[
        "ch", "ch_server", "en", "japan", "korean", "chinese_cht",
        "ta", "te", "ka", "el", "th", "latin", "arabic", "cyrillic",
        "east_slavic", "devanagari"
    ] = Field(
        MINERU_LANGUAGE,
        description="[仅当 convert_engine='mineru'] 识别语言选项，默认 'ch'（中英文）。",
    )


    # -- For "mineru_deploy" (Local Deployment) --
    mineru_deploy_base_url: Optional[str] = Field(
        MINERU_DEPLOY_BASE_URL,
        description="[仅当 convert_engine='mineru_deploy'] 本地部署的 MinerU 服务地址。",
    )
    # --- UPDATED BACKEND LIST ---
    mineru_deploy_api_key: Optional[str] = Field(
        default=None, repr=False,
        description="[仅当 convert_engine='mineru_deploy'] 可选的服务鉴权密钥；空值回退到环境变量。",
        json_schema_extra={"writeOnly": True},
    )
    mineru_deploy_backend: Literal[
        "flash", "basic", "standard", "advanced",
        "pipeline",
        "vlm-engine",
        "vlm-auto-engine",
        "vlm-http-client",
        "hybrid-engine",
        "hybrid-auto-engine",
        "hybrid-http-client"
    ] = Field(
        MINERU_DEPLOY_BACKEND,
        description="[仅当 convert_engine='mineru_deploy'] 本地部署的 MinerU 服务使用的后端。",
    )
    mineru_deploy_effort: Literal["medium", "high"] = Field(
        MINERU_DEPLOY_EFFORT,
        description="[仅当使用 hybrid backend] 解析强度：medium 更快，high 精度更高并支持图像分析。",
    )
    mineru_deploy_parse_method: Literal["auto", "txt", "ocr"] = Field(
        MINERU_DEPLOY_PARSE_METHOD,
        description="[仅当 convert_engine='mineru_deploy'] 解析方法: auto, txt, ocr"
    )
    mineru_deploy_table_enable: bool = Field(
        MINERU_DEPLOY_TABLE_ENABLE,
        description="[仅当 convert_engine='mineru_deploy'] 本地部署的服务是否启用表格解析。",
    )
    mineru_deploy_formula_enable: bool = Field(
        MINERU_DEPLOY_FORMULA_ENABLE,
        description="[仅当 convert_engine='mineru_deploy'] 本地部署的服务是否启用公式解析。",
    )
    mineru_deploy_image_analysis: bool = Field(
        MINERU_DEPLOY_IMAGE_ANALYSIS,
        description="[仅当 convert_engine='mineru_deploy'] 是否启用图片/图表分析；Hybrid medium 会由 MinerU 自动关闭。",
    )
    mineru_deploy_start_page_id: int = Field(
        MINERU_DEPLOY_START_PAGE_ID, description="[仅当 convert_engine='mineru_deploy'] 起始解析页面。"
    )
    mineru_deploy_end_page_id: int = Field(
        MINERU_DEPLOY_END_PAGE_ID, description="[仅当 convert_engine='mineru_deploy'] 结束解析页面。"
    )
    mineru_deploy_lang_list: Optional[List[str]] = Field(
        None,
        description="[仅当 convert_engine='mineru_deploy'] 语言列表, 默认 ['ch']。",
        examples=[["ch", "en"]],
    )
    # 修改: 默认值改为 ""
    mineru_deploy_server_url: Optional[str] = Field(
        default=MINERU_DEPLOY_SERVER_URL or "",
        description="[仅当 convert_engine='mineru_deploy' 且 backend为http-client相关时] Server URL.",
    )

    @model_validator(mode="after")
    def check_engine_params(self):
        if self.convert_engine == "mineru":
            if not self.mineru_token and MINERU_TOKEN:
                self.mineru_token = MINERU_TOKEN
            if not self.mineru_token:
                raise ValueError(
                    "当 `convert_engine` 为 'mineru' 时，`mineru_token` 字段是必须的。"
                )
        if self.convert_engine == "mineru_deploy":
            if ENV_FORCE_OVERRIDE and ENV_SET.get("mineru_deploy_api_key"):
                self.mineru_deploy_api_key = MINERU_DEPLOY_API_KEY
            elif not self.mineru_deploy_api_key:
                self.mineru_deploy_api_key = MINERU_DEPLOY_API_KEY
            backend_aliases = {
                "vlm-auto-engine": "vlm-engine",
                "hybrid-auto-engine": "hybrid-engine",
            }
            self.mineru_deploy_backend = backend_aliases.get(
                self.mineru_deploy_backend, self.mineru_deploy_backend
            )
            if not self.mineru_deploy_base_url and MINERU_DEPLOY_BASE_URL:
                self.mineru_deploy_base_url = MINERU_DEPLOY_BASE_URL
            if not self.mineru_deploy_base_url:
                raise ValueError(
                    "当 `convert_engine` 为 'mineru_deploy' 时，`mineru_deploy_base_url` 字段是必须的。"
                )
            if (
                self.mineru_deploy_backend.endswith("-http-client")
                and not self.mineru_deploy_server_url
            ):
                raise ValueError(
                    "MinerU Deploy 使用 http-client backend 时，`mineru_deploy_server_url` 字段是必须的。"
                )
        return self


class TextWorkflowParams(BaseWorkflowParams):
    workflow_type: Literal["txt"] = Field(
        ..., description="指定使用纯文本的翻译工作流。"
    )
    insert_mode: Literal["replace", "append", "prepend"] = Field(
        INSERT_MODE,
        description="翻译文本的插入模式。'replace'：替换原文，'append'：附加到原文后，'prepend'：附加到原文前。",
    )
    separator: str = Field(
        SEPARATOR,
        description="当 insert_mode 为 'append' 或 'prepend' 时，用于分隔原文和译文的分隔符。",
    )
    segment_mode: Literal["line", "paragraph", "none"] = Field(
        default=SEGMENT_MODE,
        description="分段模式: 'line'(按行), 'paragraph'(按段), 'none'(全文)",
    )


class JsonWorkflowParams(BaseWorkflowParams):
    workflow_type: Literal["json"] = Field(
        ..., description="指定使用JSON的翻译工作流。"
    )
    json_paths: List[str] = Field(
        default_factory=lambda: ["$..*"],
        description="一个jsonpath-ng表达式列表，用于指定需要翻译的JSON字段。",
        examples=[["$.product.name", "$.product.description", "$.features[*]"]],
    )


class XlsxWorkflowParams(BaseWorkflowParams):
    workflow_type: Literal["xlsx"] = Field(
        ..., description="指定使用XLSX的翻译工作流。"
    )
    insert_mode: Literal["replace", "append", "prepend"] = Field(
        "replace",
        description="翻译文本的插入模式。'replace'：替换原文，'append'：附加到原文后，'prepend'：附加到原文前。",
    )
    separator: str = Field(
        "\n",
        description="当 insert_mode 为 'append' 或 'prepend' 时，用于分隔原文和译文的分隔符。",
    )
    translate_regions: Optional[List[str]] = Field(
        None,
        description="指定翻译区域列表。示例: ['Sheet1!A1:B10', 'C:D', 'E5']。如果不指定表名 (如 'C:D')，则应用于所有表。如果为 None，则翻译整个文件中的所有文本。",
        examples=[None],
    )
    office_password: Optional[str] = Field(
        default=None,
        description="用于解密加密文件的密码。如果文件未加密，此参数将被忽略。",
        examples=[None, "mypassword123"],
    )


class DocxWorkflowParams(BaseWorkflowParams):
    workflow_type: Literal["docx"] = Field(
        ..., description="指定使用DOCX的翻译工作流。"
    )
    insert_mode: Literal["replace", "append", "prepend"] = Field(
        "replace",
        description="翻译文本的插入模式。'replace'：替换原文，'append'：附加到原文后，'prepend'：附加到原文前。",
    )
    separator: str = Field(
        "\n",
        description="当 insert_mode 为 'append' 或 'prepend' 时，用于分隔原文和译文的分隔符。",
    )
    office_password: Optional[str] = Field(
        default=None,
        description="用于解密加密文件的密码。如果文件未加密，此参数将被忽略。",
        examples=[None, "mypassword123"],
    )


class SrtWorkflowParams(BaseWorkflowParams):
    workflow_type: Literal["srt"] = Field(
        ..., description="指定使用SRT字幕的翻译工作流。"
    )
    insert_mode: Literal["replace", "append", "prepend"] = Field(
        "replace",
        description="翻译文本的插入模式。'replace'：替换原文，'append'：附加到原文后，'prepend'：附加到原文前。",
    )
    separator: str = Field(
        "\n",
        description="当 insert_mode 为 'append' 或 'prepend' 时，用于分隔原文和译文的分隔符。",
    )


class EpubWorkflowParams(BaseWorkflowParams):
    workflow_type: Literal["epub"] = Field(
        ..., description="指定使用EPUB的翻译工作流。"
    )
    insert_mode: Literal["replace", "append", "prepend"] = Field(
        "replace",
        description="翻译文本的插入模式。'replace'：替换原文，'append'：附加到原文后，'prepend'：附加到原文前。",
    )
    separator: str = Field(
        "\n",
        description="当 insert_mode 为 'append' 或 'prepend' 时，用于分隔原文和译文的分隔符。",
    )


# --- HTML WORKFLOW PARAMS START ---
class HtmlWorkflowParams(BaseWorkflowParams):
    workflow_type: Literal["html"] = Field(
        ..., description="指定使用HTML的翻译工作流。"
    )
    insert_mode: Literal["replace", "append", "prepend"] = Field(
        "replace",
        description="翻译文本的插入模式。'replace'：替换原文，'append' :附加到原文后，'prepend'：附加到原文前。",
    )
    separator: str = Field(
        " ",
        description="当 insert_mode 为 'append' 或 'prepend' 时，用于分隔原文和译文的分隔符。",
    )


# --- HTML WORKFLOW PARAMS END ---


# --- ASS WORKFLOW PARAMS START ---
class AssWorkflowParams(BaseWorkflowParams):
    workflow_type: Literal["ass"] = Field(
        ..., description="指定使用ASS字幕的翻译工作流。"
    )
    insert_mode: Literal["replace", "append", "prepend"] = Field(
        "replace",
        description="翻译文本的插入模式。'replace'：替换原文，'append'：附加到原文后，'prepend'：附加到原文前。",
    )
    separator: str = Field(
        "\\N",
        description="当 insert_mode 为 'append' 或 'prepend' 时，用于分隔原文和译文的分隔符。ASS格式通常使用 \\N 作为换行符。",
    )


# --- ASS WORKFLOW PARAMS END ---


# --- PPTX WORKFLOW PARAMS START ---
class PPTXWorkflowParams(BaseWorkflowParams):
    workflow_type: Literal["pptx"] = Field(
        ..., description="指定使用PPTX的翻译工作流。"
    )
    insert_mode: Literal["replace", "append", "prepend"] = Field(
        "replace",
        description="翻译文本的插入模式。'replace'：替换原文，'append'：附加到原文后，'prepend'：附加到原文前。",
    )
    separator: str = Field(
        "\n",
        description="当 insert_mode 为 'append' 或 'prepend' 时，用于分隔原文和译文的分隔符。",
    )
    # target_cjk_font removed as per request


# --- PPTX WORKFLOW PARAMS END ---


TranslatePayload = Annotated[
    Union[
        AutoWorkflowParams,
        MarkdownWorkflowParams,
        TextWorkflowParams,
        JsonWorkflowParams,
        XlsxWorkflowParams,
        DocxWorkflowParams,
        SrtWorkflowParams,
        EpubWorkflowParams,
        HtmlWorkflowParams,
        AssWorkflowParams,
        PPTXWorkflowParams,
    ],
    Field(discriminator="workflow_type"),
]
