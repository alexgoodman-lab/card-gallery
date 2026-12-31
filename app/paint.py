"""Paint this: their paintings, sizes and own pictures, and the link to the edge finder.

Everything they save is in paint.json:

    sizes   things they paint on:  [{id, name, w, h}]  in millimetres
    works   their paintings, by id:  {id: {card, state, tile, at, done, name, photo}}
                state   what's on the desk (see paint-work.js)
                tile    a small line drawing for the list
                name    only if they renamed it
                photo   only if they added a picture of the finished piece
    gone    paintings they removed, kept for a month so Undo always works

A painting's id is its card's id. A second version of the same card adds "~2", a third "~3". Their own pictures get an
id starting "my_", and the pictures themselves are in the paintpics folder.

The printed pages are made in paint_pages.py.
"""

import base64
import binascii
import hashlib
import json
import math
import os
import re
import secrets
import struct
import threading
import time
import urllib.error
import urllib.request

HELPER = os.environ.get("HELPER", "http://helper:8091")
DAY = 86400
KEEP_REMOVED = 30 * DAY
MOST_PAINTINGS = 500
MOST_PICTURES = 600
MOST_SIZES = 20
MOST_DRAWING = 900_000  # characters of saved state for one painting

PAINTING_ID = re.compile(r"^[A-Za-z0-9._!? %-]{1,60}(~[0-9]{1,3})?$")
OWN_ID = re.compile(r"^my_[a-f0-9]{16}$")
TILE = re.compile(r"^[0-9]+ [0-9]+\|[ML0-9 .-]*(\|[ML0-9 .-]*)?$")

lock = threading.Lock()  # hold it from reading paint.json to writing it back
file = pictures = ""  # set by start()


def start(folder):
    """Call once, before anything else, with the folder that holds the app's saved things."""
    global file, pictures
    file, pictures = os.path.join(folder, "paint.json"), os.path.join(folder, "paintpics")
    os.makedirs(pictures, exist_ok=True)
    try:
        clear_pictures()
    except (OSError, ValueError) as e:
        print("painting pictures:", repr(e), flush=True)


def clear_pictures():
    """Removes pictures that no painting uses any more, once Undo is long past."""
    used = json.dumps(read())
    for name in os.listdir(pictures):
        path = os.path.join(pictures, name)
        if name.split(".")[0] not in used and time.time() - os.path.getmtime(path) > 2 * DAY:
            os.remove(path)


def read():
    data = {"sizes": [], "works": {}, "gone": {}}
    try:
        with open(file, encoding="utf-8") as f:
            data.update(json.load(f))
    except FileNotFoundError:
        pass
    return data


def write(data):
    """Writes a new copy and then swaps it in, so a power cut can't leave half a file."""
    temporary = "%s.%d.tmp" % (file, threading.get_ident())
    with open(temporary, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False)
    os.replace(temporary, file)


# ---------- checking what arrives ----------


def words(text, longest):
    """Plain text on one line."""
    return " ".join(str(text or "").split())[:longest]


def is_number(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool)


def size(mm):
    if not is_number(mm) or not 10 <= mm <= 1200:
        raise ValueError("That size doesn't look right.")
    return round(float(mm), 1)


def numbers(values, most, low=-1.0, high=2.0):
    if not isinstance(values, list) or len(values) > most or not all(is_number(v) and low <= v <= high for v in values):
        raise ValueError("That didn't make sense.")
    return values


def picture_bytes(text, magic):
    """Unpacks a picture sent as text, and checks it's the kind it should be."""
    try:
        data = base64.b64decode(str(text).split(",", 1)[-1], validate=True)
    except (binascii.Error, ValueError):
        data = b""
    if not data.startswith(magic):
        raise ValueError("That picture didn't arrive in one piece. Try again.")
    return data


JPEG = b"\xff\xd8"
PNG = b"\x89PNG"


def jpeg_size(data):
    """Width, height and number of colour channels, read from the picture's own header."""
    i = 2
    while i < len(data) - 9:
        if data[i] != 0xFF:
            i += 1
            continue
        marker = data[i + 1]
        if 0xC0 <= marker <= 0xCF and marker not in (0xC4, 0xC8, 0xCC):
            height, width = struct.unpack(">HH", data[i + 5 : i + 9])
            return width, height, data[i + 9]
        has_length = not (0xD0 <= marker <= 0xD9 or marker in (0x01, 0xFF))
        i += 2 + (struct.unpack(">H", data[i + 2 : i + 4])[0] if has_length else 0)
    raise ValueError("That picture didn't arrive in one piece. Try again.")


# ---------- what the screens ask for ----------


def base(painting_id):
    """The card a painting is of: "base1-4~2" is the second painting of "base1-4"."""
    return painting_id.split("~")[0]


def desk(data=None):
    """Their sizes, and every painting for the list, newest first."""
    data = data or read()
    works = [
        {
            "id": key,
            "card": dict(work["card"], name=work.get("name") or work["card"].get("name") or "Painting"),
            "at": work["at"],
            "done": bool(work.get("done")),
            "photo": work.get("photo") or "",
            "tile": work.get("tile") or "",
        }
        for key, work in data["works"].items()
    ]
    gone = [
        {
            "id": key,
            "card": dict(work["card"], name=work.get("name") or work["card"].get("name") or "Painting"),
            "photo": work.get("photo") or "",
            "tile": work.get("tile") or "",
            "days": max(1, math.ceil((work.get("left", 0) + KEEP_REMOVED - time.time()) / DAY)),
        }
        for key, work in sorted(data["gone"].items(), key=lambda item: -item[1].get("left", 0))
        if time.time() - work.get("left", 0) < KEEP_REMOVED
    ]
    return {"sizes": data["sizes"], "works": sorted(works, key=lambda work: -work["at"]), "gone": gone}


def sitting(painting_id, card):
    """Everything the painting screen needs to carry on where they left off."""
    if not PAINTING_ID.match(painting_id):
        raise ValueError("That card isn't known.")
    data = read()
    work = data["works"].get(painting_id, {})
    return {
        "card": dict(card, name=work.get("name") or card["name"]),
        "state": work.get("state"),
        "done": bool(work.get("done")),
        "sizes": data["sizes"],
    }


def own(card_id):
    """A picture of their own, in the same shape as a card. None if there isn't one."""
    if not OWN_ID.match(card_id) or not os.path.exists(os.path.join(pictures, card_id + ".jpg")):
        return None
    work = read()["works"].get(card_id, {})
    blank = dict.fromkeys(("artist", "rarity", "number", "code", "set", "setId", "type"), "")
    return dict(blank, id=card_id, name=work.get("name") or "My picture", image=own_address(card_id), have=0)


def own_address(card_id):
    """Cards list a small and a large picture. Theirs are one file, used for both."""
    return "/mypic/%s.jpg|/mypic/%s.jpg" % (card_id, card_id)


def picture(name):
    if not name.endswith(".jpg") or not OWN_ID.match(name[:-4]):
        return None
    try:
        with open(os.path.join(pictures, name), "rb") as f:
            return f.read()
    except FileNotFoundError:
        return None


# ---------- what the screens change ----------


def bring(body):
    """Keeps a picture they chose: something to paint, or with "photo", a photo of that finished painting."""
    data = picture_bytes(body.get("image"), JPEG)
    jpeg_size(data)
    if len(os.listdir(pictures)) >= MOST_PICTURES:
        raise ValueError("There's no room for more pictures. Remove some paintings first.")
    new_id = "my_" + secrets.token_hex(8)
    finished = str(body.get("photo") or "")
    with lock:
        saved = read()
        if finished and finished not in saved["works"]:
            raise ValueError("That painting isn't there any more.")
        path = os.path.join(pictures, new_id)
        with open(path + ".tmp", "wb") as f:
            f.write(data)
        os.replace(path + ".tmp", path + ".jpg")
        if finished:
            saved["works"][finished].update(photo="/mypic/%s.jpg" % new_id, done=True)
        else:
            card = {"id": new_id, "name": "My picture", "image": own_address(new_id)}
            saved["works"][new_id] = {"card": card, "state": None, "at": time.time(), "done": False}
        write(saved)
    return dict(desk(saved), id=new_id)


def change(body):
    """Any mix of the changes below, saved together. Returns the new list, or just their sizes after a save."""
    extra = {}
    with lock:
        data = read()
        for key, step in STEPS.items():
            if key in body:
                extra.update(step(data, body[key]) or {})
        removed = sorted(data["gone"].items(), key=lambda item: -item[1].get("left", 0))
        data["gone"] = {k: work for k, work in removed[:200] if time.time() - work.get("left", 0) < KEEP_REMOVED}
        write(data)
    if set(body) == {"work"}:
        return {"sizes": data["sizes"]}
    return dict(desk(data), **extra)


def save_size(data, new):
    """Adds a size, or with "off", takes one away."""
    size_id = re.sub(r"[^a-z0-9]", "", str(new.get("id") or ""))[:16] or secrets.token_hex(4)
    before = next((old for old in data["sizes"] if old["id"] == size_id), None)
    data["sizes"] = [old for old in data["sizes"] if old["id"] != size_id]
    if new.get("off"):
        if before:
            keep_a_copy(data, before)
        return
    if len(data["sizes"]) >= MOST_SIZES:
        raise ValueError("That's %d sizes already. Remove one first." % MOST_SIZES)
    name = words(new.get("name"), 40) or "My binder"
    data["sizes"].append({"id": size_id, "name": name, "w": size(new.get("w")), "h": size(new.get("h"))})


def keep_a_copy(data, old):
    """Gives every painting on this size its own copy of it, so taking the size off the list changes nothing else."""
    for work in [*data["works"].values(), *data["gone"].values()]:
        state = work.get("state")
        if isinstance(state, dict) and state.get("surface") == old["id"] and not state.get("space"):
            state["space"] = {key: old[key] for key in ("name", "w", "h")}


def room_for_one_more(data):
    if len(data["works"]) >= MOST_PAINTINGS:
        raise ValueError("That's %d paintings. Remove a few old ones to make room." % MOST_PAINTINGS)


def save_work(data, new):
    painting_id = str(new.get("id", ""))
    if not PAINTING_ID.match(painting_id):
        raise ValueError("That card isn't known.")
    if len(json.dumps(new.get("state"))) > MOST_DRAWING:
        raise ValueError("That's a lot of drawing for one painting. Start over to keep saving.")
    if painting_id not in data["works"]:
        room_for_one_more(data)
    before = data["works"].get(painting_id, {})
    card = new.get("card") or {}
    tile = new.get("tile")
    data["works"][painting_id] = dict(
        before,
        card=before.get("card") or {key: card.get(key) for key in ("id", "name", "image", "code", "number")},
        state=new.get("state"),
        tile=tile if isinstance(tile, str) and len(tile) <= 9000 and TILE.match(tile) else "",
        at=time.time(),
        done=bool(before.get("done")),
    )


def free_id(data, painting_id):
    """The next id for another painting of the same card, and its number."""
    number = 2
    while "%s~%d" % (base(painting_id), number) in {**data["works"], **data["gone"]}:
        number += 1
    return "%s~%d" % (base(painting_id), number), number


def copy_work(data, painting_id):
    """Another version of a painting, so they can try something and keep the first. It starts as a draft."""
    painting_id = str(painting_id)
    work = data["works"].get(painting_id)
    if not work:
        raise ValueError("That painting isn't there any more.")
    room_for_one_more(data)
    new_id, number = free_id(data, painting_id)
    name = re.sub(r" \(\d+\)$", "", work.get("name") or work["card"].get("name") or "Painting")
    new = dict(work, name="%s (%d)" % (name, number), at=time.time(), done=False)
    new.pop("photo", None)
    data["works"][new_id] = new
    return {"id": new_id}


def mark_work(data, new):
    """Finished or not, a new name, or taking the photo off."""
    work = data["works"].get(str(new.get("id", "")))
    if not work:
        raise ValueError("That painting isn't there any more.")
    if "done" in new:
        work["done"] = bool(new["done"])
    if "name" in new:
        work["name"] = words(new["name"], 60)
    if new.get("photo") is False:
        work["photo"] = ""


def remove_works(data, ids):
    for painting_id in map(str, ids[:MOST_PAINTINGS]):
        if painting_id in data["works"]:
            if painting_id in data["gone"]:  # an earlier painting of this card was removed too, so keep both
                data["gone"][free_id(data, painting_id)[0]] = data["gone"].pop(painting_id)
            data["gone"][painting_id] = dict(data["works"].pop(painting_id), left=time.time())


def bring_back(data, ids):
    for painting_id in map(str, ids[:MOST_PAINTINGS]):
        if painting_id in data["gone"]:
            room_for_one_more(data)
            # If the same card has been started again since, this one comes back beside it
            to = free_id(data, painting_id)[0] if painting_id in data["works"] else painting_id
            work = data["gone"].pop(painting_id)
            work.pop("left", None)
            data["works"][to] = work


STEPS = {
    "size": save_size,
    "work": save_work,
    "copy": copy_work,
    "mark": mark_work,
    "remove": remove_works,
    "undo": bring_back,
}


# ---------- finding a character's edge ----------
#
# The hard part runs in its own container (helper.py). If that's off or still setting up, their loop becomes the
# outline instead, so nothing here may ever stop anyone painting.

direct = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def ask_helper(job):
    request = urllib.request.Request(HELPER + "/cut", json.dumps(job).encode(), {"Content-Type": "application/json"})
    with direct.open(request, timeout=150) as r:
        return json.loads(r.read())


def edge(body, art):
    """Their loop and taps in, the character's edge out. "art" is the function that gets a card's picture."""
    data = art(base(str(body.get("id", ""))))
    job = {"key": hashlib.sha1(data).hexdigest()}
    if body.get("loop"):
        loop = numbers(body["loop"], 4000)
        taps = [numbers(tap, 3) for tap in (body.get("taps") or [])[:40]]
        if len(loop) < 6 or len(loop) % 2:
            raise ValueError("Draw a loop all the way around the character.")
        if any(len(tap) != 3 for tap in taps):
            raise ValueError("That didn't make sense.")
        job.update(loop=loop, taps=taps)
    try:
        answer = ask_helper(job)
        if answer.get("need"):  # it hasn't seen this picture lately
            answer = ask_helper(dict(job, picture=base64.b64encode(data).decode()))
        return answer
    except urllib.error.HTTPError as e:
        why = e.read(400).decode("utf-8", "replace")
    except (OSError, ValueError) as e:
        why = repr(e)
    print("edge finder:", why[:200], flush=True)
    return {"off": True, "soon": "setting up" in why}


def helper_state():
    try:
        with direct.open(HELPER + "/", timeout=4) as r:
            return json.loads(r.read())
    except (OSError, ValueError):
        return {"state": "off", "detail": "not running", "awake": False}
