"""The Wanted list, and binder pages planned with cards from it.

Everything is saved in plans.json:

    wanted  cards to look for, newest first, in the same shape as loved cards
    pages   planned binder pages:  [{id, name, across, down, slots, at}]
                slots   the pockets, row by row: a card, or None for an empty one
    gone    pages that were removed, kept for a month so Undo always works
"""

import json
import os
import secrets
import threading
import time

MOST_ACROSS, MOST_DOWN = 8, 6  # enough for two big pages side by side
MOST_WANTED = 2000
MOST_PAGES = 200
KEEP_REMOVED = 30 * 86400

lock = threading.Lock()  # hold it from reading plans.json to writing it back
file = ""  # set by start()


def start(folder):
    global file
    file = os.path.join(folder, "plans.json")


def read():
    data = {"wanted": [], "pages": [], "gone": []}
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


def view(have, data=None):
    """What the screens show. "have" says how many of each card are in the real collection right now."""
    data = data or read()

    def fresh(c):
        return c and dict(c, have=have.get(c["id"], 0))

    return {
        "wanted": [fresh(c) for c in data["wanted"]],
        "pages": [dict(page, slots=[fresh(c) for c in page["slots"]]) for page in data["pages"]],
    }


def change(body, have, find, nearby):
    """One change: "want", "page", "remove" or "undo". "find" looks a card up, and "nearby" is cards already at hand."""
    if "want" in body:
        cid, on = str(body["want"]["id"]), bool(body["want"]["on"])
        c = find(cid) if on else None  # this can be slow, so it comes before the lock
        with lock:
            data = read()
            data["wanted"] = [x for x in data["wanted"] if x["id"] != cid]
            if on:
                if len(data["wanted"]) >= MOST_WANTED:
                    raise ValueError("That's %d wanted cards. Take a few off first." % MOST_WANTED)
                data["wanted"].insert(0, c)
            write(data)
        return view(have, data)

    if "page" in body:
        new = body["page"]
        ids = [str(i or "") for i in new["slots"]]
        across, down = new.get("across", 3), new.get("down", 3)
        if type(across) is not int or type(down) is not int or not (1 <= across <= MOST_ACROSS and 1 <= down <= MOST_DOWN):
            raise ValueError("A page can be up to %d across and %d down." % (MOST_ACROSS, MOST_DOWN))
        if len(ids) != across * down:
            raise ValueError("That didn't make sense.")
        data = read()
        known = {c["id"]: c for c in [*nearby(), *data["wanted"], *(c for page in data["pages"] for c in page["slots"] if c)]}
        slots = [(known.get(i) or find(i)) if i else None for i in ids]
        with lock:
            data = read()
            page = next((p for p in data["pages"] if p["id"] == new.get("id")), None)
            if not page:
                if new.get("id"):
                    raise ValueError("That page isn't there any more.")
                if len(data["pages"]) >= MOST_PAGES:
                    raise ValueError("That's %d pages. Remove one first." % MOST_PAGES)
                page = {"id": secrets.token_hex(4)}
                data["pages"].insert(0, page)
            name = " ".join(str(new.get("name") or "").split())[:40]
            page.update(name=name or page.get("name") or "My page", across=across, down=down, slots=slots, at=time.time())
            write(data)
        return dict(view(have, data), id=page["id"])

    if "remove" in body or "undo" in body:
        back = "undo" in body
        page_id = str(body["undo" if back else "remove"])
        with lock:
            data = read()
            source = data["gone" if back else "pages"]
            at = next((i for i, page in enumerate(source) if page["id"] == page_id), None)
            if at is not None:
                page = source.pop(at)
                if back:  # to the same spot in the list
                    data["pages"].insert(page.pop("was"), page)
                    page.pop("left")
                else:
                    data["gone"].append(dict(page, left=time.time(), was=at))
            data["gone"] = [p for p in data["gone"] if time.time() - p["left"] < KEEP_REMOVED]
            write(data)
        return view(have, data)

    raise ValueError("That didn't make sense.")
