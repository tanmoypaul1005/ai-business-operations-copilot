import json

from openai import AsyncOpenAI, OpenAIError

from app.llm.base import Capabilities, LLMError, LLMResult, Provider


class OpenAIProvider(Provider):
    name = "openai"

    def __init__(self, api_key: str):
        super().__init__(api_key)
        # the SDK retries connection errors, 429 and 5xx with exponential backoff
        self.client = AsyncOpenAI(api_key=api_key, max_retries=3, timeout=120)

    def capabilities(self, model: str) -> Capabilities:
        reasoning = model.startswith(("gpt-5", "gpt-6", "o1", "o3", "o4"))
        return Capabilities(temperature=not reasoning)

    def _input(self, messages: list[dict]) -> list[dict]:
        items: list[dict] = []
        for m in messages:
            if m["role"] == "tool":
                items.append({"type": "function_call_output", "call_id": m["tool_call_id"], "output": m["content"]})
            elif m["role"] == "assistant":
                raw = m.get("raw") or {}
                if raw.get("provider") == self.name:
                    items.extend(raw["items"])
                    continue
                if m.get("content"):
                    items.append({"role": "assistant", "content": m["content"]})
                for c in m.get("tool_calls") or []:
                    items.append({"type": "function_call", "call_id": c["id"], "name": c["name"],
                                  "arguments": json.dumps(c["args"])})
            elif m["role"] == "user":
                items.append({"role": "user", "content": m["content"]})
        return items

    async def stream(self, messages, model, *, tools=None, temperature=0.7, max_tokens=4096, schema=None):
        params: dict = {
            "model": model, "input": self._input(messages), "max_output_tokens": max_tokens,
            "stream": True, "store": False,
        }
        system = "\n\n".join(m["content"] for m in messages if m["role"] == "system")
        if system:
            params["instructions"] = system
        if self.capabilities(model).temperature:
            params["temperature"] = temperature
        else:
            params["include"] = ["reasoning.encrypted_content"]
        if tools:
            params["tools"] = [{"type": "function", "name": t.name, "description": t.description,
                                "parameters": t.parameters, "strict": False} for t in tools]
        if schema:
            params["text"] = {"format": {"type": "json_schema", "name": "result", "schema": schema, "strict": False}}
        try:
            events = await self.client.responses.create(**params)
            async for event in events:
                if event.type == "response.output_text.delta":
                    yield "text", event.delta
                elif event.type in ("response.completed", "response.incomplete"):
                    yield "done", self._result(event.response)
                elif event.type in ("response.failed", "error"):
                    raise LLMError("OpenAI generation failed")
        except OpenAIError as e:
            raise LLMError(f"OpenAI request failed ({getattr(e, 'status_code', None) or type(e).__name__})") from e

    def _result(self, response) -> LLMResult:
        calls, items = [], []
        for item in response.output:
            data = item.model_dump(mode="json", exclude_none=True)
            data.pop("status", None)
            items.append(data)
            if item.type == "function_call":
                calls.append({"id": item.call_id, "name": item.name, "args": json.loads(item.arguments or "{}")})
        usage = response.usage
        return LLMResult(
            text=response.output_text, tool_calls=calls,
            input_tokens=usage.input_tokens if usage else 0, output_tokens=usage.output_tokens if usage else 0,
            raw={"provider": self.name, "items": items},
        )

    async def embed(self, texts, model, dim, *, query=False):
        try:
            res = await self.client.embeddings.create(model=model, input=texts, dimensions=dim)
        except OpenAIError as e:
            raise LLMError(f"OpenAI embeddings failed ({getattr(e, 'status_code', None) or type(e).__name__})") from e
        return [d.embedding for d in res.data], res.usage.prompt_tokens
