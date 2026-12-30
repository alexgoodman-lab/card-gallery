"""The admin side: small settings that can be changed from a phone, and what the gallery has been complaining about."""

import collections
import datetime
import json
import os
import re
import sys
import threading
import time

BASE = {"mix": {"en": 65, "jp": 20, "cn": 15}, "abroad": 30, "restocks": "soon", "hidden": [], "releases": {}}
lock, log, began = threading.Lock(), collections.deque(maxlen=60), time.time()
wake = threading.Event()
file, force = "", [False]


class Listener:
    """Everything the gallery prints still goes to docker logs, and the last lines are kept for the admin page."""

    def __init__(self, out):
        self.out, self.part = out, threading.local()

    def write(self, text):
        line = getattr(self.part, "text", "") + text  # print() hands over a line in pieces
        *whole_lines, self.part.text = line.split("\n")
        for l in whole_lines:
            if l.strip() and not l.startswith("Gallery running"):
                log.append({"at": time.time(), "text": re.sub(r"(key=|card-gallery-)\w+", r"\1…", l.strip())[:300]})
        return self.out.write(text)

    def __getattr__(self, name):
        return getattr(self.out, name)


def start(folder):
    global file
    file = os.path.join(folder, "settings.json")
    if not isinstance(sys.stdout, Listener):
        sys.stdout = Listener(sys.stdout)


def read():
    try:
        with open(file, encoding="utf-8") as f:
            return dict(json.loads(json.dumps(BASE)), **json.load(f))
    except FileNotFoundError:
        return json.loads(json.dumps(BASE))


def hidden():
    return {h["id"] for h in read()["hidden"]}


def whole(x, low, high):
    if isinstance(x, bool) or not isinstance(x, (int, float)) or not low <= x <= high:
        raise ValueError("That number doesn't fit.")
    return int(x)


def change(body):
    """Changes only what was sent. Anything odd is refused and nothing is saved."""
    with lock:
        d = read()
        if "mix" in body:
            mix = {k: whole((body["mix"] or {}).get(k), 0, 100) for k in ("en", "jp", "cn")}
            if not sum(mix.values()):
                raise ValueError("At least one language has to stay in.")
            d["mix"] = mix
        if "abroad" in body:
            d["abroad"] = whole(body["abroad"], 0, 100)
        if "restocks" in body:
            if body["restocks"] not in ("soon", "hidden"):
                raise ValueError("Pick one of the two.")
            d["restocks"] = body["restocks"]
        if "hide" in body:
            h = body["hide"]
            d["hidden"] = [x for x in d["hidden"] if x["id"] != h["id"]]
            if h.get("on"):
                if len(d["hidden"]) >= 500:
                    raise ValueError("That's 500 hidden cards already.")
                d["hidden"].insert(0, {k: h.get(k) for k in ("id", "name", "image", "code")})
        if "release" in body:
            r = body["release"]
            name, lang = " ".join(str(r.get("name", "")).split())[:80], r.get("lang")
            if not name or lang not in ("en", "jp", "cn"):
                raise ValueError("Give it a name first.")
            k = lang + ":" + re.sub(r"[^a-z0-9]", "", name.lower())
            if r.get("undo"):
                d["releases"].pop(k, None)
            elif r.get("hide"):
                d["releases"][k] = {"name": name, "lang": lang, "hide": True}
            else:
                try:
                    datetime.date.fromisoformat(str(r.get("date")))
                except ValueError:
                    raise ValueError("Pick a date first.")
                d["releases"][k] = {
                    "name": name,
                    "lang": lang,
                    "date": r["date"],
                    "new": bool(r.get("new")) or bool(d["releases"].get(k, {}).get("new")),
                }
        tmp = "%s.%d.tmp" % (file, threading.get_ident())
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(d, f, ensure_ascii=False)
        os.replace(tmp, file)
        return d


def apply(out, early):
    """Dates set here win over the catalogue's."""
    mine = read()["releases"]
    key = lambda x: x["lang"] + ":" + re.sub(r"[^a-z0-9]", "", x["name"].lower())
    seen = {key(x) for x in out}
    out = [
        dict(x, date=mine[key(x)].get("date", x["date"]), changed=True) if key(x) in mine else x
        for x in out
        if not mine.get(key(x), {}).get("hide")
    ]
    out += [
        {"name": r["name"], "date": r["date"], "lang": r["lang"], "set": "", "changed": True}
        for k, r in mine.items()
        if k not in seen and not r.get("hide") and r.get("new")
    ]
    return [x for x in out if x["date"] >= early]
