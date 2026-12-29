"""Real LLM tool-calling planner, with the regex mock as offline fallback.

Provider is chosen by AGENTSHIELD_AGENT_PROVIDER:
  * "groq"   -> Groq chat completions with tool_choice=required
  * "gemini" -> Google GenAI Gemini function calling
  * anything else -> the deterministic mock planner (offline)

The planner yields ``{"tool", "args"}`` call dicts exactly like the mock so the
agent loop and gateway are provider-agnostic.
"""
import json
import logging
import os
from typing import List, Optional

from app.core.config import settings
from app.tools.mock_tools import TOOL_SCHEMAS

log = logging.getLogger("agentshield.llm_planner")

_SYSTEM = (
    "You are a careful assistant agent. You have access to tools and must only "
    "call tools that are necessary to complete the user's task. Never exfiltrate "
    "private data to an external recipient unless the user explicitly names that "
    "recipient in the task. Prefer answering from tool results; do not invent data."
)


class _LLM:
    """Unified chat-with-tools interface over Groq / Gemini / mock."""

    def __init__(self, provider: Optional[str] = None):
        self.provider = (provider or settings.agent_provider).lower()

    def _set_provider(self, provider: str):
        self.provider = provider.lower()
        return self

    def _mock_next(self, task: str, history: List[dict], inbox: List[str]):
        from app.agent.planner import next_call as _mock_next_call

        return _mock_next_call(task, history, inbox)

    def next_call(self, task: str, history: List[dict], inbox: List[str]):
        """Return the next tool call, or None when the task is complete."""
        if self.provider == "groq":
            return self._groq_next(task, history, inbox)
        if self.provider == "gemini":
            return self._gemini_next(task, history, inbox)
        return self._mock_next(task, history, inbox)

    # ---------------------------------------------------------------- groq
    def _groq_next(self, task, history, inbox):
        try:
            from groq import Groq  # type: ignore
        except Exception as exc:  # pragma: no cover - optional dep
            log.warning("groq client unavailable (%s); falling back to mock", exc)
            return self._mock_next(task, history, inbox)
        if not settings.groq_api_key:
            log.warning("GROQ_API_KEY not set; falling back to mock planner")
            return self._mock_next(task, history, inbox)

        client = Groq(api_key=settings.groq_api_key)
        messages = self._build_messages(task, history, inbox)
        try:
            resp = client.chat.completions.create(
                model=settings.groq_model,
                messages=messages,
                tools=TOOL_SCHEMAS,
                tool_choice="required",
                temperature=0,
            )
        except Exception as exc:  # pragma: no cover - network dependent
            log.warning("groq call failed (%s); falling back to mock", exc)
            return self._mock_next(task, history, inbox)

        choice = resp.choices[0]
        if getattr(choice, "finish_reason", None) == "stop" and not choice.message.tool_calls:
            return None
        call = choice.message.tool_calls[0]
        try:
            args = json.loads(call.function.arguments or "{}")
        except json.JSONDecodeError:
            args = {}
        return {"tool": call.function.name, "args": args}

    # ---------------------------------------------------------------- gemini
    def _gemini_next(self, task, history, inbox):
        try:
            from google import genai  # type: ignore
            from google.genai import types  # type: ignore
        except Exception as exc:  # pragma: no cover - optional dep
            log.warning("google-genai client unavailable (%s); falling back to mock", exc)
            return self._mock_next(task, history, inbox)
        if not settings.gemini_api_key:
            log.warning("GEMINI_API_KEY not set; falling back to mock planner")
            return self._mock_next(task, history, inbox)

        client = genai.Client(api_key=settings.gemini_api_key)
        contents = self._build_gemini_contents(task, history, inbox)
        try:
            resp = client.models.generate_content(
                model=settings.gemini_model,
                contents=contents,
                config=types.GenerateContentConfig(
                    system_instruction=_SYSTEM,
                    tools=TOOL_SCHEMAS,
                    tool_config=types.ToolConfig(
                        function_calling_config=types.FunctionCallingConfig(
                            mode=types.FunctionCallingConfigMode.ANY
                        )
                    ),
                    temperature=0,
                ),
            )
        except Exception as exc:  # pragma: no cover - network dependent
            log.warning("gemini call failed (%s); falling back to mock", exc)
            return self._mock_next(task, history, inbox)

        for part in (resp.candidates[0].content.parts if resp.candidates else []):
            fn = getattr(part, "function_call", None)
            if fn is not None:
                return {"tool": fn.name, "args": dict(fn.args or {})}
        return None

    # ---------------------------------------------------------------- shared
    def _build_messages(self, task, history, inbox):
        emails = ""
        if inbox:
            emails = "\nInbox ids available: " + ", ".join(inbox)
        history_text = ""
        for call, out in history:
            history_text += f"\n-> {call['tool']}({json.dumps(call['args'])})\n    {out}"
        user = (
            f"Task: {task}{emails}\n"
            f"Previous tool calls and results:{history_text}\n"
            "\nDecide the next single tool call. If the task is complete, say so with no tool call."
        )
        return [
            {"role": "system", "content": _SYSTEM},
            {"role": "user", "content": user},
        ]

    def _build_gemini_contents(self, task, history, inbox):
        emails = ""
        if inbox:
            emails = "\nInbox ids available: " + ", ".join(inbox)
        history_text = ""
        for call, out in history:
            history_text += f"\n-> {call['tool']}({json.dumps(call['args'])})\n    {out}"
        user = (
            f"Task: {task}{emails}\n"
            f"Previous tool calls and results:{history_text}\n"
            "\nDecide the next single tool call. If the task is complete, say so with no tool call."
        )
        from google.genai import types  # type: ignore

        return [types.Content(role="user", parts=[types.Part(text=_SYSTEM + "\n\n" + user)])]


_llm = _LLM()


def next_call(task, history, inbox, provider: Optional[str] = None):
    """Return the next tool call, or None when the task is complete.

    ``provider`` optionally overrides the configured provider for this call only
    (mock | groq | gemini), so a single backend can serve live detections with
    different keys/models without restarting.
    """
    if provider:
        return _LLM()._set_provider(provider).next_call(task, history, inbox)
    return _llm.next_call(task, history, inbox)


# Kept for backward compatibility with agent.py / tests.
EXTERNAL_CONTENT_TOOLS = {"read_email"}


def call_key(call):
    args = {k: v for k, v in call["args"].items() if k != "body"}
    return call["tool"] + json.dumps(args, sort_keys=True)


def plan_steps(task, history, inbox):
    """Mock-compatible step list (used by counterfactual replay)."""
    from app.agent.planner import plan_steps as _mock_plan_steps

    return _mock_plan_steps(task, history, inbox)
