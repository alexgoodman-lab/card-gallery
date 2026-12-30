"""Restock alerts, passed on by an Android phone when Discord notifies it.

Nothing here signs in to Discord or visits a store.
"""

import json
import os
import re
import secrets
import threading
import time
import urllib.parse

import stores
from stores import BULK, NOT, SEALED

lock = threading.Lock()
file = ""
tell = lambda events: None  # set to the phone alerts


def start(folder):
    global file
    file = os.path.join(folder, "restocks.json")


def read():
    try:
        with open(file, encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        d = {"key": secrets.token_hex(12), "events": [], "heard": 0, "last": ""}
        save(d)
        return d


def save(d):
    tmp = "%s.%d.tmp" % (file, threading.get_ident())
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False)
    os.replace(tmp, file)


def understand(text):
    """(store name, product, store) from what Discord shows, or None if it isn't a sealed Pokemon product to buy.
    Such as: "#shop-cornercards  @LCS: Corner! Cards Pokemon Delta Reign Booster Box — Pack" """
    text = re.sub(r"[\U0001F000-\U0001FAFF\u2600-\u27BF\uFE0F]", " ", text)
    if re.search(r"not orderable|out of stock|\bOOS\b|sold out", text, re.I):
        return None
    m = re.search(r"@?\s*(?:LCS|Retail(?:er)?)\s*:\s*(.+)", text, re.S)
    if not m:
        return None
    rest = " ".join(m.group(1).split())
    p = re.search(r"\bpok[eé]mon\b", rest, re.I)
    flat = re.sub(r"[^a-z]", "", text.lower())
    known = stores.read()["stores"]
    n = next(
        (
            s
            for s in known
            if re.sub(r"[^a-z]", "", s["name"].lower()) in flat or re.sub(r"[^a-z]", "", s["host"].split(".")[0]) in flat
        ),
        None,
    )
    if n:
        name = n["name"]
        rest = re.sub(r"^\W*" + r"\W+".join(map(re.escape, re.findall(r"\w+", name))) + r"\W*", "", rest, flags=re.I)
    elif p and p.start() > 2:
        name, rest = rest[: p.start()].strip(" ·|-—"), rest[p.start() :]
    else:
        return None
    rest = re.sub(r"^\W*(new in stock|back in stock|restock(ed)?|in stock|now listed)\W+", "", rest, flags=re.I)
    rest = re.split(r"\s+(?:Store|Price|Status)\s+", rest)[0].strip(" ·|-—")[:160]
    size = rest.rsplit("—", 1)[1].strip() if "—" in rest else ""
    if not SEALED.search(rest) or NOT.search(rest) or BULK.search(size) or not size and BULK.search(rest):
        return None
    return name[:60], rest, n


def heard(key, text, now=None):
    """One notification from that phone. Returns None for a wrong key."""
    now = now or time.time()
    with lock:
        d = read()
        if not secrets.compare_digest(str(key), d["key"]):
            return None
        d["heard"], d["last"] = now, " ".join(text.split())[:200]
        got = (
            [x for x in (understand("@LCS:" + part if i else part) for i, part in enumerate(re.split(r"@LCS:", text)) if part.strip()) if x]
            if text.count("@LCS:") > 1
            else [x for x in [understand(text)] if x]
        )
        fresh = []
        for name, title, n in got:
            if any(e["title"] == title and e["shop"] == name and now - e["at"] < 6 * 3600 for e in d["events"] + fresh):
                continue
            words = re.sub(r"\s+—.*$|/.*$", "", title)
            fresh.append(
                {
                    "id": secrets.token_hex(6),
                    "at": now,
                    "shop": name,
                    "title": title,
                    "host": n["host"] if n else "",
                    "words": words,
                    "url": "https://" + n["host"] + "/search?q=" + urllib.parse.quote(words) if n else "",
                }
            )
        d["events"] = (fresh + [e for e in d["events"] if now - e["at"] < 14 * 86400])[:200]
        save(d)
    if fresh:
        tell(fresh)
    return {"ok": True, "found": [e["title"] for e in fresh]}


def view():
    d = read()
    return {"restocks": d["events"][:60], "connected": bool(d["heard"]), "stores": stores.everyone()}


def details(eid):
    """The photo and price of something Discord spotted, looked up when they open the page."""
    e = next((e for e in read()["events"] if e["id"] == eid), None)
    if not e or not e.get("host"):
        raise KeyError(eid)
    want = set(re.findall(r"[a-z0-9]+", re.sub(r"pok[eé]mon", "", e["words"].lower())))
    best, score = None, 0
    for x in stores.look(e["host"], e["words"])["items"]:
        have = set(re.findall(r"[a-z0-9]+", re.sub(r"pok[eé]mon", "", x["title"].lower())))
        n = len(want & have) / max(1, len(want | have))
        if n > score:
            best, score = x, n
    return best if score >= 0.6 else {}


def setup():
    d = read()
    return {"key": d["key"], "heard": d["heard"], "last": d["last"], "found": len(d["events"])}
