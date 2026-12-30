"""Buzzes a phone through the free ntfy app, if that's switched on. Nothing is sent until then.

Messages pass through ntfy.sh, so they only ever hold shop and set names, never anyone's cards or notes.
"""

import datetime
import json
import os
import re
import secrets
import threading
import time
import urllib.error
import urllib.request

import track

SERVER = os.environ.get("NTFY", "https://ntfy.sh")
TICK = float(os.environ.get("ALERT_TICK", "60"))
WHAT = ("restock", "release", "gift")
lock = threading.RLock()
file = ""


def start(folder):
    global file
    file = os.path.join(folder, "alerts.json")


def load():
    try:
        with open(file, encoding="utf-8") as f:
            return dict({"only": True}, **json.load(f))
    except FileNotFoundError:
        return {
            "on": False,
            "only": True,
            "topic": "card-gallery-" + secrets.token_hex(8),
            "what": dict.fromkeys(WHAT, True),
            "quiet": True,
            "tz": 420,
            "home": "",
            "told": [],
            "held": [],
            "wait": [],
            "gift": False,
            "day": ["", 0],
            "bad": "",
        }


def save(d):
    tmp = "%s.%d.tmp" % (file, threading.get_ident())
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False)
    os.replace(tmp, file)


def local(d, now=None):
    """The phone says how far it is from UTC, so daylight-saving rules never matter here."""
    return datetime.datetime.fromtimestamp(now or time.time(), datetime.UTC) - datetime.timedelta(minutes=d["tz"])


def quiet(d, now=None):
    return d["quiet"] and not 9 <= local(d, now).hour < 22


def post(d, m):
    body = {"topic": d["topic"], "title": m["title"], "message": m["text"], "tags": [m["tag"]], "priority": 3}
    if m.get("click"):
        body["click"] = m["click"]
    req = urllib.request.Request(
        SERVER, json.dumps(body).encode(), {"Content-Type": "application/json", "User-Agent": "CardGallery/6.0"}
    )
    with urllib.request.urlopen(req, timeout=15) as r:
        r.read(100_000)


def send(title, text, tag, click="", late=2 * 3600):
    """Try now, and again for a while if the service can't be reached. Never more than 40 in a day."""
    with lock:
        d, m = load(), {"title": title, "text": text, "tag": tag, "click": click, "until": time.time() + late}
        today = local(d).date().isoformat()
        d["day"] = [today, d["day"][1] + 1 if d["day"][0] == today else 1]
        if d["day"][1] <= 40:
            d["wait"].append(m)
        save(d)
    flush()


def flush():
    with lock:
        d, left = load(), []
        for m in d["wait"]:
            if time.time() > m["until"]:
                continue
            try:
                post(d, m)
                d["bad"] = ""
            except Exception as e:
                d["bad"] = "The alert service didn't answer (%s)." % (e.code if isinstance(e, urllib.error.HTTPError) else type(e).__name__)
                left.append(m)
        if d["wait"]:
            d["wait"] = left
            save(d)


def say(events):
    """One buzz for a few products, one summary for many."""
    line = lambda e: e["title"]
    if len(events) <= 2:
        for e in events:
            send("Spotted at " + e["shop"], line(e), "shopping_cart", e["url"] or (load()["home"] + "/#news" if load()["home"] else ""))
    else:
        names = list(dict.fromkeys(e["shop"] for e in events))
        more = "\nand %d more" % (len(events) - 4) if len(events) > 4 else ""
        send(
            "%d spotted at %s" % (len(events), " and ".join(names[:2])),
            "\n".join(map(line, events[:4])) + more,
            "shopping_cart",
            (load()["home"] + "/#news") if load()["home"] else "",
        )


def note(text):
    """A few words, straight to the phone."""
    d = load()
    if not d["on"]:
        raise ValueError("Phone alerts aren't turned on yet.")
    try:
        post(d, {"title": "A note for you", "text": text, "tag": "heart", "click": (d["home"] + "/#discover") if d["home"] else ""})
    except Exception as e:
        print("note", type(e).__name__, flush=True)
        raise ValueError("The alert service didn't answer. Try again.")


def restocks(events):
    with lock:
        d = load()
        if not d["on"] or not d["what"]["restock"]:
            return
        if d["only"]:
            events = [e for e in events if track.wants(e["title"])]
        if events and quiet(d):
            d["held"] = (d["held"] + events)[-60:]
            save(d)
            return
    if events:
        say(events)


def gift():
    with lock:
        d = load()
        if not d["on"] or not d["what"]["gift"]:
            return
        if quiet(d):
            d["gift"] = True
            return save(d)
    send("A card was picked for you", "It's waiting in your gallery.", "heart", d["home"], late=12 * 3600)


def tick(coming, now=None):
    """Once a minute: retries, whatever waited for the morning, and sets coming out."""
    flush()
    with lock:
        d = load()
        if not d["on"] or quiet(d, now):
            return
        held, card, today = d["held"], d["gift"], local(d, now).date()
        d["held"], d["gift"], out = [], False, []
        if d["what"]["release"] and local(d, now).hour >= 9 and d.get("asked") != today.isoformat():
            d["asked"] = today.isoformat()  # once a day is enough
            for x in coming():
                left = (datetime.date.fromisoformat(x["date"]) - today).days
                key = "%s|%s|%d" % (x["lang"], x["name"], left)
                if left in (0, 7) and key not in d["told"] and (not d["only"] or track.wants_set(x["name"], x["lang"])):
                    d["told"] = (d["told"] + [key])[-200:]
                    out.append((left, x))
        save(d)
    if held:
        say(held)
    if card:
        gift()
    for left, words in ((0, "Out today"), (7, "One week to go")):
        names = [
            x["name"] + (" (Japanese)" if x["lang"] == "jp" else " (Chinese)" if x["lang"] == "cn" else "") for n, x in out if n == left
        ]
        if names:
            send(words, ", ".join(names), "calendar", (d["home"] + "/#news") if d["home"] else "", late=8 * 3600)


def forever(coming):
    while True:
        time.sleep(TICK)
        try:
            tick(coming)
        except Exception as e:
            print("alerts", repr(e), flush=True)


def view(d=None):
    d = d or load()
    return {k: d[k] for k in ("on", "topic", "what", "only", "quiet", "bad")}


def change(body):
    with lock:
        d = load()
        if not os.path.exists(file):
            save(d)  # so the private name stays the same from the first look
        if isinstance(body.get("tz"), (int, float)) and -900 <= body["tz"] <= 900:
            d["tz"] = int(body["tz"])
        if re.match(r"^https?://[A-Za-z0-9.-]{1,80}(:\d{1,5})?$", str(body.get("home", ""))):
            d["home"] = body["home"]
        for k in ("on", "quiet", "only"):
            if isinstance(body.get(k), bool):
                d[k] = body[k]
        if body.get("on") is False:
            d["held"], d["wait"], d["gift"] = [], [], False
        for k in WHAT:
            if isinstance((body.get("what") or {}).get(k), bool):
                d["what"][k] = body["what"][k]
        save(d)
        if body.get("test"):
            try:
                post(
                    d,
                    {
                        "title": "Card Gallery",
                        "text": "It works! This is what an alert looks like.",
                        "tag": "sparkles",
                        "click": (d["home"] + "/#alerts") if d["home"] else "",
                    },
                )
            except Exception as e:
                print("alerts test", repr(e), flush=True)
                raise ValueError("The alert service didn't answer. Try again in a minute.")
        return view(d)
