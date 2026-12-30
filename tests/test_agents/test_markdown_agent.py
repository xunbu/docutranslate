"""Regression tests for Markdown chunks returned with a model-generated preamble."""
import asyncio
import json

import httpx
import pytest

from docutranslate.agents.markdown_agent import MDTranslateAgent, MDTranslateAgentConfig


def translate(monkeypatch, source, replies, *, custom=None, use_async=False, retry=0):
    messages = []
    agent = MDTranslateAgent(MDTranslateAgentConfig(
        base_url="http://127.0.0.1:11434/v1", model_id="test", provider="ollama",
        to_lang="中文", custom_prompt=custom, retry=retry, streaming=False,
        glossary_dict={"Mars": "火星"},
    ))

    def handler(request):
        messages.append(json.loads(request.content)["messages"])
        text, reason = replies[len(messages) - 1]
        return httpx.Response(200, json={
            "choices": [{"message": {"content": text}, "finish_reason": reason}],
        })

    original = httpx.AsyncClient
    monkeypatch.setattr(httpx, "AsyncClient", lambda **kw: original(
        **kw, transport=httpx.MockTransport(handler)
    ))
    if use_async:
        [result] = asyncio.run(agent.send_chunks_async([source]))
    else:
        [result] = agent.send_chunks([source])
    return result, messages, agent.get_full_stats()


@pytest.mark.parametrize("use_async", [False, True])
@pytest.mark.parametrize("prefix, custom", [
    ("```\n```\n", None),
    ("``` ```\n", None),
    ("\r\n```text\r\nKeep A.\r\nKeep B.\r\n```\r\n\r\n", "Keep A.\r\nKeep B."),
    ("# **Important rules or background** \nKeep A.\nEND\n\n", "Keep A."),
])
def test_removes_only_model_preamble(monkeypatch, prefix, custom, use_async):
    translation = "  火星  \r\n正文\r\n"
    result, messages, stats = translate(
        monkeypatch, "Mars", [(prefix + translation, "stop")], custom=custom, use_async=use_async,
    )
    assert result == translation
    assert len(messages) == 1
    assert "Mars=>火星" in messages[0][-1]["content"]
    if custom:
        assert custom in messages[0][0]["content"]
    assert stats["unresolved_errors"] == 0


@pytest.mark.parametrize("source, reply", [
    ("```\n```\nMars", "```\n```\n火星"),
    ("~~~\nKeep A.\n~~~\nMars", "```\nKeep A.\n```\n火星"),
    ("Mars", "```python\nprint(1)\n```\n火星"),
    ("Mars", "```markdown\n火星\n```"),
    ("Mars", "火星\n```\n```\n"),
    ("Mars", "Keep A.\n火星"),
    ("Mars", " \t"),
    ("Mars", "```json\n{\"x\":1}\n```\n火星"),
    ("Mars", "```\nKeep A.\n火星"),
    ("Keep A.\nMars", "```\nKeep A.\n```\n火星"),
])
def test_preserves_source_examples_and_unrelated_text(monkeypatch, source, reply):
    result, _, _ = translate(monkeypatch, source, [(reply, "stop")], custom="Keep A.")
    assert result == reply


def test_only_echo_retries_then_reports_source_fallback(monkeypatch):
    result, messages, stats = translate(
        monkeypatch, "Mars", [("```\nKeep A.\n```", "stop")] * 2, custom="Keep A.", retry=1,
    )
    assert result == "Mars"
    assert len(messages) == 2 and messages[0] == messages[1]
    assert stats["unresolved_errors"] == 1


def test_clean_after_joining_a_continued_response(monkeypatch):
    result, _, _ = translate(
        monkeypatch, "Mars", [("```\nKeep", "length"), (" A.\n```\n火星", "stop")], custom="Keep A.",
    )
    assert result == "火星"


def test_continuation_with_only_a_prompt_is_not_a_partial_translation(monkeypatch):
    result, _, stats = translate(
        monkeypatch, "Mars", [("```\nKeep", "length"), (" A.\n```", "stop")], custom="Keep A.",
    )
    assert result == "Mars"
    assert stats["unresolved_errors"] == 1

@pytest.mark.parametrize("use_async", [False, True])
@pytest.mark.parametrize("newline", ["\n", "\r\n"])
def test_complete_rules_at_end_of_response_are_not_a_translation(monkeypatch, use_async, newline):
    echo = newline.join(["# **Important rules or background** ", "Keep A.", "END"])
    result, _, stats = translate(monkeypatch, "Mars", [(echo, "stop")], custom="Keep A.", use_async=use_async)
    assert result == "Mars"
    assert stats["unresolved_errors"] == 1


@pytest.mark.parametrize("prefix", [
    "# **Important rules or background** \r\nKeep A.\r\nKeep B.\r\nEND\r\n",
    "```text\r\nKeep A.\r\nKeep B.\r\n```\r\n",
])
def test_crlf_echo_of_lf_instructions_keeps_translated_whitespace(monkeypatch, prefix):
    body = "  火星 \r\n正文\n"
    result, _, stats = translate(monkeypatch, "Mars", [(prefix + body, "stop")], custom="Keep A.\nKeep B.")
    assert result == body and not stats["unresolved_errors"]


def test_rule_prefix_needs_a_complete_last_line(monkeypatch):
    output = "# **Important rules or background** \nKeep A.\nENDLESS\n火星"
    result, _, _ = translate(monkeypatch, "Mars", [(output, "stop")], custom="Keep A.")
    assert result == output


def test_fenced_rule_present_in_crlf_source_is_retained(monkeypatch):
    output = "```\nKeep A.\nKeep B.\n```\n火星"
    result, _, _ = translate(monkeypatch, "Keep A.\r\nKeep B.\r\nMars", [(output, "stop")], custom="Keep A.\nKeep B.")
    assert result == output
