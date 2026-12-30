"""Model backends. Each has stream(system, text, png) yielding text chunks."""
import base64
import http.client
import io
import json
import os
import re
import socket
import ssl
import sys
import time
import threading
import types
import urllib.error
import urllib.parse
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
        return f"{name} says this key has reached its limit. Wait a minute, or check the credit on your account.{lighter(name)}"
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
        if isinstance(error, TimeoutError) and "read" in str(error):  # connected and asked, and then nothing came
            return f"{name} is too busy to answer right now. Try again in a minute.{lighter(name)}"
        return f"{name} can't be reached. Check your internet connection, then try again."
    if "credit balance" in str(error).lower():
        return f"The {name} account is out of credit. Add some on their website, then try again."
    if "authentication" in str(error).lower() and "api_key" in str(error).lower():
        return f"Add your {name} key in Settings first."
    if not code and re.match(r"\(-?\d|\[(WinError|Errno) ", str(error)):  # a number tells a person nothing
        if sys.stderr:
            print(f"{type(error).__name__}: {error}", file=sys.stderr)
        return "Something on this computer didn't answer, so I stopped there. Please ask me again."
    if code and (said := re.search(r'"message":\s*"((?:[^"\\]|\\.)*)', str(error))):  # not the whole reply, brackets and all
        return f"{name} refused: {said[1]} Another model may work: choose one in Settings."
    return str(error)


def lighter(name):
    """A free Gemini key gets quick answers from the light model when the big ones are full or not included."""
    return f" Or choose {GEMINI} in Settings: it's quicker, and free keys can use it." if name == "Gemini" else ""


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

    def ready(self):
        """Its library is loaded and its connection kept by the client itself."""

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


# Models that think at length before each reply unless they are told not to. For the rest, "low" would mean more of it.
THINKS = re.compile(r"(^|/)(gemini-(?!.*lite)|gpt-[5-9](?!\.[1-4]\b)|o\d)")


class Kept:
    """One connection to a server, kept open between the steps of a task. A new one for every step costs a tenth of a
    second nearby and far more on a slow line, each time."""
    IDLE = 40  # seconds; many servers close a quiet connection after a minute

    def __init__(self, url):
        self.parts, self.line, self.used, self.lock = urllib.parse.urlsplit(url), None, 0.0, threading.Lock()

    def ready(self):
        """Connect ahead of time, or again when the last use is long ago."""
        with self.lock:
            if self.line and time.monotonic() - self.used > self.IDLE:
                self.drop(self.line)
            if not self.line:
                kind = http.client.HTTPSConnection if self.parts.scheme == "https" else http.client.HTTPConnection
                line = kind(self.parts.netloc, timeout=90)
                line.connect()
                self.line, self.used = line, time.monotonic()
            return self.line

    def drop(self, line):
        if line is self.line:
            self.line = None
        if line:
            line.close()

    def open(self, req, timeout, using=lambda line: None):
        """Like urllib's urlopen, errors included. using(line) hears which connection it is, and may raise. The caller
        calls done() once the reply was read, or drop()."""
        for again in (False, True):
            line, old = None, self.line
            try:
                line = self.ready()
            except OSError as e:
                raise urllib.error.URLError(e) from e
            try:
                using(line)
                line.sock.settimeout(timeout)
                line.request(req.get_method(), req.selector, req.data, dict(req.header_items()))
                reply = line.getresponse()
                break
            except InterruptedError:
                raise
            except (OSError, AttributeError, http.client.HTTPException) as e:
                self.drop(line)
                if line is old and not again and not isinstance(e, TimeoutError):
                    continue  # the server had closed it while nobody used it
                if isinstance(e, AttributeError):  # hung up from another thread
                    raise ConnectionAbortedError("Stopped.") from None
                raise
        reply.line = line
        if reply.status >= 300:
            why = reply.read(5000)
            self.done(reply)
            raise urllib.error.HTTPError(req.full_url, reply.status, reply.reason, reply.headers, io.BytesIO(why))
        return reply

    def done(self, reply):
        """The reply was read to its last word: keep the connection, unless the server goes on about something."""
        try:
            if not reply.isclosed():
                reply.line.sock.settimeout(1)
                reply.read()
        except (OSError, AttributeError, http.client.HTTPException):
            pass
        self.used = time.monotonic()
        if not reply.isclosed():
            self.drop(reply.line)


class Compatible:
    """OpenAI, OpenRouter, Gemini, Ollama and other Chat Completions servers."""

    def __init__(self, model, base_url, key=None):
        if not base_url.startswith(("https://", "http://127.0.0.1:", "http://localhost:")):
            raise ValueError("Use https, or http only for a server on this computer.")
        self.model, self.base_url, self.key = model, base_url.rstrip("/"), key
        self.grid = 1000 if "googleapis.com" in base_url or re.search(r"gemini|gemma", model, re.I) else 0  # see core.to_pixels
        # On this computer it may take minutes until the first word. Elsewhere that long a silence is a lost connection.
        self.here = base_url.startswith("http:")
        self.socket, self.turn = None, None  # what hang_up ends: the connection in use, and which request it is
        self.quick = {}  # asks for a quick reply; emptied when the server doesn't know the setting
        if self.here:
            self.quick = {"reasoning_effort": "none"}  # a small computer thinks for minutes
        elif THINKS.search(model):  # screen control wants fast replies: Gemini and GPT think at length for every click
            self.quick = {"reasoning": {"effort": "low"}} if "openrouter" in base_url else {"reasoning_effort": "low"}
        host = urllib.parse.urlsplit(base_url).hostname or ""
        # behind a proxy Python's own way knows what to do
        self.kept = None if self.here or (urllib.request.getproxies().get("https") and not urllib.request.proxy_bypass(host)
                                          ) else Kept(self.base_url)

    def ready(self):
        """Called as a request begins, while the picture is taken: the connection is open when that is done."""
        if self.kept:
            try:
                self.kept.ready()
            except (OSError, http.client.HTTPException):  # the request itself will say it
                pass

    def _open(self, req, timeout, turn):
        """So that hang_up can end it: on the kept connection, or to a server on this computer, never through a proxy."""
        def using(line):
            if self.turn is not turn:
                raise InterruptedError("Stopped.")
            self.socket = line.sock
        if self.kept:
            return self.kept.open(req, timeout, using)
        if self.turn is not turn:
            raise InterruptedError("Stopped.")

        class Line(http.client.HTTPConnection):
            def connect(self):
                super().connect()
                using(self)

        class Handler(urllib.request.HTTPHandler):
            def http_open(self, req):
                return self.do_open(Line, req)
        return urllib.request.build_opener(urllib.request.ProxyHandler({}), Handler).open(req, timeout=timeout)

    def hang_up(self):
        """Stop was pressed, or the rest isn't needed: a model on this computer must not go on working for nothing."""
        self.turn = None
        if self.socket:
            if self.kept:  # the stopped request closes it in its own time; the next one must not be using it by then
                self.kept.line = None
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
        turn = self.turn = object()

        def ask():
            req = urllib.request.Request(self.base_url + "/chat/completions", json.dumps({**body, **self.quick}).encode(), headers)
            go = lambda req, timeout: self._open(req, timeout, turn)
            return send(req, 1800 if self.here else 90, go if self.here or self.kept else None)
        try:
            res = ask()
        except ProviderError as e:
            if e.status_code != 400 or not self.quick or "key" in str(e).lower():
                raise
            self.quick = {}  # an older Ollama, or a model that doesn't know the setting
            res = ask()
        ended = False
        with res:
            try:
                yield from sse_text(res)
                ended = True
            finally:
                if self.turn is turn:
                    self.socket = None
                if self.kept:
                    self.kept.done(res) if ended else self.kept.drop(res.line)


class Demo:
    """No key, no network. Shows how each mode behaves."""

    def ready(self):
        pass

    def stream(self, system, text, png):
        yield ("say This is the demo, so I only pretend. For real answers, open Settings, choose a model and add its key. "
               "Google gives free ones for Gemini.\n")
        if "Mode TEACH" in system:
            if "did that step" in text:
                yield "say Nice work. That was the whole lesson.\ndone\n"
            else:
                yield 'say First, click the spot I am pointing at.\npoint 200 200 "click here"\n'
        elif "Mode DO" in system:  # nothing is clicked or typed, also when it may act for real
            yield 'point 200 200 "I would click here"\ndone\n'
        else:
            yield 'point 200 200 "this spot"\n'

GEMINI = "gemini-flash-lite-latest"  # answers in 2 s, where the larger ones kept free keys waiting for over a minute

# name -> (default model, base URL, key variable)
PROVIDERS = {
    "Demo (no key)": ("", None, None),
    "Claude": ("claude-opus-5-5", None, "ANTHROPIC_API_KEY"),
    "OpenAI": ("", "https://api.openai.com/v1", "OPENAI_API_KEY"),
    "OpenRouter": ("", "https://openrouter.ai/api/v1", "OPENROUTER_API_KEY"),
    "Gemini": (GEMINI, "https://generativelanguage.googleapis.com/v1beta/openai", "GEMINI_API_KEY"),
    "Ollama (local)": ("", "http://127.0.0.1:11434/v1", None),
}


def make(provider, model, key):
    default, base_url, env = PROVIDERS[provider]
    if provider.startswith("Demo"):
        return Demo()
    model = model.strip() or default
    if not model:
        raise ValueError(f"Choose a model for {provider} in Settings first.")
    key = key.strip() or (os.environ.get(env) if env else None)
    if provider == "Claude":
        return Claude(model, key)
    if env and not key:
        raise ValueError(f"Paste your {provider} key in Settings first." + (
            " Google gives free ones at aistudio.google.com/apikey." if provider == "Gemini" else ""))
    return Compatible(model, base_url, key)


NOT_CHAT = re.compile(r"embed|whisper|tts|audio|realtime|transcribe|image|dall|moderation|sora|veo|imagen|aqa|"
                      r"babbage|davinci|search|guard|\blive\b|lyria|genie|banana|translate|streaming|\bomni\b|antigravity|"
                      r"computer-use|decision|research", re.I)


def usable(provider, model):
    """The model to ask. One that only takes calls, makes music or draws refuses every request: the usual one instead."""
    default = PROVIDERS[provider][0]
    return default if default and NOT_CHAT.search(model) else model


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
