from __future__ import annotations

import asyncio
import base64
import json
import os
import re
from collections.abc import AsyncIterator
from typing import Any
from urllib.parse import urlparse

import httpx


class LLMError(RuntimeError):
    pass


def is_local_base_url(base_url: str) -> bool:
    parsed = urlparse((base_url or "").strip())
    host = (parsed.hostname or "").lower()
    return host in {"localhost", "127.0.0.1", "::1"} or host.endswith(".local")


def _chat_url(base_url: str) -> str:
    base = (base_url or "").strip().rstrip("/")
    if not base:
        raise LLMError("模型 Base URL 不能为空")
    if base.endswith("/chat/completions"):
        return base
    parsed = urlparse(base)
    if not parsed.scheme or not parsed.netloc:
        raise LLMError("模型 Base URL 必须是 http(s) 地址")
    if parsed.path in {"", "/"}:
        base += "/v1"
    return base + "/chat/completions"


def _error_text(response: httpx.Response) -> str:
    try:
        payload = response.json()
    except Exception:
        return (response.text or f"HTTP {response.status_code}")[:500]
    if isinstance(payload, dict):
        error = payload.get("error")
        if isinstance(error, dict):
            return str(error.get("message") or error.get("code") or error)[:500]
        if error:
            return str(error)[:500]
        if payload.get("message"):
            return str(payload["message"])[:500]
    return json.dumps(payload, ensure_ascii=False)[:500]


def parse_json_object(text: str) -> dict[str, Any] | None:
    text = (text or "").strip()
    if not text:
        return None
    text = re.sub(r"^```(?:json)?\s*", "", text, flags=re.IGNORECASE)
    text = re.sub(r"\s*```$", "", text)
    try:
        value = json.loads(text)
        return value if isinstance(value, dict) else None
    except ValueError:
        pass
    start = text.find("{")
    end = text.rfind("}")
    if start < 0 or end <= start:
        return None
    try:
        value = json.loads(text[start : end + 1])
        return value if isinstance(value, dict) else None
    except ValueError:
        return None


class LLMClient:
    def __init__(self, base_url: str, api_key: str, model: str, timeout: int = 60):
        self.base_url = base_url
        self.api_key = api_key
        self.model = model
        self.timeout = timeout

    def _headers(self) -> dict[str, str]:
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        return headers

    def _payload(
        self,
        messages: list[dict[str, str]],
        *,
        stream: bool,
        temperature: float,
        max_tokens: int,
        json_mode: bool,
    ) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "model": self.model,
            "messages": messages,
            "stream": stream,
            "temperature": temperature,
            "max_tokens": max_tokens,
        }
        if json_mode:
            payload["response_format"] = {"type": "json_object"}
        return payload

    async def _post(
        self,
        messages: list[dict[str, str]],
        *,
        temperature: float,
        max_tokens: int,
        json_mode: bool,
    ) -> dict[str, Any]:
        payload = self._payload(
            messages,
            stream=False,
            temperature=temperature,
            max_tokens=max_tokens,
            json_mode=json_mode,
        )
        timeout = httpx.Timeout(connect=15, read=self.timeout, write=30, pool=15)
        async with httpx.AsyncClient(timeout=timeout) as client:
            response = await client.post(
                _chat_url(self.base_url), headers=self._headers(), json=payload
            )
            if response.status_code >= 400 and json_mode:
                # Some OpenAI-compatible providers do not implement response_format.
                payload.pop("response_format", None)
                response = await client.post(
                    _chat_url(self.base_url), headers=self._headers(), json=payload
                )
            if response.status_code >= 400:
                raise LLMError(
                    f"模型接口返回 {response.status_code}：{_error_text(response)}"
                )
            try:
                return response.json()
            except ValueError as exc:
                raise LLMError("模型接口返回了无法解析的响应") from exc

    async def complete(
        self,
        messages: list[dict[str, str]],
        *,
        temperature: float = 0.2,
        max_tokens: int = 1200,
        json_mode: bool = False,
    ) -> str:
        data = await self._post(
            messages,
            temperature=temperature,
            max_tokens=max_tokens,
            json_mode=json_mode,
        )
        choices = data.get("choices") or []
        if not choices:
            raise LLMError("模型没有返回 choices")
        message = choices[0].get("message") or {}
        content = message.get("content")
        if isinstance(content, list):
            content = "".join(
                part.get("text", "") for part in content if isinstance(part, dict)
            )
        return str(content or "").strip()

    async def complete_vision(
        self,
        prompt: str,
        images: list[tuple[str, bytes]],
        *,
        temperature: float = 0.2,
        max_tokens: int = 1200,
    ) -> str:
        content: list[dict[str, Any]] = [{"type": "text", "text": prompt}]
        for mime, data in images:
            encoded = base64.b64encode(data).decode("ascii")
            content.append(
                {
                    "type": "image_url",
                    "image_url": {"url": f"data:{mime or 'image/png'};base64,{encoded}"},
                }
            )
        payload = {
            "model": self.model,
            "messages": [{"role": "user", "content": content}],
            "stream": False,
            "temperature": temperature,
            "max_tokens": max_tokens,
        }
        timeout = httpx.Timeout(connect=15, read=self.timeout, write=30, pool=15)
        async with httpx.AsyncClient(timeout=timeout) as client:
            response = await client.post(
                _chat_url(self.base_url), headers=self._headers(), json=payload
            )
            if response.status_code >= 400:
                raise LLMError(
                    f"视觉模型返回 {response.status_code}：{_error_text(response)}"
                )
            try:
                data = response.json()
            except ValueError as exc:
                raise LLMError("视觉模型返回了无法解析的响应") from exc
        choices = data.get("choices") or []
        if not choices:
            raise LLMError("视觉模型没有返回 choices")
        message = choices[0].get("message") or {}
        result = message.get("content")
        if isinstance(result, list):
            result = "".join(
                part.get("text", "") for part in result if isinstance(part, dict)
            )
        return str(result or "").strip()

    async def stream(
        self,
        messages: list[dict[str, str]],
        *,
        temperature: float = 0.4,
        max_tokens: int = 4096,
    ) -> AsyncIterator[str]:
        payload = self._payload(
            messages,
            stream=True,
            temperature=temperature,
            max_tokens=max_tokens,
            json_mode=False,
        )
        timeout = httpx.Timeout(connect=15, read=self.timeout, write=30, pool=15)
        async with httpx.AsyncClient(timeout=timeout) as client:
            async with client.stream(
                "POST", _chat_url(self.base_url), headers=self._headers(), json=payload
            ) as response:
                if response.status_code >= 400:
                    body = await response.aread()
                    text = body.decode("utf-8", errors="replace")[:500]
                    raise LLMError(f"模型接口返回 {response.status_code}：{text}")
                async for line in response.aiter_lines():
                    line = line.strip()
                    if not line or not line.startswith("data:"):
                        continue
                    data = line[5:].strip()
                    if data == "[DONE]":
                        break
                    try:
                        event = json.loads(data)
                    except ValueError:
                        continue
                    choices = event.get("choices") or []
                    if not choices:
                        continue
                    delta = choices[0].get("delta") or {}
                    content = delta.get("content")
                    if content:
                        yield str(content)


class MockLLM:
    """A local demo model so the UI can be exercised without an API key."""

    model = "demo"

    async def complete(
        self,
        messages: list[dict[str, str]],
        *,
        temperature: float = 0.2,
        max_tokens: int = 1200,
        json_mode: bool = False,
    ) -> str:
        user_text = ""
        for message in reversed(messages):
            if message.get("role") == "user":
                user_text = message.get("content", "")
                break
        system = "\n".join(
            message.get("content", "")
            for message in messages
            if message.get("role") == "system"
        )
        if "精确解题器" in system:
            return json.dumps(
                {
                    "final_answer": "演示模式答案（配置模型后生成真实答案）",
                    "solution": ["演示模式只验证流程，不提供真实解题步骤。"],
                    "hints": [
                        "先复述题意，写出已知量和未知量。",
                        "想一想这个题目涉及哪个概念或公式。",
                        "试着画一个图或列出第一步等式。",
                        "先完成第一步，再检查单位或条件。",
                        "如果还卡住，可以看一个换数字的同类例题。",
                        "需要完整解答时，明确点击看答案。",
                    ],
                },
                ensure_ascii=False,
            )
        if "学习对话摘要器" in system:
            return (
                "学生正在使用演示模式学习。当前对话涉及一个知识点，"
                "已经讨论了概念、适用条件和常见易错点；尚未出现真实模型生成的长期摘要。"
            )
        if "图片检索规划器" in system:
            return json.dumps(
                {
                    "needs_images": True,
                    "image_queries": [user_text[:100]] if user_text else ["科学示意图"],
                    "chemistry_entities": [],
                    "reason": "本地演示模式",
                },
                ensure_ascii=False,
            )
        if "辅导模式" in system or "当前提示" in system:
            return (
                "先说第一步就好：你能从题目里找出哪些已知量和未知量？"
                "不用急着算最终结果，我会根据你的这一步继续提示。"
            )
        return "OK"

    async def complete_vision(
        self,
        prompt: str,
        images: list[tuple[str, bytes]],
        *,
        temperature: float = 0.2,
        max_tokens: int = 1200,
    ) -> str:
        content: list[dict[str, Any]] = [{"type": "text", "text": prompt}]
        for mime, data in images:
            encoded = base64.b64encode(data).decode("ascii")
            content.append(
                {
                    "type": "image_url",
                    "image_url": {"url": f"data:{mime or 'image/png'};base64,{encoded}"},
                }
            )
        payload = {
            "model": self.model,
            "messages": [{"role": "user", "content": content}],
            "stream": False,
            "temperature": temperature,
            "max_tokens": max_tokens,
        }
        timeout = httpx.Timeout(connect=15, read=self.timeout, write=30, pool=15)
        async with httpx.AsyncClient(timeout=timeout) as client:
            response = await client.post(
                _chat_url(self.base_url), headers=self._headers(), json=payload
            )
            if response.status_code >= 400:
                raise LLMError(
                    f"视觉模型返回 {response.status_code}：{_error_text(response)}"
                )
            try:
                data = response.json()
            except ValueError as exc:
                raise LLMError("视觉模型返回了无法解析的响应") from exc
        choices = data.get("choices") or []
        if not choices:
            raise LLMError("视觉模型没有返回 choices")
        message = choices[0].get("message") or {}
        result = message.get("content")
        if isinstance(result, list):
            result = "".join(
                part.get("text", "") for part in result if isinstance(part, dict)
            )
        return str(result or "").strip()

    async def stream(
        self,
        messages: list[dict[str, str]],
        *,
        temperature: float = 0.4,
        max_tokens: int = 4096,
    ) -> AsyncIterator[str]:
        system = "\n".join(
            message.get("content", "")
            for message in messages
            if message.get("role") == "system"
        )
        ids = re.findall(r"ID:\s*([A-Za-z0-9_-]+)", system)
        first, second, third = (ids + ["", "", ""])[:3]
        markers = ""
        if first:
            markers += f"\n\n[[IMG:{first}]]\n\n"
        if second:
            markers += f"\n\n[[IMG:{second}]]\n\n"
        if third:
            markers += f"\n\n[[IMG:{third}]]\n\n"

        text = f"""这是本地演示模式（未配置模型 API Key），用来验证界面、图片检索和会话保存。

## 学习目标
- 用图示把一个知识点拆成“概念 → 直观理解 → 应用”三步。
- 学会在回答中核对图片来源和许可。

## 核心概念
学习时先问三个问题：它是什么？为什么成立？在什么条件下成立？把这三个问题答清楚，比背结论更重要。

{markers}## 一个例子
例如学习一个新的公式时，先写出已知量和未知量，再判断适用的条件，最后代入并检查单位。这个流程适用于数学、物理和化学。

## 易错点
- 只看最终答案，不检查中间步骤。
- 忽略公式的适用条件。
- 不核对图片来源和许可。

## 小结
先确认条件和目标，再选方法、写步骤、查单位。下面会自动生成一份随堂小测。

> 配置模型 API Key 后，这里会变成真正根据你的知识点生成的讲解。
"""
        for index in range(0, len(text), 24):
            await asyncio.sleep(0.01)
            yield text[index : index + 24]


def build_llm(settings: dict[str, Any]) -> LLMClient | MockLLM:
    if settings.get("mock_llm") or os.environ.get("EXAMSAVER_MOCK_LLM", "").lower() in {
        "1",
        "true",
        "yes",
    }:
        return MockLLM()
    api_key = (settings.get("llm_api_key") or "").strip()
    base_url = str(settings.get("llm_base_url") or "")
    if not api_key and not is_local_base_url(base_url):
        raise LLMError("请先在设置中填写模型 API Key。")
    return LLMClient(
        base_url=base_url,
        api_key=api_key,
        model=str(settings.get("llm_model") or "deepseek-chat"),
        timeout=int(settings.get("request_timeout") or 60),
    )
