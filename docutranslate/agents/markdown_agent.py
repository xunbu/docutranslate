# SPDX-FileCopyrightText: 2025 QinHan
# SPDX-License-Identifier: MPL-2.0
import re
from dataclasses import dataclass

from .agent import Agent, AgentConfig
from ..glossary.glossary import Glossary


# Only inspect a complete block at the start of a reply. Never strip arbitrary
# fenced Markdown or search for instructions in the body of a translation.
_LEADING_FENCE = re.compile(
    r" {0,3}```(?:[ \t]+|(?:markdown|md|text)?[ \t]*\r?\n(.*?)^ {0,3})```[ \t]*(?:\r?\n|\Z)",
    re.IGNORECASE | re.MULTILINE | re.DOTALL,
)


def _lf(text: str) -> str:
    return text.replace("\r\n", "\n")


def get_original_markdown(prompt: str):
    match = re.search(r'<input>\n(.*)\n</input>', prompt, re.DOTALL)
    if match:
        return match.group(1)
    else:
        raise ValueError("无法从prompt中提取初始文本")


def generate_prompt(markdown_text: str, to_lang: str):
    """Build the dynamic suffix; reusable translation rules live in the system prompt."""
    return f"""Translate the following markdown input into {to_lang}:
<input>
{markdown_text}
</input>
"""


def _build_system_prompt(to_lang: str) -> str:
    return f"""# Role
You are a professional machine translation engine.

# Task
Treat each input as markdown and translate it into {to_lang}.

# Requirements
- Output the translated markdown only. Do not add explanations or notes and do not wrap the result in a markdown code block.
- Preserve special tags and non-translatable elements such as code, brand names, and technical terms.
- Represent every formula as valid, parsable LaTeX enclosed by `$`, `\\(\\)`, or `$$`; correct malformed formula delimiters when necessary.
- Remove or correct obviously abnormal characters without changing the original meaning.
- Preserve citation text exactly and do not translate it. Examples include `[1] Author A, Author B. "Original Title". Journal, 2023.` and `[2] 作者C. 《中文标题》. 期刊, 2022.`
"""


@dataclass
class MDTranslateAgentConfig(AgentConfig):
    to_lang: str
    custom_prompt: str | None = None
    glossary_dict: dict[str, str] | None = None


class MDTranslateAgent(Agent):
    def __init__(self, config: MDTranslateAgentConfig):
        super().__init__(config)
        self.to_lang = config.to_lang
        self.system_prompt = _build_system_prompt(self.to_lang)
        self.custom_prompt = config.custom_prompt
        self._custom_rules = ""
        if config.custom_prompt:
            self._custom_rules = f"# **Important rules or background** \n{self.custom_prompt}\nEND\n"
            self.system_prompt += "\n" + self._custom_rules
        self.glossary_dict = config.glossary_dict

    def _pre_send_handler(self, system_prompt, prompt):
        if self.glossary_dict:
            glossary = Glossary(glossary_dict=self.glossary_dict)
            incremental_glossary = glossary.build_incremental_prompt(prompt)
            if incremental_glossary:
                prompt = incremental_glossary + "\n" + prompt
        return system_prompt, prompt

    def _result_handler(self, result: str, prompt: str, logger):
        if not result:
            return result
        reply = result.lstrip("\r\n")
        fence = _LEADING_FENCE.match(reply)
        if fence:
            echo = _lf(fence[1] or "").strip()
            if echo and echo not in {
                _lf(self.custom_prompt or "").strip(), _lf(self._custom_rules).strip(), _lf(self.system_prompt).strip()
            }:
                return result
            remainder = reply[fence.end():]
        else:
            # Outside fences require the full instruction block, including its
            # heading. A short custom instruction can also be legitimate prose.
            normalized = _lf(reply)
            for block in (self.system_prompt, self._custom_rules):
                prefix = _lf(block).rstrip("\n")
                if prefix and (normalized == prefix or normalized.startswith(prefix + "\n")):
                    echo = prefix.strip()
                    # Compare line endings loosely but preserve the translated body byte for byte.
                    remainder = "" if normalized == prefix else reply.split("\n", prefix.count("\n") + 1)[-1]
                    break
            else:
                return result

        source = get_original_markdown(prompt)
        if (fence and ("```" in source or "~~~" in source)) or (echo and echo in _lf(source)):
            return result
        if not remainder.strip():
            # Continuations can keep the raw text on AgentResultError. Here
            # there is no usable text, so use the invalid-response retry path.
            raise ValueError("Markdown 响应只有空代码框或提示词，没有译文")
        return remainder.lstrip("\r\n")

    def send_chunks(self, prompts: list[str]):
        prompts = [generate_prompt(prompt, self.to_lang) for prompt in prompts]
        return super().send_prompts(prompts=prompts, pre_send_handler=self._pre_send_handler,
                                    result_handler=self._result_handler,
                                    error_result_handler=lambda prompt, logger: get_original_markdown(prompt))

    async def send_chunks_async(self, prompts: list[str]):
        prompts = [generate_prompt(prompt, self.to_lang) for prompt in prompts]
        return await super().send_prompts_async(prompts=prompts, pre_send_handler=self._pre_send_handler,
                                                result_handler=self._result_handler,
                                                error_result_handler=lambda prompt, logger: get_original_markdown(
                                                    prompt))

    def update_glossary_dict(self, update_dict: dict | None):
        if self.glossary_dict is None:
            self.glossary_dict = {}
        if update_dict is not None:
            self.glossary_dict = self.glossary_dict | update_dict
