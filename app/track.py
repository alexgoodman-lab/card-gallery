"""Things someone has asked to be told about: a set, or one product."""

import json
import os
import re
import threading
import time
import unicodedata

lock = threading.Lock()
file = ""
SMALL = {"pokemon", "the", "and", "of", "a", "tcg", "trading", "card", "game", "cards"}

ERA = {"scarlet", "violet", "sword", "shield", "sun", "moon", "mega", "evolution", "s", "sv", "swsh"}
FORMS = {
    "booster",
    "elite",
    "trainer",
    "box",
    "bundle",
    "tin",
    "tins",
    "mini",
    "blister",
    "pack",
    "packs",
    "display",
    "collection",
    "premium",
    "ultra",
    "deck",
    "battle",
    "case",
    "checklane",
    "3",
    "single",
    "sealed",
    "japanese",
    "english",
}
ABROAD = {"japanese", "japan", "jp", "jpn", "korean", "korea", "kr", "chinese", "china", "cn"}


def start(folder):
    global file
    file = os.path.join(folder, "tracked.json")


def words(text):
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode().lower()
    return [w for w in re.findall(r"[a-z0-9]+", text) if w not in SMALL]


def key(name, lang):
    return lang + ":" + "-".join(words(name))[:120]


def all():
    try:
        with open(file, encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        return []


def save(l):
    tmp = "%s.%d.tmp" % (file, threading.get_ident())
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(l, f, ensure_ascii=False)
    os.replace(tmp, file)


def change(body):
    if body.get("clear") is True:
        with lock:
            save([])
        return []
    name, lang, kind = (
        " ".join(str(body.get("name", "")).split())[:120],
        str(body.get("lang", "en"))[:2],
        "product" if body.get("kind") == "product" else "set",
    )
    if not words(name) or lang not in ("en", "jp", "cn", "tw"):
        raise ValueError("That can't be tracked.")
    k = key(name, lang if kind == "set" else "en")
    with lock:
        l = [t for t in all() if t["id"] != k]
        if body.get("on", True):
            if len(l) >= 60:
                raise ValueError("That's 60 things already. Stop tracking something first.")
            l.insert(
                0,
                {
                    "id": k,
                    "name": name,
                    "lang": lang,
                    "kind": kind,
                    "set": re.sub(r"[^A-Za-z0-9._-]", "", str(body.get("set") or ""))[:40],
                    "at": time.time(),
                },
            )
        save(l)
        return l


def core(name):
    """The words that must be there: no [codes], no (notes), no era names when something more telling is left."""
    full = words(re.sub(r"\[[^\]]*\]|\([^)]*\)|/ ?case\b", " ", re.sub(r"\betb\b", "elite trainer box", name, flags=re.I)))
    telling = [w for w in full if w not in ERA and not re.match(r"(sv|me|swsh|sm)\d+$", w)]
    return set(telling if set(telling) - FORMS else full or words(name))


def matches(title, things=None):
    """The ids of their tracked things that something in a store is, single products first."""
    things, have = all() if things is None else things, set(words(re.sub(r"\betb\b", "elite trainer box", title, flags=re.I)))
    abroad, out = have & ABROAD, []
    for t in things:
        need = core(t["name"])
        if not need <= have:
            continue
        if abroad and not abroad & set(words(t["name"])) and (t["kind"] == "product" or t["lang"] == "en"):
            continue  # the Japanese or Korean version of an English one
        if t["lang"] == "jp" and t["kind"] == "set" and not abroad and any(o["name"] == t["name"] and o["lang"] == "en" for o in things):
            continue
        out.append(t)
    return [t["id"] for t in sorted(out, key=lambda t: t["kind"] != "product")]


def wants(title):
    """Whether something a store lists is one of their tracked things."""
    return bool(matches(title))


def wants_set(name, lang):
    k = key(name, lang)
    return any(t["id"] == k for t in all())
