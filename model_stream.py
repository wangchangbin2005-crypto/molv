"""Public model text and previews for request- and job-scoped streams."""
import asyncio
import json
import re
import time
from contextvars import ContextVar
import httpx

from fastapi import HTTPException
from fastapi.responses import StreamingResponse
import model_settings

listener = ContextVar("contract_model_listener", default=None)
_active_locale = "zh"


def set_active_locale(lang: str | None):
    global _active_locale
    if lang in ("zh", "en"):
        _active_locale = lang


def get_active_locale() -> str:
    return _active_locale


def preview(text, **fields):
    sink = listener.get()
    if sink:
        sink(dict(text=text, **fields))


def readable(raw, keys=("title", "text", "summary", "issue", "advice", "after", "replacement", "question")):
    """Decode only public answer fields, including the unfinished final JSON string."""
    parts = []
    pattern = r'"(?:' + "|".join(keys) + r')"\s*:\s*"((?:\\.|[^"\\])*)'
    for match in re.finditer(pattern, raw):
        value = match[1]
        try:
            parts.append(json.loads('"' + value + '"'))
        except ValueError:
            # A chunk may end halfway through a unicode escape.
            head = re.sub(r'\\u[0-9a-fA-F]{0,3}$', '', value)
            try:
                parts.append(json.loads('"' + head + '"'))
            except ValueError:
                pass
    return "\n".join(filter(None, parts))


def completion(instruction, materials):
    provider = model_settings.active_provider()
    key = provider["api_key"]
    model = provider["model"]
    base_url = (provider.get("base_url") or model_settings.DEFAULT_BASE_URL).rstrip("/")
    if not key and provider.get("preset") != "ollama":
        raise ValueError("后台尚未配置模型密钥。" if _active_locale != "en" else "AI model API key is not configured.")
    system_prompt = instruction
    if _active_locale == "en":
        system_prompt = (
            instruction
            + "\n\n[LANGUAGE MODE: ENGLISH]\n"
            "The user is currently viewing the application in English mode. "
            "Write ALL natural-language values (contract titles, clause headings, clause text, missing facts, "
            "review issues, legal advice, executive summaries, Q&A responses, and extracted obligations) "
            "strictly in clear, idiomatic, professional legal English. "
            "Keep all JSON schema keys and enum values exactly unchanged."
        )
    payload = dict(
        model=model,
        stream=True,
        max_tokens=8192,
        messages=[
            dict(role="system", content=system_prompt),
            dict(role="user", content=json.dumps(materials, ensure_ascii=False)),
        ],
    )
    if "deepseek" in base_url.lower() or "deepseek" in model.lower():
        payload["thinking"] = {"type": "disabled"}
    headers = {"Authorization": "Bearer " + key} if key else {}
    started = time.monotonic()
    try:
        with httpx.stream("POST", base_url + "/chat/completions", json=payload,
                          headers=headers, timeout=httpx.Timeout(60, connect=10)) as response:
            response.raise_for_status()
            finish = None
            for line in response.iter_lines():
                if time.monotonic() - started > 180:
                    raise TimeoutError()
                if not line.startswith("data:"):
                    continue
                data = line[5:].strip()
                if data == "[DONE]":
                    break
                choices = json.loads(data).get("choices") or []
                if choices:
                    choice = choices[0]
                    text = choice.get("delta", {}).get("content")
                    if isinstance(text, str) and text:
                        yield text
                    finish = choice.get("finish_reason") or finish
            if finish != "stop":
                raise ValueError("模型输出中断或达到长度上限。")
    except httpx.HTTPStatusError as exc:
        raise ValueError(f"模型服务返回 HTTP {exc.response.status_code}，请检查连接、额度或模型配置。") from exc
    except httpx.ConnectTimeout as exc:
        raise ValueError("未能在 8 秒内连上模型服务，请检查后端网络连接。") from exc
    except (TimeoutError, httpx.TransportError, OSError) as exc:
        raise ValueError("模型连接中断或超时。") from exc


def streaming_request(operation, *args):
    async def events():
        queue = asyncio.Queue()
        loop = asyncio.get_running_loop()
        def send(event):
            loop.call_soon_threadsafe(queue.put_nowait, event)
        def produce():
            token = listener.set(lambda data: send(dict(preview=data["text"])))
            try:
                send(dict(result=operation(*args)))
            except HTTPException as exc:
                send(dict(error=exc.detail))
            except Exception:
                send(dict(error="生成未完成，请重试。"))
            finally:
                listener.reset(token)
        task = asyncio.create_task(asyncio.to_thread(produce))
        try:
            while True:
                entry = await queue.get()
                yield json.dumps(entry, ensure_ascii=False) + "\n"
                if "result" in entry or "error" in entry:
                    break
        finally:
            # The bounded model request may finish after the reader disconnects.
            task.add_done_callback(lambda done: None if done.cancelled() else done.exception())
    return StreamingResponse(events(), media_type="application/x-ndjson",
                             headers={"Cache-Control":"no-store", "X-Accel-Buffering":"no"})
