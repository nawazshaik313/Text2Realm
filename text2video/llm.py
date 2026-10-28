"""LLM client: Ollama (local, default), any OpenAI-compatible server (LM Studio, llama.cpp), or the Claude API.

Handles the quirks of small local models:
  * deepseek-r1 / qwen3 print <think> ... </think> reasoning -> stripped
  * JSON wrapped in ```json fences or prose -> extracted
  * trailing commas / smart quotes -> repaired
  * invalid output -> retried with the error message fed back to the model
"""
import json
import os
import re
import time
import requests

CLAUDE_URL = os.environ.get("T2V_CLAUDE_URL", "https://api.anthropic.com/v1/messages")


class LLMError(RuntimeError):
    pass


def extract_json(text):
    if text is None:
        raise ValueError("empty response")
    s = re.sub(r"<think>.*?</think>", "", text, flags=re.S | re.I)
    if "</think>" in s:
        s = s.split("</think>")[-1]
    s = s.replace("```json", "```")
    if "```" in s:
        parts = s.split("```")
        if len(parts) >= 3:
            s = max(parts[1::2], key=len)
    s = s.replace("“", '"').replace("”", '"').replace("‘", "'").replace("’", "'")
    a, b = s.find("{"), s.rfind("}")
    if a == -1 or b == -1 or b < a:
        raise ValueError("no JSON object found in model output")
    s = s[a:b + 1]
    try:
        return json.loads(s)
    except json.JSONDecodeError:
        s2 = re.sub(r",\s*([}\]])", r"\1", s)              # trailing commas
        s2 = re.sub(r"(?<=[{,])\s*([A-Za-z_][A-Za-z0-9_]*)\s*:", r'"\1":', s2)  # unquoted keys
        s2 = re.sub(r"//[^\n]*", "", s2)                     # // comments
        return json.loads(s2)


class LLM:
    def __init__(self, model="qwen3:8b", host="http://localhost:11434", provider="ollama",
                 temperature=0.5, timeout=900, num_ctx=8192, log=print):
        self.model, self.host, self.provider = model, host.rstrip("/"), provider
        self.temperature, self.timeout, self.num_ctx = temperature, timeout, num_ctx
        self.log = log
        self._think_supported = True
        self.usage = [0, 0]  # input, output tokens (Claude API only)
        self.tokens = [0, 0]  # input, output tokens for every provider (Ollama reports them too)
        self.last_attempts = 0  # attempts used by the last chat_json call

    # ------------------------------------------------------------------
    def check(self):
        """Fail early with a helpful message if the server or model is missing."""
        if self.provider == "claude":
            if not os.environ.get("ANTHROPIC_API_KEY"):
                raise LLMError("ANTHROPIC_API_KEY is not set. Create a key at https://console.anthropic.com and run:\n"
                               "  export ANTHROPIC_API_KEY=sk-ant-...")
            return
        if self.provider != "ollama":
            return
        try:
            r = requests.get(f"{self.host}/api/tags", timeout=10)
            r.raise_for_status()
        except Exception as e:
            raise LLMError(f"Cannot reach Ollama at {self.host}. Start it with `ollama serve` (or open the Ollama app). ({e})")
        names = [m.get("name", "") for m in r.json().get("models", [])]
        base = self.model.split(":")[0]
        if self.model not in names and not any(n.split(":")[0] == base and (":" not in self.model) for n in names):
            raise LLMError(f"Model '{self.model}' is not installed. Run: ollama pull {self.model}\nInstalled: {', '.join(names) or 'none'}")

    def _chat_claude(self, messages):
        system = "\n".join(m["content"] for m in messages if m["role"] == "system")
        system += "\nRespond with only the JSON object. No markdown fences, no commentary."
        msgs = [{"role": m["role"], "content": m["content"]} for m in messages if m["role"] != "system"]
        body = {"model": self.model, "max_tokens": 4096, "system": system, "messages": msgs,
                "temperature": self.temperature}
        headers = {"x-api-key": os.environ.get("ANTHROPIC_API_KEY", ""), "anthropic-version": "2023-06-01",
                   "content-type": "application/json"}
        for attempt in range(4):
            r = requests.post(CLAUDE_URL, json=body, headers=headers, timeout=self.timeout)
            if r.status_code in (429, 500, 502, 503, 529) and attempt < 3:  # rate limit / overloaded -> back off
                time.sleep(2 ** attempt * 2)
                continue
            if r.status_code >= 400:
                raise LLMError(f"Claude API error {r.status_code}: {r.text[:300]}")
            data = r.json()
            u = data.get("usage", {})
            self.usage[0] += u.get("input_tokens", 0)
            self.usage[1] += u.get("output_tokens", 0)
            self.tokens[0] += u.get("input_tokens", 0)
            self.tokens[1] += u.get("output_tokens", 0)
            return "".join(b.get("text", "") for b in data.get("content", []) if b.get("type") == "text")
        raise LLMError("Claude API kept returning errors")

    def _chat(self, messages, json_mode=True):
        if self.provider == "claude":
            return self._chat_claude(messages)
        if self.provider == "ollama":
            body = {"model": self.model, "messages": messages, "stream": False,
                    "options": {"temperature": self.temperature, "num_ctx": self.num_ctx}}
            if json_mode:
                body["format"] = "json"
            if self._think_supported:
                body["think"] = False  # qwen3 / deepseek-r1: skip long reasoning, answer directly
            r = requests.post(f"{self.host}/api/chat", json=body, timeout=self.timeout)
            if r.status_code == 400 and "think" in r.text.lower() and self._think_supported:
                self._think_supported = False
                return self._chat(messages, json_mode)
            if r.status_code >= 400:
                raise LLMError(f"Ollama error {r.status_code}: {r.text[:300]}")
            data = r.json()
            self.tokens[0] += data.get("prompt_eval_count", 0) or 0
            self.tokens[1] += data.get("eval_count", 0) or 0
            return data.get("message", {}).get("content", "")
        # OpenAI-compatible (LM Studio, llama.cpp server, vLLM ...)
        body = {"model": self.model, "messages": messages, "temperature": self.temperature}
        if json_mode:
            body["response_format"] = {"type": "json_object"}
        r = requests.post(f"{self.host}/v1/chat/completions", json=body, timeout=self.timeout)
        if r.status_code >= 400 and json_mode:
            body.pop("response_format", None)
            r = requests.post(f"{self.host}/v1/chat/completions", json=body, timeout=self.timeout)
        if r.status_code >= 400:
            raise LLMError(f"LLM server error {r.status_code}: {r.text[:300]}")
        data = r.json()
        u = data.get("usage") or {}
        self.tokens[0] += u.get("prompt_tokens", 0) or 0
        self.tokens[1] += u.get("completion_tokens", 0) or 0
        return data["choices"][0]["message"]["content"]

    def chat_json(self, system, user, validate=None, retries=3, label="llm"):
        """Ask for JSON; `validate(obj)` may raise ValueError -> retried with feedback."""
        messages = [{"role": "system", "content": system}, {"role": "user", "content": user}]
        last_err = None
        for attempt in range(retries + 1):
            self.last_attempts = attempt + 1
            t0 = time.time()
            raw = self._chat(messages)
            try:
                obj = extract_json(raw)
                result = validate(obj) if validate else obj
                self.log(f"  [{label}] ok in {time.time() - t0:.1f}s" + (f" (after {attempt} retr{'y' if attempt == 1 else 'ies'})" if attempt else ""))
                return result
            except (ValueError, KeyError, TypeError) as e:
                last_err = e
                self.log(f"  [{label}] attempt {attempt + 1} invalid: {e}")
                messages += [{"role": "assistant", "content": (raw or "")[:4000]},
                             {"role": "user", "content": f"That output was invalid: {e}. Reply again with ONLY the corrected JSON object, following the format exactly."}]
        raise LLMError(f"{label}: model did not return valid JSON after {retries + 1} attempts ({last_err})")
