"""端点探针：确认 /models、思考开关、延迟与 token 形态。

用法:
    $env:LLM_BASE_URL=...; $env:LLM_API_KEY=...; $env:LLM_MODEL=...
    python tools/probe_endpoint.py

只用标准库；不打印完整密钥。
"""
import json
import os
import time
import urllib.error
import urllib.request

BASE = os.environ["LLM_BASE_URL"].rstrip("/")
KEY = os.environ["LLM_API_KEY"]
MODEL = os.environ["LLM_MODEL"]
H = {"Authorization": f"Bearer {KEY}", "Content-Type": "application/json"}


def post(path, payload, timeout=120):
    req = urllib.request.Request(
        f"{BASE}{path}",
        data=json.dumps(payload).encode("utf-8"),
        headers=H,
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.status, json.loads(r.read().decode("utf-8"))


def get(path, timeout=30):
    req = urllib.request.Request(f"{BASE}{path}", headers=H, method="GET")
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.status, json.loads(r.read().decode("utf-8"))


def main():
    print(f"base={BASE}  model={MODEL}  key={KEY[:8]}…")

    try:
        st, j = get("/models")
        ids = [m.get("id") for m in j.get("data", [])]
        print(f"models HTTP {st}:", ids[:30])
    except urllib.error.HTTPError as e:
        print("models HTTP", e.code, e.read().decode("utf-8", "replace")[:200])
    except Exception as e:
        print("models 请求失败:", type(e).__name__, str(e)[:200])

    body = {
        "model": MODEL,
        "messages": [{"role": "user", "content": "用一句话说明什么是记忆。"}],
        "max_tokens": 128,
    }
    for label, extra in (("default", {}), ("no_think", {"enable_thinking": False})):
        b = dict(body, **extra)
        t0 = time.time()
        try:
            st, j = post("/chat/completions", b)
        except urllib.error.HTTPError as e:
            print(f"[{label}] HTTP {e.code} {e.read().decode('utf-8', 'replace')[:300]}")
            continue
        except Exception as e:
            print(f"[{label}] 异常 {type(e).__name__}: {str(e)[:200]}")
            continue
        dt = time.time() - t0
        msg = j["choices"][0]["message"]
        u = j.get("usage", {}) or {}
        print(
            f"[{label}] {dt*1000:.0f} ms | prompt={u.get('prompt_tokens')} "
            f"completion={u.get('completion_tokens')} | "
            f"reasoning={'有' if msg.get('reasoning_content') else '无'} | "
            f"content={len(msg.get('content') or '')} 字"
        )
        print("   ->", (msg.get("content") or "")[:80].replace("\n", " "))


if __name__ == "__main__":
    main()
