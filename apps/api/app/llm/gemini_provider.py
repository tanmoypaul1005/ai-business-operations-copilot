import json
import uuid

import httpx
from google import genai
from google.genai import errors, types

from app.llm.base import LLMError, LLMResult, Provider


class GeminiProvider(Provider):
    name = "gemini"

    def __init__(self, api_key: str):
        super().__init__(api_key)
        retry = types.HttpRetryOptions(attempts=4, http_status_codes=[408, 429, 500, 502, 503, 504])
        self.client = genai.Client(api_key=api_key, http_options=types.HttpOptions(retry_options=retry, timeout=120_000))

    def _contents(self, messages: list[dict]) -> list[types.Content]:
        contents: list[types.Content] = []
        for m in messages:
            if m["role"] == "system":
                continue
            if m["role"] == "tool":
                part = types.Part(function_response=types.FunctionResponse(
                    id=m.get("provider_call_id"), name=m["name"], response={"result": m["content"]}))
                # all responses to one model turn must be in a single content
                if contents and contents[-1].role == "user" and contents[-1].parts[0].function_response:
                    contents[-1].parts.append(part)
                else:
                    contents.append(types.Content(role="user", parts=[part]))
            elif m["role"] == "assistant":
                raw = m.get("raw") or {}
                if raw.get("provider") == self.name and raw["items"]:
                    parts = [types.Part.model_validate_json(json.dumps(p)) for p in raw["items"]]
                else:
                    parts = [types.Part(text=m["content"])] if m.get("content") else []
                    parts += [types.Part(function_call=types.FunctionCall(name=c["name"], args=c["args"]))
                              for c in m.get("tool_calls") or []]
                if parts:
                    contents.append(types.Content(role="model", parts=parts))
            else:
                contents.append(types.Content(role="user", parts=[types.Part(text=m["content"])]))
        return contents

    async def stream(self, messages, model, *, tools=None, temperature=0.7, max_tokens=4096, schema=None):
        config = types.GenerateContentConfig(
            system_instruction="\n\n".join(m["content"] for m in messages if m["role"] == "system") or None,
            temperature=temperature, max_output_tokens=max_tokens,
        )
        if tools:
            config.tools = [types.Tool(function_declarations=[
                types.FunctionDeclaration(name=t.name, description=t.description, parameters_json_schema=t.parameters)
                for t in tools])]
        if schema:
            config.response_mime_type = "application/json"
            config.response_json_schema = schema
        result = LLMResult(raw={"provider": self.name, "items": []})
        try:
            chunks = await self.client.aio.models.generate_content_stream(
                model=model, contents=self._contents(messages), config=config)
            async for chunk in chunks:
                usage = chunk.usage_metadata
                if usage:
                    result.input_tokens = usage.prompt_token_count or result.input_tokens
                    result.output_tokens = (usage.candidates_token_count or 0) + (usage.thoughts_token_count or 0)
                content = chunk.candidates[0].content if chunk.candidates else None
                for part in (content.parts if content else None) or []:
                    result.raw["items"].append(part.model_dump(mode="json", exclude_none=True))
                    if part.function_call:
                        call = part.function_call
                        result.tool_calls.append({"id": call.id or uuid.uuid4().hex, "provider_call_id": call.id,
                                                  "name": call.name, "args": dict(call.args or {})})
                    elif part.text and not part.thought:
                        result.text += part.text
                        yield "text", part.text
        except (errors.APIError, httpx.HTTPError) as e:
            code = getattr(e, "code", None) or type(e).__name__
            hint = {404: "; this model is not available, pick another one", 429: "; quota exceeded",
                    503: "; the model is busy, try again or pick another one"}.get(code, "")
            raise LLMError(f"Gemini request failed ({code}){hint}") from e
        yield "done", result

    async def embed(self, texts, model, dim, *, query=False):
        config = types.EmbedContentConfig(
            output_dimensionality=dim, task_type="RETRIEVAL_QUERY" if query else "RETRIEVAL_DOCUMENT")
        vectors: list[list[float]] = []
        try:
            for i in range(0, len(texts), 100):
                contents = [types.Content(parts=[types.Part(text=t)]) for t in texts[i:i + 100]]
                res = await self.client.aio.models.embed_content(model=model, contents=contents, config=config)
                vectors.extend(e.values for e in res.embeddings)
        except (errors.APIError, httpx.HTTPError) as e:
            raise LLMError(f"Gemini embeddings failed ({getattr(e, 'code', None) or type(e).__name__})") from e
        if len(vectors) != len(texts):
            raise LLMError("Gemini returned an unexpected number of embeddings")
        # the API does not report embedding tokens; estimate at ~4 characters per token
        return vectors, sum(len(t) for t in texts) // 4
