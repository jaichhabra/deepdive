"""Past questions and answers, kept in one file on this computer. Pictures are never kept."""
import json
import os
import time

LIMIT = 200


def keep(path, text):
    """Write a small file so that a crash or a full disk midway leaves the old one whole, never an empty one."""
    path.parent.mkdir(parents=True, exist_ok=True)
    part = path.with_name(path.name + ".part")
    part.write_text(text, encoding="utf-8")
    os.replace(part, path)


class History:
    def __init__(self, path):
        self.path, self.items = path, []
        try:
            for i in json.loads(path.read_text(encoding="utf-8")):
                self.items.append({"at": int(i["at"]), "mode": str(i["mode"]), "q": str(i["q"]), "a": str(i["a"])})
        except (OSError, ValueError, TypeError, KeyError):
            pass

    def save(self):
        keep(self.path, json.dumps(self.items))

    def add(self, mode, question, answer):
        if answer:
            self.items = (self.items + [{"at": int(time.time()), "mode": mode, "q": question, "a": answer}])[-LIMIT:]
            self.save()

    def remove(self, at, question):
        self.items = [i for i in self.items if (i["at"], i["q"]) != (at, question)]
        self.save()

    def clear(self):
        self.items = []
        self.path.unlink(missing_ok=True)
