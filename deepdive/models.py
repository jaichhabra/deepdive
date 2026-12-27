"""Model backends. Each has stream(system, text, png) yielding text chunks."""
import base64
import http.client
import json
import os
import re
import socket
import ssl
import sys
import time
import types
import urllib.error
import urllib.request


class ProviderError(RuntimeError):
    def __init__(self, code, text):
        super().__init__(f"HTTP {code}: {text}")
        self.status_code = code


def send(req, timeout, go=None):
    """Open a request to a model. One that is busy for a moment is asked twice more before anyone hears about it."""
    for wait in (1, 2.5, None):
        try:
            return (go or urllib.request.urlopen)(req, timeout=timeout)
        except urllib.error.HTTPError as e:
            why = f"HTTP {e.code}"
            if e.code == 429:  # a used-up limit needs a minute or more, unless the server says it is only seconds
                asked = str((e.headers or {}).get("Retry-After") or "")
                wait = max(wait, int(asked)) if wait and asked.isdigit() and int(asked) <= 5 else None
            elif e.code not in (500, 502, 503, 504, 529):
                wait = None
            if wait is None:
                raise ProviderError(e.code, e.read()[:300].decode("utf-8", "replace")) from None
            e.close()
        except (urllib.error.URLError, ConnectionError) as e:
            why = getattr(e, "reason", e)
            if wait is None or not isinstance(why, (ConnectionResetError, ConnectionAbortedError)):
                raise
        if sys.stderr:
            print(f"{req.host}: {why}; asking again in {wait} s", file=sys.stderr)
        time.sleep(wait)


def untrusted(error):
    """Whether a connection failed because its certificate could not be checked, however deep that is buried."""
    for _ in range(6):
        if error is None or isinstance(error, ssl.SSLCertVerificationError):
            break
        reason = getattr(error, "reason", None)
        error = reason if isinstance(reason, BaseException) else error.__cause__ or error.__context__
    return error is not None


def explain(error, provider):
    """What went wrong, and what to do about it, in plain words."""
    code = getattr(error, "status_code", None)
    name = provider.split(" (")[0]
    if code in (401, 403) or (code == 400 and "api key" in str(error).lower()):  # Gemini calls a wrong key a bad request
        return f"{name} didn't accept the key. Check it in Settings, or paste a new one."
    if code == 402:
        return f"The {name} account is out of credit. Add some on their website, then try again."
    if code == 404:
        return f"{name} doesn't know that model. Choose another in Settings."
    if code == 429:
        return f"{name} says this key has reached its limit. Wait a minute, or check the credit on your account."
    if code and code >= 500:
        return f"{name} is having trouble right now. Try again in a minute."
    if isinstance(error, (urllib.error.URLError, ConnectionError, TimeoutError, ssl.SSLError, socket.gaierror)) or (
            type(error).__name__ in ("APIConnectionError", "APITimeoutError")):
        if sys.stderr:  # the window says it in plain words; the log keeps what really happened
            print(f"{name}: {type(error).__name__}: {error} {error.__cause__ or ''}".strip(), file=sys.stderr)
        if untrusted(error):
            return (f"This computer didn't trust the connection to {name}. A VPN, an antivirus or a work network may be "
                    "in between, or the date and time may be wrong. This isn't about your key.")
        if name == "Ollama" and isinstance(error, TimeoutError):  # connected, but no answer
            return "The model on this computer took more than half an hour, so I stopped. Try a smaller one in Settings."
        if name == "Ollama":
            return "Ollama isn't answering. Start it on this computer, then try again."
        return f"{name} can't be reached. Check your internet connection, then try again."
    if "credit balance" in str(error).lower():
        return f"The {name} account is out of credit. Add some on their website, then try again."
    if "authentication" in str(error).lower() and "api_key" in str(error).lower():
        return f"Add your {name} key in Settings first."
    return str(error)


FALLBACK = ("claude-fable-5-2", "claude-fable-5-1", "claude-opus-5-5", "claude-opus-5", "claude-sonnet-5-5")
NO_EFFORT = re.compile(r"claude-(haiku-4|sonnet-4-5|sonnet-4-2|opus-4-[01]|3)")  # these refuse the setting


def claude_library():
    """Claude's library, imported only when it is used, so other providers work without it. It loads an unsigned file,
    jiter, to read half-finished tool calls. Deepdive makes none, so where Windows' Smart App Control blocks that file
    Python's own reader stands in for it."""
    try:
        import jiter  # noqa: F401
    except ImportError:
        reader = types.ModuleType("jiter")
        reader.from_json = lambda data, **options: json.loads(data)
        sys.modules["jiter"] = reader
    import anthropic
    return anthropic


class Claude:
    def __init__(self, model, key=None):
        anthropic = claude_library()
        self.model = model
        # With no key given, the SDK finds ANTHROPIC_API_KEY or an `ant auth login` sign-in.
        self.client = anthropic.Anthropic(api_key=key) if key else anthropic.Anthropic()

    def stream(self, system, text, png):
        content = [
            {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg",
                                         "data": base64.b64encode(png).decode()}},
            {"type": "text", "text": text},
        ]
        extra = {}
        if self.model in FALLBACK:  # a safety refusal is retried on another model by the API
            extra = {"betas": ["server-side-fallback-2026-07-01"], "fallbacks": "default"}
        if not NO_EFFORT.match(self.model):
            extra["output_config"] = {"effort": "low"}  # screen control wants fast replies
        with self.client.beta.messages.stream(
            model=self.model, max_tokens=16000, system=system,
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
        # On this computer it may take minutes until the first word. Elsewhere that long a silence is a lost connection.
        self.here = base_url.startswith("http:")
        self.socket, self.over = None, False

    def _open(self, req, timeout):
        """To a server on this computer, never through a proxy, and so that hang_up can end it."""
        if self.over:
            raise InterruptedError("Stopped.")
        model = self

        class Line(http.client.HTTPConnection):
            def connect(self):
                super().connect()
                model.socket = self.sock

        class Handler(urllib.request.HTTPHandler):
            def http_open(self, req):
                return self.do_open(Line, req)
        return urllib.request.build_opener(urllib.request.ProxyHandler({}), Handler).open(req, timeout=timeout)

    def hang_up(self):
        """Stop was pressed, or the rest isn't needed: a model on this computer must not go on working for nothing."""
        self.over = True
        if self.socket:
            try:
                self.socket.shutdown(socket.SHUT_RDWR)
            except OSError:  # it had ended
                pass
            self.socket = None

    def stream(self, system, text, png):
        url = "data:image/jpeg;base64," + base64.b64encode(png).decode()
        body = {"model": self.model, "stream": True, "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": [{"type": "text", "text": text},
                                         {"type": "image_url", "image_url": {"url": url}}]}]}
        headers = {"Content-Type": "application/json"}
        if self.key:
            headers["Authorization"] = f"Bearer {self.key}"
        self.over = False

        def ask():
            req = urllib.request.Request(self.base_url + "/chat/completions", json.dumps(body).encode(), headers)
            return send(req, 1800, self._open) if self.here else send(req, 90)
        if self.here:
            body["reasoning_effort"] = "none"  # screen control wants fast replies, and a small computer thinks for minutes
        try:
            res = ask()
        except ProviderError as e:
            if e.status_code != 400 or not body.pop("reasoning_effort", None):
                raise
            res = ask()  # an older Ollama that doesn't know the setting
        with res:
            yield from sse_text(res)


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


NOT_CHAT = re.compile(r"embed|whisper|tts|audio|realtime|transcribe|image|dall|moderation|sora|veo|imagen|aqa|"
                      r"babbage|davinci|search|guard", re.I)


def available(provider, key):
    """Names of the models a key can use, asked from the provider."""
    _, base_url, env = PROVIDERS[provider]
    if provider.startswith("Demo"):
        return []
    key = (key or "").strip() or (os.environ.get(env) if env else None)
    if provider == "Claude":
        return [m.id for m in Claude("", key).client.models.list(limit=100).data]
    if env and not key and provider != "OpenRouter":  # its list is public
        raise ValueError("Paste your key first, then choose a model.")
    req = urllib.request.Request(base_url + "/models", headers={"Authorization": f"Bearer {key}"} if key else {})
    with send(req, 20) as res:
        found = json.load(res).get("data") or []
    names = []
    for m in found:
        sees = (m.get("architecture") or {}).get("input_modalities")
        if sees is not None and "image" not in sees:  # it has to see the screen
            continue
        name = str(m.get("id", "")).removeprefix("models/")
        if name and (sees is not None or not NOT_CHAT.search(name)):
            names.append(name)
    return sorted(set(names))
