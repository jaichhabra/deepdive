"""Model backends. Each has stream(system, text, png) yielding text chunks."""
import base64
import json
import os
import urllib.error
import urllib.request


class Claude:
    def __init__(self, model, key=None):
        import anthropic  # imported here so other providers work without it
        self.model = model
        # With no key given, the SDK finds ANTHROPIC_API_KEY or an `ant auth login` sign-in.
        self.client = anthropic.Anthropic(api_key=key) if key else anthropic.Anthropic()

    def stream(self, system, text, png):
        content = [
            {"type": "image", "source": {"type": "base64", "media_type": "image/png",
                                         "data": base64.b64encode(png).decode()}},
            {"type": "text", "text": text},
        ]
        extra = {}
        if not self.model.startswith("claude-haiku"):
            # A safety refusal is retried on a fallback model by the API.
            extra = {"betas": ["server-side-fallback-2026-07-01"], "fallbacks": "default"}
        with self.client.beta.messages.stream(
            model=self.model, max_tokens=16000, system=system,
            output_config={"effort": "low"},  # screen control wants fast replies
            messages=[{"role": "user", "content": content}], **extra,
        ) as stream:
            yield from stream.text_stream
            reason = stream.get_final_message().stop_reason
        if reason == "refusal":
            raise RuntimeError("Claude declined this request.")
        if reason == "max_tokens":
            raise RuntimeError("The reply was cut off.")


def sse_text(raw_lines):
    """OpenAI-style server-sent events -> text chunks."""
    for raw in raw_lines:
        line = raw.decode("utf-8", "replace").strip()
        if not line.startswith("data:"):
            continue
        data = line[5:].strip()
        if data == "[DONE]":
            return
        event = json.loads(data)
        if "error" in event:
            raise RuntimeError(str(event["error"])[:300])
        for choice in event.get("choices") or []:
            chunk = (choice.get("delta") or {}).get("content")
            if chunk:
                yield chunk


class Compatible:
    """OpenAI, OpenRouter, Gemini, Ollama and other Chat Completions servers."""

    def __init__(self, model, base_url, key=None):
        if not base_url.startswith(("https://", "http://127.0.0.1:", "http://localhost:")):
            raise ValueError("Use https, or http only for a server on this computer.")
        self.model, self.base_url, self.key = model, base_url.rstrip("/"), key

    def stream(self, system, text, png):
        url = "data:image/png;base64," + base64.b64encode(png).decode()
        body = {"model": self.model, "stream": True, "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": [{"type": "text", "text": text},
                                         {"type": "image_url", "image_url": {"url": url}}]}]}
        headers = {"Content-Type": "application/json"}
        if self.key:
            headers["Authorization"] = f"Bearer {self.key}"
        req = urllib.request.Request(self.base_url + "/chat/completions",
                                     json.dumps(body).encode(), headers)
        try:
            with urllib.request.urlopen(req, timeout=90) as res:
                yield from sse_text(res)
        except urllib.error.HTTPError as e:
            raise RuntimeError(f"HTTP {e.code}: {e.read()[:300].decode('utf-8', 'replace')}") from None


class Demo:
    """No key, no network. Shows how each mode behaves."""

    def stream(self, system, text, png):
        yield "say This is the demo. I can see your screen, but I only pretend to understand it.\n"
        if "Mode TEACH" in system:
            if "did that step" in text:
                yield "say Nice work. That was the whole lesson.\ndone\n"
            else:
                yield 'say First, click the spot I am pointing at.\npoint 200 200 "click here"\n'
        elif "Mode DO" in system:
            yield 'click 200 200 "demo spot"\ntype "hello from Deepdive"\n'
        else:
            yield 'point 200 200 "this spot"\n'

# name -> (default model, base URL, key variable)
PROVIDERS = {
    "Demo (no key)": ("", None, None),
    "Claude": ("claude-opus-5-5", None, "ANTHROPIC_API_KEY"),
    "OpenAI": ("", "https://api.openai.com/v1", "OPENAI_API_KEY"),
    "OpenRouter": ("", "https://openrouter.ai/api/v1", "OPENROUTER_API_KEY"),
    "Gemini": ("", "https://generativelanguage.googleapis.com/v1beta/openai", "GEMINI_API_KEY"),
    "Ollama (local)": ("", "http://127.0.0.1:11434/v1", None),
}


def make(provider, model, key):
    default, base_url, env = PROVIDERS[provider]
    if provider.startswith("Demo"):
        return Demo()
    model = model.strip() or default
    if not model:
        raise ValueError(f"Type a model name for {provider}.")
    key = key.strip() or (os.environ.get(env) if env else None)
    if provider == "Claude":
        return Claude(model, key)
    if env and not key:
        raise ValueError(f"Paste a key, or set {env}.")
    return Compatible(model, base_url, key)
