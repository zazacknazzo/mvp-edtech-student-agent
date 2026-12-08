"""Gemini SDK adapter. The runtime, not the SDK, executes function requests."""
from .runtime import ModelResponse, ToolCall, SYSTEM_PROMPT, ProviderRateLimited
from .tools import TOOL_SCHEMAS, json_schema

class GeminiModel:
    def __init__(self, api_key: str, model: str = "gemini-3.8-flash"):
        if not api_key:
            raise ValueError("GEMINI_API_KEY required")
        from google import genai
        from google.genai import types
        self._types = types
        self._client = genai.Client(api_key=api_key, http_options=types.HttpOptions(
            timeout=15000, retry_options=types.HttpRetryOptions(attempts=1)))
        self.model = model

    async def generate(self, history):
        types = self._types
        contents = [types.Content.model_validate(item) for item in history]
        declarations = [types.FunctionDeclaration(name=s["name"], description=s["description"],
                        parameters_json_schema=json_schema(s["parameters"])) for s in TOOL_SCHEMAS]
        try:
            response = await self._generate(contents, declarations)
        except Exception as error:
            if getattr(error, "code", None) == 429:
                raise ProviderRateLimited from None
            raise
        if not response.candidates or len(response.candidates) != 1:
            return ModelResponse({}, finish="INVALID")
        candidate = response.candidates[0]
        if candidate.content is None:
            return ModelResponse({}, finish="INVALID")
        text, calls = [], []
        for part in candidate.content.parts or []:
            if part.function_call:
                call = part.function_call
                calls.append(ToolCall(call.name or "", dict(call.args or {}), call.id))
            elif part.text and not part.thought:
                text.append(part.text)
        usage = response.usage_metadata.model_dump(exclude_none=True) if response.usage_metadata else None
        if usage and all(type(usage.get(k)) is int for k in ("candidates_token_count", "thoughts_token_count")):
            usage["completion_token_count"] = usage["candidates_token_count"] + usage["thoughts_token_count"]
        return ModelResponse(
            candidate.content.model_dump(mode="json", exclude_none=True),
            tuple(calls), "\n".join(text), getattr(candidate.finish_reason, "value", candidate.finish_reason) or "", usage)

    async def _generate(self, contents, declarations):
        types = self._types
        return await self._client.aio.models.generate_content(
            model=self.model, contents=contents,
            config=types.GenerateContentConfig(
                system_instruction=SYSTEM_PROMPT,
                tools=[types.Tool(function_declarations=declarations)],
                automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True),
                automatic_continuation=False,
                temperature=0.2, max_output_tokens=1536,
                thinking_config=types.ThinkingConfig(thinking_level="LOW"),
                candidate_count=1))
    async def close(self):
        await self._client.aio.aclose()
        self._client.close()
