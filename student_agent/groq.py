"""Groq Chat Completions adapter; all academic tool execution stays in Runtime."""
import json

import httpx

from .runtime import ModelResponse, SYSTEM_PROMPT, ToolCall
from .tools import TOOL_SCHEMAS


class GroqError(Exception):
    def __init__(self, http_status: int):
        self.http_status = http_status
        super().__init__("Groq request unavailable")


def _schema(value):
    if isinstance(value, list):
        return [_schema(v) for v in value]
    if isinstance(value, dict):
        return {k: v.lower() if k == "type" and isinstance(v, str) else _schema(v)
                for k, v in value.items()}
    return value


def _messages(history):
    messages = [{"role": "system", "content": SYSTEM_PROMPT}]
    for message in history:
        parts = message["parts"]
        text = "\n".join(p["text"] for p in parts if "text" in p and not p.get("thought"))
        if message["role"] == "user":
            responses = [p["function_response"] for p in parts if "function_response" in p]
            if responses:
                for result in responses:
                    if not result.get("id"):
                        raise ValueError("Missing tool response ID")
                    messages.append({"role": "tool", "tool_call_id": result["id"],
                                     "content": json.dumps(result["response"], ensure_ascii=False)})
            else:
                messages.append({"role": "user", "content": text})
        elif message["role"] == "model":
            calls = [p["function_call"] for p in parts if "function_call" in p]
            assistant = {"role": "assistant", "content": text or None}
            if calls:
                assistant["tool_calls"] = [{"id": c["id"], "type": "function", "function": {
                    "name": c["name"], "arguments": json.dumps(c["args"], ensure_ascii=False)}} for c in calls]
            messages.append(assistant)
        else:
            raise ValueError("Invalid history role")
    return messages


def _usage(value):
    if not isinstance(value, dict):
        return None
    usage = {}
    for source, target in (("prompt_tokens", "prompt_token_count"), ("total_tokens", "total_token_count")):
        if type(value.get(source)) is int and value[source] >= 0:
            usage[target] = value[source]
    completion = value.get("completion_tokens")
    details = value.get("completion_tokens_details")
    reasoning = details.get("reasoning_tokens") if isinstance(details, dict) else None
    # Groq's completion_tokens includes reasoning; never count it twice.
    if type(completion) is int and type(reasoning) is int and 0 <= reasoning <= completion:
        usage.update(candidates_token_count=completion-reasoning, thoughts_token_count=reasoning)
    return usage or None


class GroqModel:
    def __init__(self, api_key: str, model: str = "openai/gpt-oss-120b", *, client=None):
        if not api_key:
            raise ValueError("GROQ_API_KEY required")
        self._api_key = api_key
        self._owns_client = client is None
        self._client = client if client is not None else httpx.AsyncClient(
            timeout=15.0, follow_redirects=False, trust_env=False)
        self.model = model

    async def generate(self, history):
        try:
            response = await self._client.post("https://api.groq.com/openai/v1/chat/completions",
                headers={"Authorization": f"Bearer {self._api_key}"},
                timeout=15.0, follow_redirects=False,
                json={"model": self.model, "messages": _messages(history),
                      "tools": [{"type": "function", "function": _schema(s)} for s in TOOL_SCHEMAS],
                      "tool_choice": "auto", "parallel_tool_calls": False,
                      "max_completion_tokens": 1536, "temperature": 0.2,
                      "reasoning_effort": "low", "include_reasoning": False, "stream": False, "n": 1})
        except httpx.TimeoutException:
            raise TimeoutError from None
        except httpx.HTTPError:
            raise GroqError(0) from None
        if response.status_code != 200:
            raise GroqError(response.status_code)
        try:
            data = response.json()
            if len(data["choices"]) != 1:
                raise ValueError("Invalid candidates")
            choice = data["choices"][0]
            message, reason = choice["message"], choice["finish_reason"]
            if message["role"] != "assistant" or reason not in {"stop", "tool_calls"}:
                raise ValueError("Incomplete response")
            text = message.get("content")
            if text is not None and not isinstance(text, str):
                raise ValueError("Invalid text")
            calls, parts = [], []
            if text:
                parts.append({"text": text})
            for call in message.get("tool_calls") or []:
                function = call["function"]
                args = json.loads(function["arguments"])
                if (call["type"] != "function" or not isinstance(args, dict)
                        or not isinstance(call["id"], str) or not call["id"]
                        or not isinstance(function["name"], str) or not function["name"]):
                    raise ValueError("Invalid function call")
                calls.append(ToolCall(function["name"], args, call["id"]))
                parts.append({"function_call": {"name": function["name"], "args": args, "id": call["id"]}})
            if bool(calls) != (reason == "tool_calls"):
                raise ValueError("Invalid finish reason")
            return ModelResponse({"role": "model", "parts": parts}, tuple(calls), text,
                                 usage=_usage(data.get("usage")))
        except (ValueError, KeyError, TypeError, IndexError):
            return ModelResponse({}, finish="INVALID")

    async def close(self):
        if self._owns_client:
            await self._client.aclose()
