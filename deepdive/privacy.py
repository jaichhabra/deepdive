"""The user's block list: apps and websites Deepdive must not see or touch."""
import re


def terms(text):
    """One entry per line (or comma). A web address also matches by its name: paypal.com -> paypal."""
    out = []
    for raw in re.split(r"[\n,]", str(text)):
        term = re.sub(r"^https?://|^www\.|/.*$|\.(exe|app)$", "", raw.strip().lower())
        if not term:
            continue
        out.append(term)
        if m := re.fullmatch(r"(?:[\w-]+\.)*?([\w-]{4,})\.(?:com|org|net|io|in|co\.in|co\.uk|co|app|ai)", term):
            out.append(m[1])
    return list(dict.fromkeys(out))


def match(text, blocked):
    """The entry that covers this window title or app name, or None."""
    text = str(text).lower()
    squeezed = re.sub(r"[\s_-]+", "", text)  # "HDFC Bank" also covers hdfcbank
    for term in blocked:
        if len(term) < 4:  # short words only as whole words, so "x" is not everywhere
            if re.search(rf"(?<!\w){re.escape(term)}(?!\w)", text):
                return term
        elif term in text or term in squeezed:
            return term
    return None
