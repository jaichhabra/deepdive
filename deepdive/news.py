"""Whether a newer Deepdive is out. Reads one small file on the website and compares here; it installs nothing."""
import json
import re
import urllib.request

from . import __version__

SITE = "https://getdeepy.netlify.app/"
DAY = 24 * 60 * 60


def numbers(version):
    return [int(n) for n in version.split(".")]


def newest():
    """The version on the website. Raises when it can't be read, or is anything but three numbers."""
    req = urllib.request.Request(SITE + "version.json", headers={"User-Agent": "Deepdive"})
    with urllib.request.urlopen(req, timeout=10) as res:
        found = json.loads(res.read(1000))["version"]
    if not re.fullmatch(r"[0-9]{1,4}(\.[0-9]{1,4}){2}", found):
        raise ValueError("not a version number")
    return found


def newer(than=__version__):
    """The version on the website when it is newer than this one, otherwise "". Quiet about a failure: being offline
    is no error, and a line in the log would push out the runs that had one."""
    try:
        found = newest()
        return found if numbers(found) > numbers(than) else ""
    except Exception:
        return ""
