"""OpenAI 兼容端点适配器（无状态）。

只做一件事：把已经装配好的 messages 原样发出去，把原始文本原样拿回来。
任何在这里做的"优化"（裁剪、摘要、拼接系统提示）都会破坏跨系统可比性。

密钥只从环境变量读，不落盘、不进日志。
"""
from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request

from .base import Reply


class OpenAIChat:
    id = "openai-chat"
    kind = "chat"

    def __init__(self, base_url: str | None = None, model: str | None = None,
                 api_key: str | None = None, temperature: float = 0.7,
                 max_tokens: int = 400, timeout: int = 240,
                 thinking: str | None = None):
        self.base_url = (base_url or os.environ.get("LLM_BASE_URL")
                         or "https://api.openai.com/v1").rstrip("/")
        self.model = model or os.environ.get("LLM_MODEL") or "gpt-4o-mini"
        self.api_key = api_key or os.environ.get("LLM_API_KEY") or ""
        self.temperature = temperature
        self.max_tokens = max_tokens
        self.timeout = timeout
        # 思考模式必须显式关闭：否则推理 token 会吃满 max_tokens，
        # content 为空，直接触发 G2（空回复）闸门，且不同系统之间不可比。
        # 2026-12-08 实测：deepseek-flash 开思考 1,377 ms / 126 completion tokens，
        # 关思考 487 ms / 16 tokens，content 均非空。此参数进 SYSTEMS.lock。
        self.thinking = thinking if thinking is not None else os.environ.get("LLM_THINKING")
        # 串行节流：默认 0，端点有 RPM 限制时设为 1100ms（约 54 req/min）。
        # 429 会被记成空回复，直接污染 G2，所以宁慢勿快。
        self.min_interval = float(os.environ.get("LLM_MIN_INTERVAL_MS") or 0) / 1000.0
        self._last = 0.0
        self.local = any(h in self.base_url for h in ("127.0.0.1", "localhost"))
        if not self.api_key and not self.local:
            raise RuntimeError("未设置 LLM_API_KEY；本地端点请把 base_url 指向 127.0.0.1")

    def ask(self, messages: list[dict]) -> Reply:
        if self.min_interval > 0:
            wait = self.min_interval - (time.time() - self._last)
            if wait > 0:
                time.sleep(wait)
        self._last = time.time()
        payload = {
            "model": self.model,
            "messages": messages,
            "temperature": self.temperature,
            "top_p": 1.0,
            "max_tokens": self.max_tokens,
        }
        if self.thinking not in (None, ""):
            # 不同厂商关思考的字段不同，写错不会报错、只会静默地继续思考，
            # 然后 content 为空 → 被记成空回复 → 污染 G2。
            # 2026-12-08 实测：
            #   deepseek-flash  → thinking={"type":"disabled"}
            #   qwen4-35b-a3b   → enable_thinking=False（默认 128 tok 全进 reasoning，content 为空）
            style = os.environ.get("LLM_THINK_STYLE", "").strip().lower()
            if not style:
                style = "qwen" if any(k in self.base_url for k in ("qianwen", "dashscope", "aliyun")) else "deepseek"
            on = str(self.thinking) == "1"
            if style == "qwen":
                payload["enable_thinking"] = on
            elif style == "none":
                pass
            else:
                payload["thinking"] = {"type": "enabled" if on else "disabled"}
        req = urllib.request.Request(
            f"{self.base_url}/chat/completions",
            data=json.dumps(payload).encode("utf-8"),
            headers={"Authorization": f"Bearer {self.api_key or 'local'}",
                     "Content-Type": "application/json"},
        )
        t0 = time.time()
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as r:
                d = json.loads(r.read())
            msg = d["choices"][0]["message"]
            text = (msg.get("content") or "").strip()
            # 推理内容不是回答；空就是空，不能当通过处理。
            return Reply(
                text=text,
                finish_reason=d["choices"][0].get("finish_reason", "unknown"),
                latency_ms=int((time.time() - t0) * 1000),
                prompt_tokens=int(d.get("usage", {}).get("prompt_tokens", -1)),
                completion_tokens=int(d.get("usage", {}).get("completion_tokens", -1)),
                model_snapshot=str(d.get("model", "unknown")),
            )
        except urllib.error.HTTPError as e:
            return Reply(text="", finish_reason="error", latency_ms=int((time.time() - t0) * 1000),
                         model_snapshot="unknown", error=f"HTTP {e.code}: {e.read()[:200]!r}")
        except Exception as e:  # noqa: BLE001 - 网络层任何异常都要落到 error 列
            return Reply(text="", finish_reason="error", latency_ms=int((time.time() - t0) * 1000),
                         model_snapshot="unknown", error=f"{type(e).__name__}: {e}")
