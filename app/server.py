"""Card Gallery: a small page for exploring Pokemon card art.
Card data and images come from tcgdex.net. Loved cards are saved in
/data/loved.json, and an imported Collectr collection in /data/collection.json."""

import collections
import csv
import datetime
import functools
import gzip
import hashlib
import html.parser
import io
import json
import math
import os
import random
import re
import shutil
import struct
import sys
import threading
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
import zlib
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

UPSTREAM = os.environ.get("UPSTREAM", "https://api.tcgdex.net/v2/en")
BACKUP = os.environ.get("BACKUP", "https://api.pokemontcg.io/v2")  # fills in pictures the main catalogue lacks
PAUSE = float(os.environ.get("PAUSE", "2.5"))  # that site allows 30 requests a minute
DATA = os.environ.get("DATA_DIR", "/data")
PORT = int(os.environ.get("PORT", "8090"))
HERE = os.path.dirname(os.path.abspath(__file__))
CACHE = os.path.join(DATA, "cache")
STATE = os.path.join(DATA, "loved.json")
OWNED = os.path.join(DATA, "collection.json")
BEFORE = os.path.join(DATA, "collection-previous.json")
DAY = 86400
WEEK = 7 * DAY
TYPES = ["Grass", "Fire", "Water", "Lightning", "Psychic", "Fighting", "Darkness", "Metal", "Dragon", "Colorless"]
POCKET = re.compile(r"^(P-)?[A-Z]\d{0,2}[a-z]?$")  # set ids of the TCG Pocket phone game
CARD_ID = re.compile(r"^[A-Za-z0-9.!?_ -]{1,40}$")
lock = threading.RLock()
SHOP = os.environ.get("SHOP", "https://tcgcsv.com/tcgplayer/3")  # TCGplayer's Pokemon catalogue, refreshed daily
WIKI = os.environ.get("WIKI", "https://bulbapedia.bulbagarden.net/wiki/")
PACKART = os.path.join(DATA, "packart")
PICS = os.path.join(DATA, "pics")
COVERS = os.path.join(DATA, "covers")
pic_gate = threading.Semaphore(4)
AGENT = {"User-Agent": "CardGallery/5.0.0"}
os.makedirs(CACHE, exist_ok=True)
os.makedirs(PACKART, exist_ok=True)
os.makedirs(PICS, exist_ok=True)
os.makedirs(COVERS, exist_ok=True)


class NotFound(Exception):
    pass


class Problem(Exception):
    """Something to tell the person in plain words."""


sys.path.append(os.path.join(DATA, "lib"))  # Pillow, which reads the card pictures, is installed here
try:
    from PIL import Image, ImageChops, ImageDraw, ImageFilter
except ImportError:
    Image = None
memory = {}
import admin
import alerts
import paint
import paint_pages
import plans
import stores
import track
import watch
import world

world.start(DATA)
stores.start(DATA)
track.start(DATA)
admin.start(DATA)
paint.start(DATA)
plans.start(DATA)
watch.start(DATA)
alerts.start(DATA)
watch.tell = alerts.restocks


def fetch(path):
    """The three big lists are also kept in memory, so searching is instant."""
    if path not in ("/cards", "/sets", "/illustrators"):
        return fetch_file(path)
    if path not in memory or time.time() - memory[path][0] > 3600:
        memory[path] = (time.time(), fetch_file(path))
    return memory[path][1]


refreshing = set()


def refresh_later(path):
    """They see the copy we have straight away, and the next look has the new one."""
    if path not in refreshing:
        refreshing.add(path)

        def job():
            try:
                fetch_file(path, True)
            except Exception as e:
                print("refresh", path, repr(e), flush=True)
            refreshing.discard(path)

        threading.Thread(target=job, daemon=True).start()


def fetch_file(path, now=False):
    """Get JSON from the catalogue. Lists are renewed daily and single cards weekly. An old copy is used if the site is down."""
    name = os.path.join(CACHE, hashlib.sha256(path.encode()).hexdigest() + ".json")
    if not now and os.path.exists(name):
        old = time.time() - os.path.getmtime(name)
        if old > (WEEK if path.startswith("/cards/") else 86400):
            refresh_later(path)
        with open(name, encoding="utf-8") as f:
            return json.load(f)
    base = UPSTREAM
    if path.startswith("ja:"):
        base, path = UPSTREAM.rsplit("/", 1)[0] + "/ja", path[3:]
    req = urllib.request.Request(base + path, headers={"User-Agent": "home-card-gallery/1.0", "Accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            data = json.load(r)
    except urllib.error.HTTPError as e:
        if e.code == 404:
            raise NotFound()
        if os.path.exists(name):
            with open(name, encoding="utf-8") as f:
                return json.load(f)
        raise
    except Exception:
        if os.path.exists(name):
            with open(name, encoding="utf-8") as f:
                return json.load(f)
        raise
    if path == "/cards" and os.path.exists(name):
        with open(name, encoding="utf-8") as f:
            if len(data) < 0.9 * len(json.load(f)):
                raise ValueError("the new card list is much shorter than the old one, so it was not used")
    save(name, data)
    return data


def read(name, empty):
    try:
        with open(os.path.join(DATA, name), encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        return empty


def save(path, data):
    tmp = "%s.%d.tmp" % (path, threading.get_ident())
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False)
    os.replace(tmp, path)


def query(**kw):
    return "/cards?" + "&".join("%s=%s" % (k, urllib.parse.quote(v, safe=":")) for k, v in kw.items())


def brief(c, have=None):
    out = {
        "id": c["id"],
        "name": c.get("name", ""),
        "number": str(c.get("localId", "")),
        "code": code_of(c["id"]),
        "image": c.get("image") or pictures.get(c["id"]),
    }
    if have and c["id"] in have:
        out["have"] = 1
    return out


def physical(cards):
    """Every printed card, newest first. Leaves out only the TCG Pocket phone game."""
    have = mine()
    return (
        [brief(c, have) for c in cards or [] if "/tcgp/" not in (c.get("image") or "") and not POCKET.match(set_of(c))][::-1]
        if isinstance(cards, list)
        else []
    )


def card(cid):
    if not CARD_ID.match(cid):
        raise NotFound()
    if cid.startswith("my_"):
        c = paint.own(cid)
        if not c:
            raise NotFound()
        return c
    if world.is_ours(cid):
        if cid not in world.cards:
            raise NotFound()
        return world.full(world.cards[cid], mine().get(cid, 0))
    c = fetch("/cards/" + urllib.parse.quote(cid, safe=""))
    if not isinstance(c, dict) or "id" not in c:
        raise NotFound()
    return {
        "id": c["id"],
        "name": c.get("name", ""),
        "image": c.get("image") or pictures.get(c["id"]),
        "artist": c.get("illustrator") or "",
        "rarity": c.get("rarity") or "",
        "number": str(c.get("localId", "")),
        "code": code_of(c["id"]),
        "set": (c.get("set") or {}).get("name", ""),
        "setId": (c.get("set") or {}).get("id", ""),
        "type": (c.get("types") or [""])[0],
        "have": mine().get(c["id"], 0),
    }


def by_artist(name):
    return physical(fetch(query(illustrator="eq:" + name)))


def by_type(name):
    """Illustration rares of one type. Tries the catalogue's lists first, and checks they are telling the truth."""
    if name not in TYPES:
        raise NotFound()
    pool = physical(fetch(query(rarity="Illustration rare")))
    for path in ("/types/" + name, query(types=name), query(types="eq:" + name)):
        try:
            r = fetch(path)
            ids = {c["id"] for c in (r.get("cards", []) if isinstance(r, dict) else r)}
            hits = [c for c in pool if c["id"] in ids]
            if hits and all(card(c["id"])["type"] == name for c in (hits[0], hits[len(hits) // 2], hits[-1])):
                return hits
        except Exception as e:
            print("type list", path, repr(e), flush=True)
    kinds = type_index([c["id"] for c in pool])
    return [c for c in pool if kinds.get(c["id"]) == name]


type_lock = threading.Lock()


def type_index(ids):
    """The slow way: ask about each card once, then remember the answer for good."""
    path = os.path.join(DATA, "types.json")
    with type_lock:
        try:
            with open(path, encoding="utf-8") as f:
                kinds = json.load(f)
        except FileNotFoundError:
            kinds = {}
        new = [i for i in ids if i not in kinds]

        def look(i):
            try:
                return i, card(i)["type"]
            except Exception:
                return i, None

        if new:
            with ThreadPoolExecutor(4) as pool:
                kinds.update({i: t for i, t in pool.map(look, new) if t is not None})
            save(path, kinds)
        return kinds


# ---------- the collection, imported from Collectr ----------


def mine():
    """Imported from Collectr, plus anything they ticked by hand."""
    return dict(read("have.json", {}), **owned()["cards"])


def owned():
    try:
        with open(OWNED, encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        return {"cards": {}}


def fold(text):
    text = (text or "").replace("\u2606", " star ").replace("\u2605", " star ").replace("\u03b4", " delta ")
    text = unicodedata.normalize("NFKD", text).lower().replace("&", " and ")
    return re.sub(r"[^a-z0-9]", "", text)


def fold_number(text):
    """093/064 -> 93, TG01/TG30 -> TG1, SWSH261 -> SWSH261"""
    m = re.match(r"^([A-Z]*)0*(\d+)([A-Z]*)$", str(text).split("/")[0].strip().upper())
    return "".join(m.groups()) if m else str(text).split("/")[0].strip().upper()


def fold_name(text):
    text = re.sub(r"[(\[][^)\]]*[)\]]", " ", text or "")  # (Pokemon Center Exclusive), [Staff]
    return fold(re.sub(r"\s+-\s+[A-Za-z]*\d+(/[A-Za-z]*\d+)?\s*$", " ", text))  # Pikachu - 025/165


PROMOS = {
    "scarletandviolet": "svp",
    "swordandshield": "swsh",
    "sunandmoon": "sm",
    "xy": "xy",
    "blackandwhite": "bw",
    "diamondandpearl": "dp",
    "heartgoldsoulsilver": "hgss",
    "hgss": "hgss",
    "megaevolution": "mep",
    "mega": "mep",
    "nintendo": "nintendo",
    "wotc": "wizards",
    "wizards": "wizards",
}


def set_keys(name):
    """Names a Collectr set might go by in the catalogue."""
    name = (name or "").strip()
    short = re.sub(r"^[A-Za-z]{1,5}\d{0,3}(\.\d)?\s*[:\u2013-]\s+", "", name)  # SV: 151, SWSH09: Brilliant Stars
    keys = {fold(name), fold(short)}
    for tail in ("Trainer Gallery", "Galarian Gallery", "Shiny Vault", "Radiant Collection", "Classic Collection", "Base Set"):
        for n in (name, short):
            if n.lower().endswith(tail.lower()) and len(n) > len(tail):
                keys.add(fold(n[: -len(tail)].rstrip(" :-")))
    m = re.match(r"^(.*?)\s*(Black Star\s*)?Promos?( Cards?)?$", short, re.I)
    if m:
        era = fold(m.group(1))
        keys.add(PROMOS.get(era, era) + "blackstarpromos")
    return keys - {""}


def set_of(c):
    tail = "-" + str(c.get("localId", ""))
    return c["id"][: -len(tail)] if c["id"].endswith(tail) else c["id"].rsplit("-", 1)[0]


def match_collectr(raw):
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = raw.decode("cp1252", "replace")
    first = text.split("\n", 1)[0]
    rows = list(csv.reader(io.StringIO(text), delimiter=";" if first.count(";") > first.count(",") else ","))
    head = [h.strip().lower() for h in rows[0]] if rows else []
    if not {"product name", "card number", "set"} <= set(head):
        raise Problem("That doesn't look like a Collectr export. Choose the .csv file Collectr emailed you.")
    col = {h: i for i, h in enumerate(head)}

    def cell(row, name):
        i = col.get(name)
        return row[i].strip() if i is not None and i < len(row) else ""

    sets = {x["id"]: x for x in fetch("/sets") if not POCKET.match(x["id"])}
    names = {}
    for sid, x in sets.items():
        names.setdefault(fold(x.get("name")), set()).add(sid)
    index = {}
    for c in fetch("/cards"):
        sid = set_of(c)
        if sid in sets:
            index.setdefault((fold_number(c.get("localId", "")), fold_name(c.get("name"))), []).append((c["id"], sid))

    cards, unsure, skipped = {}, [], {"sealed": 0, "japanese": 0, "watchlist": 0, "other": 0}
    for row in rows[1:]:
        name, number, setname = cell(row, "product name"), cell(row, "card number"), cell(row, "set")
        if not name:
            continue
        kind = fold(cell(row, "category"))
        try:
            qty = int(float(cell(row, "quantity") or 1))
        except ValueError:
            qty = 1
        if cell(row, "watchlist").lower() in ("true", "yes", "1") or qty < 1:
            skipped["watchlist"] += 1
        elif kind and not kind.startswith("pokemon"):
            skipped["other"] += 1
        elif "japan" in kind or re.search(r"\((JP|JPN|Japanese)\)", name, re.I):
            skipped["japanese"] += 1
        elif not number:
            skipped["sealed"] += 1
        else:
            # Name and number must both agree. The set, or the "/165" on the card, then has to settle which printing.
            found = index.get((fold_number(number), fold_name(name)), [])
            wanted = set().union(*(names.get(k, set()) for k in set_keys(setname)))
            hits = [i for i, sid in found if sid in wanted]
            if not hits and not wanted:
                m = re.match(r"^\s*\d+/(\d+)\s*$", number)
                if m:
                    hits = [i for i, sid in found if (sets[sid].get("cardCount") or {}).get("official") == int(m.group(1))]
                elif re.match(r"^[A-Za-z]{2,}\d+", number):
                    hits = [i for i, sid in found]
            if len(set(hits)) == 1:
                cards[hits[0]] = cards.get(hits[0], 0) + qty
            else:
                unsure.append("%s, %s, %s" % (name, setname, number))
    return cards, unsure, skipped


def import_collectr(raw):
    cards, unsure, skipped = match_collectr(raw)
    if not cards:
        raise Problem("None of the cards in that file could be matched, so nothing was changed.")
    with lock:
        if os.path.exists(OWNED):
            save(BEFORE, owned())
        save(OWNED, {"cards": cards, "when": datetime.date.today().isoformat(), "unsure": unsure, "skipped": skipped})
    return collection()


def collection():
    o = owned()
    return {
        "cards": len(o["cards"]),
        "copies": sum(o["cards"].values()),
        "when": o.get("when", ""),
        "unsure": o.get("unsure", []),
        "skipped": o.get("skipped", {}),
        "undo": os.path.exists(OWNED),
    }


def undo_import():
    with lock:
        if os.path.exists(BEFORE):
            os.replace(BEFORE, OWNED)
        elif os.path.exists(OWNED):
            os.replace(OWNED, OWNED + ".undone")
    return collection()


def progress(cards, x):
    """How much of the numbered set is there, and how many extras (secret rares, galleries) on top."""
    main, have = (x.get("cardCount") or {}).get("official") or 0, mine()
    own = [c for c in cards if c["id"] in have]
    base = [c for c in own if str(c.get("localId", "")).isdigit() and int(c["localId"]) <= main]
    if not main:
        return {"have": len(own), "of": len(cards), "extra": 0}
    return {"have": len(base), "of": main, "extra": len(own) - len(base)}


def my_sets():
    have = mine()
    if not have:
        return []
    sets, groups = {x["id"]: x for x in fetch("/sets")}, {}
    for c in fetch("/cards"):
        if set_of(c) in sets:
            groups.setdefault(set_of(c), []).append(c)
    out = [dict(progress(cs, sets[i]), id=i, name=sets[i].get("name", "")) for i, cs in groups.items() if any(c["id"] in have for c in cs)]
    return sorted(out, key=lambda x: (-(x["have"] / max(1, x["of"])), x["name"]))


def one_set(sid):
    if not CARD_ID.match(sid):
        raise NotFound()
    if world.is_ours(sid):
        s, have = world.sets.get(sid), mine()
        if not s:
            raise NotFound()
        cs = [world.brief(world.cards[i]) for i in s["cards"]]
        return {
            "have": sum(c["id"] in have for c in cs),
            "of": len(cs),
            "extra": 0,
            "name": s["name"],
            "native": s.get("native", ""),
            "code": s["code"],
            "printed": world.LABEL[s["lang"]],
            "year": s["date"][:4],
            "cards": [dict(c, have=have.get(c["id"], 0)) for c in cs],
        }
    x, have = fetch("/sets/" + urllib.parse.quote(sid, safe="")), mine()
    cs = x.get("cards", [])
    return dict(
        progress(cs, x),
        name=x.get("name", ""),
        year=str(x.get("releaseDate") or "")[:4],
        cards=[dict(brief(c), have=have.get(c["id"], 0)) for c in cs],
    )


def all_sets():
    return [
        {"id": x["id"], "name": x.get("name", ""), "logo": x.get("logo"), "count": (x.get("cardCount") or {}).get("total", 0)}
        for x in fetch("/sets")[::-1]
        if not POCKET.match(x["id"])
    ]


# ---------- the wall: lots of cards at once, in a new order every time ----------


def special():
    """English cards whose picture fills the card."""
    ids = {c["id"] for c in fetch(query(rarity="Illustration rare"))}
    ids |= {
        i for i, r in read("rarities.json", {}).items() if "illustration" in r.lower() or r.lower() in ("amazing rare", "full art trainer")
    }
    ids |= {i for v in read("scenes.json", {}).values() for i in v}
    return ids | {c["id"] for c in fetch("/cards") if re.match(r"^(TG|GG)\d+$", str(c.get("localId", "")))}


@functools.lru_cache(8)
def deal_out(seed, kind, lang):
    """The seed decides each card's place, so scrolling on never repeats one, even if new cards arrive meanwhile."""
    if lang == "en":
        only = special() if kind == "art" else None
        ids = [c["id"] for c in physical(fetch("/cards")) if (c["image"] or c["id"] in photos) and (only is None or c["id"] in only)]
    else:
        ids = (
            world.art(lang)
            if kind == "art"
            else [i for i, c in list(world.cards.items()) if c["lang"] == lang and not c["copy"] and world.image(c)]
        )
    return sorted(ids, key=lambda i: hashlib.md5((seed + i).encode()).digest())


def wall(seed, kind, lang, at):
    if kind not in ("art", "all") or lang not in ("en", "jp", "cn"):
        raise NotFound()
    gone = admin.hidden()
    ids, show, at = [i for i in deal_out(seed, kind, lang) if i not in gone], everywhere(mine()), max(0, at)
    cards = [c for c in (show(i) for i in ids[at : at + 60]) if c]
    for c in cards:
        if colours.get(c["id"]):
            c["tone"] = colours[c["id"]][0][0]  # shown while the picture loads
    return {"total": len(ids), "cards": cards}


def picture(cid, size):
    """Mainland and Taiwanese pictures are fetched once, made small, and kept."""
    name = os.path.join(PICS, "%s-%s.webp" % (cid, size))
    if not os.path.exists(name):
        with pic_gate:
            if not os.path.exists(name):
                raw = world.raw_picture(cid)
                if raw is None:
                    raise NotFound()
                if Image is None:
                    return raw
                im = Image.open(io.BytesIO(raw)).convert("RGBA")
                for want in ("low", "high"):
                    copy = im.copy()
                    copy.thumbnail((260, 400) if want == "low" else (900, 1300))
                    tmp = os.path.join(PICS, "%s-%s.%d.tmp" % (cid, want, threading.get_ident()))
                    copy.save(tmp, "WEBP", quality=82 if want == "low" else 90)
                    os.replace(tmp, os.path.join(PICS, "%s-%s.webp" % (cid, want)))
    with open(name, "rb") as f:
        return f.read()


def trim(most=600_000_000):
    """Kept pictures never grow past about 600 MB. The ones made longest ago go first."""
    files = sorted((os.path.getmtime(p), os.path.getsize(p), p) for p in (os.path.join(PICS, n) for n in os.listdir(PICS)))
    total = sum(f[1] for f in files)
    for _, size, p in files:
        if total <= most:
            break
        os.remove(p)
        total -= size


# ---------- what is coming out ----------


def dated(rows):
    """Real release dates only. A set without one is given the day of the visit, which moves every time."""
    day = datetime.datetime.fromtimestamp(shop.get("at", 0), datetime.UTC).date()
    near = {(day + datetime.timedelta(k)).isoformat() for k in (-1, 0, 1)}
    return [
        r
        for r in rows
        if r[1] not in near or shop.get("firm", {}).get(str(r[2]), ["", ""])[0] == r[1] and shop["firm"][str(r[2])][1] < r[1]
    ]


def settle(groups):
    firm, day = shop.setdefault("firm", {}), datetime.datetime.now(datetime.UTC).date().isoformat()
    for g in groups:
        date, gid = str(g.get("publishedOn") or "")[:10], str(g["groupId"])
        if firm.get(gid, [""])[0] != date:
            firm[gid] = [date, day]  # [date, the day it was first seen]


def news(tz=None):
    """Sets on their way and sets just out, English and Japanese, from the shop catalogue and the card lists."""
    if tz and re.match(r"^-?\d{1,3}$", tz) and int(tz) != alerts.load()["tz"]:
        alerts.change({"tz": int(tz)})
    today, seen, out = alerts.local(alerts.load()).date().isoformat(), set(), []  # their day, not the server's
    early = (datetime.date.today() - datetime.timedelta(75)).isoformat()
    known = {}
    for sid, d in read("dates.json", {}).items():
        known[fold(next((x["name"] for x in fetch("/sets") if x["id"] == sid), ""))] = (sid, d.get("date", ""))
    for lang, rows in (("en", dated(shop.get("coming", {}).get("en", []))), ("jp", dated(shop.get("coming", {}).get("jp", [])))):
        for name, date, gid in rows:
            short = re.sub(r"^[A-Za-z]{1,5}\d{0,3}[a-z]?(\.\d)?\s*:\s*", "", name)
            key = (lang, fold(short))
            if (
                not early <= date <= "2100"
                or key in seen
                or re.search(r"promo|deck kit|miscellaneous|world championship|energ(y|ies)$|trick or trade|prize pack|jumbo", name, re.I)
            ):
                continue
            seen.add(key)
            sid = known.get(fold(short), ("",))[0] if lang == "en" else "jp_%s" % gid
            listed = known.get(fold(short), ("", ""))[1] if lang == "en" else world.sets.get(sid, {}).get("date", "")
            if listed and listed < early:
                continue  # the card list knows it came out long ago
            out.append(
                {"name": short, "date": date, "lang": lang, "set": sid if lang == "en" or sid in world.sets else "", "gid": str(gid)}
            )
    for sid, date in known.values():
        name = next((x["name"] for x in fetch("/sets") if x["id"] == sid), "")
        if early <= date and ("en", fold(name)) not in seen and "promo" not in name.lower() and not POCKET.match(sid):
            out.append({"name": name, "date": date, "lang": "en", "set": sid})
    for s in world.newest("cn"):
        if early <= s["date"] and len(s["cards"]) >= 30:
            out.append({"name": s["name"], "date": s["date"], "lang": "cn", "set": s["id"]})
    out = admin.apply(out, early)
    tiles = {t["id"]: t for k in ("en", "jp", "cn") for t in set_tiles(k)}
    for x in out:
        t = tiles.get(x["set"]) or {}
        x["cover"], x["card"] = t.get("cover"), t.get("card")
    return {
        "today": today,
        "now": time.time(),
        **watch.view(),
        "coming": sorted((x for x in out if x["date"] >= today), key=lambda x: x["date"]),
        "out": sorted((x for x in out if x["date"] < today), key=lambda x: x["date"], reverse=True),
    }


def load_state():
    s = read("loved.json", {})
    for k in ("loved", "recent", "gifts", "notes"):
        s.setdefault(k, [])
    return s


def reset_loved(body):
    """Empties the loved list only. Notes, packs and the real collection are separate and stay."""
    if body.get("sure") is not True:
        raise Problem("Nothing was erased.")
    with lock:
        s = load_state()
        if s["loved"]:
            save(os.path.join(DATA, "loved-before-reset-%d.json" % (time.time() * 1000)), s)
        s["loved"] = []
        save(STATE, s)
    return []


def is_stored(cid):
    """Whether a card's details are already here, so it can be shown without the internet."""
    path = "/cards/" + urllib.parse.quote(cid, safe="")
    return world.is_ours(cid) or os.path.exists(os.path.join(CACHE, hashlib.sha256(path.encode()).hexdigest() + ".json"))


def open_gift():
    """The first waiting card that can be shown right now. It only counts as given once its details are here."""
    for gift in load_state()["gifts"]:
        if time.time() - offline[0] < 300 and not is_stored(gift["id"]):
            continue
        try:
            shown = card(gift["id"])
        except Exception as e:
            if not isinstance(e, NotFound):
                offline[0] = time.time()
            print("a picked card has to wait:", gift["id"], repr(e), flush=True)
            continue
        with lock:
            s = load_state()
            if gift not in s["gifts"]:
                continue
            s["gifts"].remove(gift)
            s["notes"].insert(0, dict(gift, day=datetime.date.today().isoformat()))
            save(STATE, s)
        return dict(shown, why="", note=gift.get("note", ""))
    return None


offline = [0.0]  # when the catalogue last didn't answer. For five minutes after that, only stored cards are picked


def next_card(first, by_admin, abroad=False):
    """A random card. On opening the app, a card picked as a surprise comes first."""
    if first and not by_admin and (gift := open_gift()):
        return gift
    s = load_state()
    gone = admin.hidden()
    skip = {c["id"] for c in s["loved"]} | set(s["recent"]) | gone
    pool = [c for c in physical(fetch(query(rarity="Illustration rare"))) if c["image"] and c["id"] not in gone]
    artists = sorted({c["artist"] for c in s["loved"] if c.get("artist")})

    def one():
        stored_only = time.time() - offline[0] < 300
        if stored_only:

            def ready(cid):
                return cid not in skip and is_stored(cid)
        else:

            def ready(cid):
                return cid not in skip

        if artists and random.random() < 0.45:
            name = random.choice(artists)
            own = [c for c in by_artist(name) if c["image"] and ready(c["id"])]
            if own:
                return random.choice(own)["id"], "Because you love " + name
        if abroad and random.random() * 100 < admin.read()["abroad"]:
            far = [i for i in world.art("jp" if random.random() < 0.65 else "cn") if i not in skip]
            if far:
                return random.choice(far), ""
        near = [c["id"] for c in pool if ready(c["id"])]
        if not near and stored_only:  # seen lately is better than nothing, and so is a card from abroad
            near = [c["id"] for c in pool if is_stored(c["id"])] or [i for i in world.art("jp") if i not in skip]
        return random.choice(near or [c["id"] for c in pool]), ""

    for tries_left in range(7, -1, -1):
        try:
            chosen, why = one()
            out = dict(card(chosen), why=why)
            break
        except Exception as e:
            if not isinstance(e, NotFound):
                offline[0] = time.time()
            if not tries_left:
                raise
    with lock:
        s = load_state()
        s["recent"] = (s["recent"] + [chosen])[-max(20, min(400, len(pool) // 2)) :]
        save(STATE, s)
    return out


def search(q):
    q = " ".join(q.split())[:60]
    want = fold(q)
    if len(want) < 2 and world.CJK.search(q):
        far = world.search(q, q)
        return {
            "artists": [],
            "cards": [],
            "sets": [],
            "more": {k: [world.brief(c) for c in v[:240]] for k, v in far.items()},
            "counts": {k: len(v) for k, v in far.items()},
        }
    if len(want) < 2:
        return {"artists": [], "cards": [], "sets": [], "more": {}, "counts": {}}
    names = fetch("/illustrators")
    artists = [n for n in names if isinstance(n, str) and want in fold(n)][:12] if isinstance(names, list) else []
    sets = [x for x in all_sets() if want in fold(x["name"])][:8]
    # "pikachu 58" or "pikachu 058/102" finds that exact number
    m = re.match(r"^(.*\S)\s+#?([A-Za-z]*\d+[A-Za-z]*)(/\S+)?$", q)
    everything = fetch("/cards")
    hits = [c for c in everything if want in fold(c.get("name"))]
    if m and not hits:
        a, b = fold(m.group(1)), fold_number(m.group(2))
        hits = [c for c in everything if a in fold(c.get("name")) and fold_number(c.get("localId", "")) == b]
    m = re.match(r"^(.*?)\s*#?([A-Za-z]*\d+[A-Za-z]*)/([A-Za-z]*\d+)$", q)
    if m:  # "203/191" or "Latios 203/191", pasted from another app
        a, exact = fold(m.group(1)), (fold_number(m.group(2)), fold_number(m.group(3)))
        same = [c for c in everything if a in fold(c.get("name")) and tuple(fold_number(x) for x in code_of(c["id"]).split("/")) == exact]
        hits = same or hits
    cards = physical(hits)
    cards.sort(key=lambda c: not fold(c["name"]).startswith(want))
    far = world.search(q.lower(), q)
    sets += [
        {"id": s["id"], "name": s["name"], "lang": s["lang"]}
        for k in ("jp", "cn")
        for s in world.newest(k)
        if want in fold(s["name"]) or want == fold(s["code"])
    ][:8]
    return {
        "artists": artists,
        "cards": cards,
        "sets": sets,
        "more": {k: [world.brief(c) for c in v[:240]] for k, v in far.items()},
        "counts": {k: len(v) for k, v in far.items()},
    }


# ---------- art that joins up ----------


def load_scenes():
    out = []
    with open(os.path.join(HERE, "scenes.txt"), encoding="utf-8") as f:
        for line in f:
            if line.strip() and line[0] != "#":
                kind, title, artist, cols, cards = line.strip().split("|")
                out.append(
                    {
                        "kind": kind,
                        "title": title,
                        "artist": artist,
                        "cols": int(cols),
                        "want": [x.strip().rsplit(":", 1) for x in cards.split(",")],
                    }
                )
    return out


def find_scenes():
    """Match each scene to real cards, checking the artist so a wrong card can't slip in."""
    known, names, by_number = read("scenes.json", {}), {}, {}
    for x in fetch("/sets"):
        if not POCKET.match(x["id"]):
            names.setdefault(fold(x.get("name")), set()).add(x["id"])
    for c in fetch("/cards"):
        by_number.setdefault((set_of(c), fold_number(c.get("localId", ""))), c["id"])
    for s in load_scenes():
        if s["title"] in known:
            continue
        ids = []
        for setname, number in s["want"]:
            wanted = set().union(*(names.get(k, set()) for k in set_keys(setname) | {fold(setname + " Galarian Gallery")}))
            tries = [fold_number(number), fold_number(re.sub(r"^[A-Z]+", "", number))]
            hit = next((by_number[(w, n)] for n in tries for w in sorted(wanted) if (w, n) in by_number), None)
            if not hit:
                print("scene skipped:", s["title"], "- no card for", setname, number, flush=True)
                break
            artist = card(hit)["artist"]
            if artist and fold(artist) not in fold(s["artist"]) and fold(s["artist"]) not in fold(artist):
                print("scene skipped:", s["title"], "-", hit, "is by", artist, flush=True)
                break
            ids.append(hit)
        else:
            known[s["title"]] = ids
            save(os.path.join(DATA, "scenes.json"), known)
    return known


def scenes():
    known, have = read("scenes.json", {}), mine()
    cards = {c["id"]: c for c in fetch("/cards")}
    sets = {x["id"]: x.get("name", "") for x in fetch("/sets")}
    out = []
    for n, s in enumerate(load_scenes()):
        ids = known.get(s["title"])
        if ids and all(i in cards for i in ids):
            out.append(
                {
                    "id": n,
                    "kind": s["kind"],
                    "title": s["title"],
                    "artist": s["artist"],
                    "cols": s["cols"],
                    "cards": [dict(brief(cards[i]), have=1 if i in have else 0, set=sets.get(set_of(cards[i]), "")) for i in ids],
                }
            )
    return out


# ---------- colours ----------


def png_pixels(raw):
    """A small PNG reader, enough for card pictures. Gives (width, height, rows of (r, g, b))."""
    if raw[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError("not a png")
    at, data, table = 8, b"", None
    while at < len(raw):
        size, kind = struct.unpack(">I4s", raw[at : at + 8])
        body = raw[at + 8 : at + 8 + size]
        at += size + 12
        if kind == b"IHDR":
            w, h, bits, colour, _, _, laced = struct.unpack(">IIBBBBB", body)
        elif kind == b"PLTE":
            table = [tuple(body[i : i + 3]) for i in range(0, len(body), 3)]
        elif kind == b"IDAT":
            data += body
    n = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}[colour]
    if laced or bits > 8 or (bits < 8 and colour not in (0, 3)) or w * h > 1_500_000:
        raise ValueError("unusual png")
    data, line, step = zlib.decompress(data), (w * bits * n + 7) // 8, max(1, n * bits // 8)
    before, rows = bytearray(line), []
    for y in range(h):
        kind, row = data[y * (line + 1)], bytearray(data[y * (line + 1) + 1 : (y + 1) * (line + 1)])
        if kind == 1:
            for i in range(step, line):
                row[i] = (row[i] + row[i - step]) & 255
        elif kind == 2:
            for i in range(line):
                row[i] = (row[i] + before[i]) & 255
        elif kind == 3:
            for i in range(line):
                row[i] = (row[i] + (((row[i - step] if i >= step else 0) + before[i]) >> 1)) & 255
        elif kind == 4:
            for i in range(line):
                a, b, c = (row[i - step] if i >= step else 0), before[i], (before[i - step] if i >= step else 0)
                pa, pb, pc = abs(b - c), abs(a - c), abs(a + b - 2 * c)
                row[i] = (row[i] + (a if pa <= pb and pa <= pc else b if pb <= pc else c)) & 255
        before = row
        rows.append(row)

    def pixel(x, y):
        row = rows[y]
        if colour in (2, 6):
            return tuple(row[x * n : x * n + 3])
        v = row[x * n] if bits == 8 else (row[x * bits // 8] >> (8 - bits - (x * bits) % 8)) & ((1 << bits) - 1)
        return table[v] if colour == 3 else (v * 255 // ((1 << bits) - 1),) * 3

    return w, h, pixel


def pixels(raw):
    """Read any kind of picture. Falls back to the small PNG reader if Pillow is missing."""
    if Image is None:
        return png_pixels(raw)
    im = Image.open(io.BytesIO(raw)).convert("RGB")
    im.thumbnail((250, 350))
    dots = im.load()
    return im.width, im.height, lambda x, y: dots[x, y]


def lab(rgb):
    """OKLab: distances here match how different two colours look."""
    r, g, b = ((c / 255 / 12.92) if c <= 10 else ((c / 255 + 0.055) / 1.055) ** 2.4 for c in rgb)
    x = (0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b) ** (1 / 3)
    y = (0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b) ** (1 / 3)
    z = (0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b) ** (1 / 3)
    return (
        0.2104542553 * x + 0.793617785 * y - 0.0040720468 * z,
        1.9779984951 * x - 2.428592205 * y + 0.4505937099 * z,
        0.0259040371 * x + 0.7827717662 * y - 0.808675766 * z,
    )


def gap(a, b):
    return math.sqrt((a[0] - b[0]) ** 2 * 0.5 + (a[1] - b[1]) ** 2 * 1.6 + (a[2] - b[2]) ** 2 * 1.6)


def main_colours(raw):
    """The six or so colours that make up the art, biggest first: [["#aabbcc", share], ...]"""
    w, h, pixel = pixels(raw)
    bins = {}
    for y in range(int(h * 0.11), int(h * 0.56), 3):
        for x in range(int(w * 0.09), int(w * 0.91), 3):
            rgb = pixel(x, y)
            key = (rgb[0] >> 4, rgb[1] >> 4, rgb[2] >> 4)
            t = bins.setdefault(key, [0, 0, 0, 0])
            t[0] += 1
            t[1] += rgb[0]
            t[2] += rgb[1]
            t[3] += rgb[2]
    spots = [(t[0], (t[1] / t[0], t[2] / t[0], t[3] / t[0])) for t in bins.values()]
    spots = [(n, rgb, lab(rgb)) for n, rgb in spots]
    total = sum(n for n, _, _ in spots)
    groups = []
    for n, rgb, l in sorted(spots, key=lambda s: -s[0] * (1 + 4 * math.hypot(s[2][1], s[2][2]))):
        near = min(groups, key=lambda g: gap(g["lab"], l), default=None)
        if near and (gap(near["lab"], l) < 0.13 or len(groups) >= 9):
            near["in"].append((n, rgb))
        else:
            groups.append({"lab": l, "in": [(n, rgb)]})
    out = []
    for g in groups:
        n = sum(a for a, _ in g["in"])
        out.append(("#%02x%02x%02x" % tuple(round(sum(a * c[k] for a, c in g["in"]) / n) for k in range(3)), round(n / total, 3)))
    return [list(x) for x in sorted(out, key=lambda x: -x[1]) if x[1] >= 0.025][:6]


colours, pictures = read("colours.json", {}), read("pictures.json", {}).get("found", {})


def picture_url(image, size="low"):
    parts = image.split("|")
    return (parts[0] if size == "low" else parts[1]) if len(parts) == 2 else image + "/" + size + (".webp" if Image else ".png")


def palette(cid):
    if cid not in colours:
        c = card(cid)
        if not c["image"]:
            return []
        if c["image"].startswith("/pic/"):
            colours[cid] = main_colours(world.raw_picture(cid))
            return colours[cid]
        places = [picture_url(c["image"])]
        for n in (0, 1):
            try:
                places.append(spare(cid, "low", n))
            except NotFound:
                break
        for k, url in enumerate(places):
            try:
                req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
                with urllib.request.urlopen(req, timeout=30) as r:
                    colours[cid] = main_colours(r.read(6_000_000))
                break
            except Exception:
                if k == len(places) - 1:
                    raise
    return colours[cid]


def colour_pool():
    ids = [c["id"] for c in physical(fetch(query(rarity="Illustration rare"))) if c["image"]]
    return list(dict.fromkeys(ids + [i for v in read("scenes.json", {}).values() for i in v] + world.art("jp") + world.art("cn")))


def everywhere(have=None):
    """How to draw any card on a page, wherever it was printed."""
    english = {c["id"]: c for c in fetch("/cards")}
    return lambda i: (
        brief(english[i], have) if i in english else world.brief(world.cards[i], (have or {}).get(i, 0)) if i in world.cards else None
    )


@functools.lru_cache(9000)
def hex_lab(h):
    return lab(tuple(int(h[i : i + 2], 16) for i in (1, 3, 5)))


def alike(a, b):
    return sum(x * y * math.exp(-((gap(hex_lab(h), hex_lab(k)) / 0.1) ** 2)) for h, x in a for k, y in b)


def similar(cid):
    """Cards whose whole mix of colours is closest to this one."""
    me, have = card(cid), mine()
    p = palette(cid)
    if not p:
        return {"card": me, "palette": [], "cards": [], "ready": ready()["colours"]}
    show, own, scored = everywhere(have), alike(p, p), []
    for i in colour_pool():
        q = colours.get(i)
        if q and i != cid:
            scored.append((alike(p, q) / math.sqrt(own * alike(q, q)), i))
    return {
        "card": me,
        "palette": p,
        "cards": [c for c in (show(i) for _, i in sorted(scored, reverse=True)[:80]) if c],
        "ready": ready()["colours"],
    }


def by_colour(text):
    if not re.match(r"^[0-9a-fA-F]{6}$", text):
        raise NotFound()
    want = lab(tuple(int(text[i : i + 2], 16) for i in (0, 2, 4)))
    show, scored = everywhere(mine()), []
    for cid in colour_pool():
        score = sum(
            share * math.exp(-((gap(lab(tuple(int(h[i : i + 2], 16) for i in (1, 3, 5))), want) / 0.11) ** 2))
            for h, share in colours.get(cid, [])
        )
        if score > 0.1:
            scored.append((score, cid))
    return {"cards": [c for c in (show(i) for _, i in sorted(scored, reverse=True)[:120]) if c], "ready": ready()["colours"]}


# ---------- getting everything ready in the background ----------


def fill_pictures():
    """Ask the backup site for pictures the main catalogue doesn't have, one set at a time."""
    book = read("pictures.json", {"found": {}, "asked": {}})
    gaps = {}
    for c in fetch("/cards"):
        if not c.get("image") and c["id"] not in book["found"] and not POCKET.match(set_of(c)):
            gaps.setdefault(set_of(c), []).append(c)
    todo = [s for s in gaps if time.time() - book["asked"].get(s, 0) > (2 if young(s) else 30) * 86400]
    if not todo:
        return
    names = {x["id"]: x.get("name", "") for x in fetch("/sets")}
    plain = lambda i: re.sub(r"(?<=[a-z])0+(?=\d)", "", i.lower()).replace(".5", "pt5")

    def ask(path):
        time.sleep(PAUSE)
        req = urllib.request.Request(BACKUP + path, headers={"User-Agent": "home-card-gallery/1.0"})
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.load(r)["data"]

    theirs = ask("/sets?pageSize=250")
    ids, called = {x["id"].lower(): x["id"] for x in theirs}, {}
    for x in theirs:
        called.setdefault(fold(x["name"]), x["id"])
    for sid in todo:
        other = ids.get(plain(sid)) or next((called[k] for k in set_keys(names.get(sid, "")) if k in called), None)
        if other:
            try:
                got = {}
                for page in (1, 2):
                    data = ask("/cards?q=set.id:%s&pageSize=250&page=%d&select=id,name,number,images" % (urllib.parse.quote(other), page))
                    for c in data:
                        got[(fold_number(c.get("number", "")), fold_name(c.get("name")))] = c.get("images") or {}
                    if len(data) < 250:
                        break
                for c in gaps[sid]:
                    im = got.get((fold_number(c.get("localId", "")), fold_name(c.get("name"))), {})
                    if im.get("small") and im.get("large"):
                        book["found"][c["id"]] = im["small"] + "|" + im["large"]
            except Exception as e:
                print("backup pictures", sid, repr(e), flush=True)
                continue
        book["asked"][sid] = time.time()
        pictures.update(book["found"])
        save(os.path.join(DATA, "pictures.json"), book)


busy = {"now": "starting"}


def get_ready():
    while True:
        for label, job in (
            ("new cards", renew),
            ("Japanese and Chinese cards", world.update),
            ("scenes", find_scenes),
            ("card numbers", learn_shop),
            ("release dates", learn_dates),
            ("rarities", learn_rarities),
            ("pack art", learn_packs),
            ("set pictures", learn_covers),
            ("colours", learn_colours),
            ("pictures", fill_pictures),
            ("more pack art", lambda: learn_packs(4)),
            ("Japanese artists", lambda: world.learn_artists(lambda p: fetch_file("ja:" + p, True), min(0.15, PAUSE))),
            ("colours", learn_colours),
            ("tidying up", trim),
        ):
            busy["now"] = label
            try:
                job()
            except Exception as e:
                print("getting ready:", label, repr(e), flush=True)
        busy["now"] = "done"
        admin.wake.wait(12 * 3600)
        admin.wake.clear()


def renew():
    """New sets and cards arrive here, twice a day."""
    for path in ("/cards", "/sets", "/illustrators", "/rarities", query(rarity="Illustration rare")):
        name = os.path.join(CACHE, hashlib.sha256(path.encode()).hexdigest() + ".json")
        if not os.path.exists(name) or time.time() - os.path.getmtime(name) > (600 if admin.force[0] else 10 * 3600):
            fetch_file(path, True)
    admin.force[0] = False
    memory.clear()


def young(sid, days=150):
    return read("dates.json", {}).get(sid, {}).get("date", "") > (datetime.date.today() - datetime.timedelta(days)).isoformat()


def learn_colours():
    todo = [i for i in colour_pool() if i not in colours]

    def one(i):
        try:
            palette(i)
        except Exception as e:
            print("colours", i, repr(e), flush=True)

    for at in range(0, len(todo), 30):
        with ThreadPoolExecutor(3) as pool:
            list(pool.map(one, todo[at : at + 30]))
        save(os.path.join(DATA, "colours.json"), dict(colours))


def ready():
    pool = colour_pool()
    return {
        "now": busy["now"],
        "colours": [sum(i in colours for i in pool), len(pool)],
        "scenes": [len(read("scenes.json", {})), len(load_scenes())],
    }


def coverage():
    cs, gaps, names = physical(fetch("/cards")), {}, {x["id"]: x.get("name", "") for x in fetch("/sets")}
    for c in cs:
        if not c["image"]:
            n = names.get(home_set(c["id"]), "?")
            gaps[n] = gaps.get(n, 0) + 1
    return dict(
        ready(),
        gaps=sorted(gaps.items(), key=lambda x: -x[1])[:6],
        packs=len(stock()),
        jpacks=sum(k.startswith("jp_") for k in stock()),
        cpacks=sum(k.startswith("cn_") for k in stock()),
        covers={k: [sum(bool(t["cover"]) for t in set_tiles(k)), len(set_tiles(k))] for k in ("en", "jp", "cn")},
        world={k: sum(c["lang"] == k for c in list(world.cards.values())) for k in ("jp", "cn", "tw")},
        worldsets={k: len(world.newest(k)) for k in ("jp", "cn", "tw")},
        signed=sum(1 for c in list(world.cards.values()) if c["lang"] == "jp" and c["artist"]),
        numbers=len(codes),
        photos=len(photos),
        cards=len(cs),
        sets=len(all_sets()),
        pictured=sum(1 for c in cs if c["image"]),
        backup=len(pictures),
    )


# ---------- card numbers, pack art and more pictures, from TCGplayer's catalogue ----------

shop = read("shop.json", {"groups": {}})
codes, photos, lists = {}, {}, {}


def use_shop():
    """Put what was learned to work: exact numbers, and pictures nobody else had."""
    for g in list(shop["groups"].values()):
        codes.update(g.get("codes", {}))
        photos.update(g.get("photos", {}))
    for c in fetch("/cards") if photos else []:
        if not c.get("image") and c["id"] in photos:
            pictures.setdefault(c["id"], "|".join(photo(c["id"])))


def photo(cid):
    """TCGplayer's own photo of a card: (small, large)."""
    base = shop.get("cdn", "https://tcgplayer-cdn.tcgplayer.com/product/") + str(photos[cid])
    return base + "_400w.jpg", base + "_in_1000x1000.jpg"


def spare(cid, size, n):
    """Where else to look when a card's usual picture is missing or its link is dead."""
    found = ([photo(cid)] if cid in photos else []) + ([tuple(pictures[cid].split("|"))] if "|" in pictures.get(cid, "") else [])
    found = list(dict.fromkeys(found))
    if n >= len(found):
        raise NotFound()
    return found[n][0 if size == "low" else 1]


def code_of(cid):
    """The number as printed on the card and used by Collectr and TCGplayer, such as 203/191."""
    if cid in codes:
        return codes[cid]
    if "worked" not in lists or time.time() - lists["worked"][0] > 3600:
        out, count, years = {}, {x["id"]: (x.get("cardCount") or {}).get("official") or 0 for x in fetch("/sets")}, read("dates.json", {})
        groups = {}
        for c in fetch("/cards"):
            groups.setdefault(set_of(c), []).append((c["id"], str(c.get("localId", ""))))
        for sid, cs in groups.items():
            tops = {}
            for _, n in cs:
                m = re.match(r"^([A-Z]+)(\d+)$", n)
                if m and int(m.group(2)) > tops.get(m.group(1), (0, ""))[0]:
                    tops[m.group(1)] = (int(m.group(2)), n)
            for i, n in cs:
                m = re.match(r"^([A-Z]+)\d+$", n)
                if n.isdigit() and count.get(sid):
                    wide = 3 if len(n) == 3 or years.get(sid, {}).get("date", "") >= "2020" else 0
                    out[i] = n.zfill(wide) + "/" + str(count[sid]).zfill(wide)
                elif m and count.get(sid):
                    out[i] = n + "/" + tops[m.group(1)][1]  # TG01/TG30
                else:
                    out[i] = n
        lists["worked"] = (time.time(), out)
    return lists["worked"][1].get(cid, "")


def shop_get(path, base=None):
    time.sleep(min(0.3, PAUSE))
    with urllib.request.urlopen(urllib.request.Request((base or SHOP) + path, headers=AGENT), timeout=60) as r:
        return json.load(r)["results"]


PACK_NO = re.compile(
    r"code card|case|bundle|box|blister|jumbo|set of|lot of|display|carton|half|checklane|collection|dollar|\b\d+[- ]card|sleeved|art pack|tin\b|league|prerelease|build",
    re.I,
)


def learn_shop():
    """Match each TCGplayer group to a set by its actual cards, not its name, because the names differ."""
    if time.time() - shop.get("at", 0) < 86400:
        return
    index = {}
    for c in fetch("/cards"):
        if not POCKET.match(set_of(c)):
            index.setdefault((fold_number(c.get("localId", "")), fold_name(c.get("name"))), []).append(c["id"])
    groups = shop_get("/groups")
    settle(groups)
    soon = (datetime.date.today() - datetime.timedelta(90)).isoformat()
    shop["coming"] = {
        "en": [
            [g["name"], str(g.get("publishedOn") or "")[:10], g["groupId"]]
            for g in groups
            if str(g.get("publishedOn") or "") > soon and not g.get("isSupplemental")
        ]
    }
    for n, g in enumerate(groups):
        key, old = str(g["groupId"]), shop["groups"].get(str(g["groupId"]))
        young = str(g.get("publishedOn", ""))[:10] > (datetime.date.today() - datetime.timedelta(150)).isoformat()
        if old and time.time() - old["at"] < (2 if young else 60) * 86400:
            continue
        try:
            products = shop_get("/%s/products" % key)
        except Exception as e:
            print("shop", g.get("name"), repr(e), flush=True)
            continue
        cards, packs, tally = [], [], {}
        for x in products:
            number = next((d["value"] for d in x.get("extendedData", []) if d.get("name") == "Number"), "")
            url = re.sub(r"_(200w|400w|in_1000x1000)\.jpg$", "", x.get("imageUrl") or "")
            if number:
                ids = index.get((fold_number(number), fold_name(x["name"])), [])
                cards.append((ids, number, url))
                for sid in {home_set(i) for i in ids}:
                    tally[sid] = tally.get(sid, 0) + 1
            elif re.search(r"booster pack", x["name"], re.I) and not PACK_NO.search(x["name"]) and url.startswith("http"):
                packs.append(url)
        best = max(tally, key=tally.get, default="")
        entry = {"at": time.time(), "name": g.get("name", ""), "sid": "", "packs": packs, "boxes": boxes(products)}
        ours = {sid for sid, k in tally.items() if k >= max(3, 0.5 * len(cards))}  # galleries can be listed twice
        if ours:
            hits = [(i, num, url) for ids, num, url in cards for i in ids if home_set(i) in ours]
            entry.update(
                sid=best,
                codes={i: num for i, num, _ in hits},
                photos={i: url.rsplit("/", 1)[-1] for i, _, url in hits if url.startswith("http")},
            )
            shop["cdn"] = next(
                (url.rsplit("/", 1)[0] + "/" for _, _, url in hits if url.startswith("http")),
                shop.get("cdn", "https://tcgplayer-cdn.tcgplayer.com/product/"),
            )
        shop["groups"][key] = entry
        if n % 20 == 19:
            save(os.path.join(DATA, "shop.json"), shop)
    try:
        learn_shop_jp(soon)
    except Exception as e:
        print("shop, Japan", repr(e), flush=True)
    shop["at"] = time.time()
    save(os.path.join(DATA, "shop.json"), shop)
    use_shop()


def learn_shop_jp(soon):
    """Booster pack photos for Japanese sets. The card list already uses this shop's own set numbers, so nothing has to be guessed."""
    base = SHOP.rsplit("/", 1)[0] + "/85"
    groups = shop_get("/groups", base)
    settle(groups)
    shop["coming"]["jp"] = [
        [g["name"], str(g.get("publishedOn") or "")[:10], g["groupId"]]
        for g in groups
        if str(g.get("publishedOn") or "") > soon and not g.get("isSupplemental")
    ]
    for n, g in enumerate(groups):
        sid = "jp_%s" % g["groupId"]
        old, s = shop["groups"].get(sid), world.sets.get(sid)
        if not s or len(s["cards"]) < 40 or old and time.time() - old["at"] < (6 if s["date"] > soon else 90) * 86400:
            continue
        try:
            products = shop_get("/%s/products" % g["groupId"], base)
        except Exception as e:
            print("shop, Japan", g.get("name"), repr(e), flush=True)
            continue
        packs = []
        for x in products:
            url = re.sub(r"_(200w|400w|in_1000x1000)\.jpg$", "", x.get("imageUrl") or "")
            if (
                re.search(r"booster pack", x["name"], re.I)
                and not any(d.get("name") == "Number" for d in x.get("extendedData", []))
                and not re.search(r"code card|\bcase\b|\bbox\b|bundle|blister|jumbo|set of|display", x["name"], re.I)
                and url.startswith("http")
            ):
                packs.append(url)
        shop["groups"][sid] = {"at": time.time(), "name": g.get("name", ""), "sid": sid, "packs": packs, "boxes": boxes(products)}
        if n % 30 == 29:
            save(os.path.join(DATA, "shop.json"), shop)


BOXES = [
    re.compile(p, re.I)
    for p in (
        r"booster pack",
        r"booster box|booster display",
        r"elite trainer box",
        r"theme deck|starter|battle deck|deck",
        r"\bbox\b|\btin\b|collection|\bset\b|bundle|blister|pack",
    )
]


def boxes(products):
    """Photos of what a set was sold in, for sets that never had a pack."""
    out = []
    for x in products:
        if any(d.get("name") == "Number" for d in x.get("extendedData", [])) or re.search(
            r"code card|\bcase\b|jumbo|sleeves|playmat|binder", x["name"], re.I
        ):
            continue
        url = re.sub(r"_(200w|400w|in_1000x1000)\.jpg$", "", x.get("imageUrl") or "")
        rank = next((n for n, p in enumerate(BOXES) if p.search(x["name"])), None)
        if rank is not None and url.startswith("http"):
            out.append((rank, len(x["name"]), url))
    return [u for _, _, u in sorted(out)][:3]


def lift(raw):
    """A product photo without its plain background, for the set pages. Photos that are already cut out are only trimmed."""
    im = Image.open(io.BytesIO(raw))
    im.load()
    if im.width < 90 or im.height < 90:
        return None
    im = im.convert("RGBA")
    im.thumbnail((520, 620))
    if im.getchannel("A").getextrema()[0] > 200:
        flat = Image.new("RGB", (im.width + 8, im.height + 8), im.getpixel((1, 1))[:3])
        flat.paste(im.convert("RGB"), (4, 4))
        if min(flat.getpixel((0, 0))) > 215:
            work = flat.copy()
            ImageDraw.floodfill(work, (0, 0), (255, 0, 254), thresh=36)
            mask = ImageChops.difference(work, Image.new("RGB", work.size, (255, 0, 254))).convert("L").point(lambda v: 255 if v else 0)
            mask = mask.filter(ImageFilter.MedianFilter(3)).filter(ImageFilter.MinFilter(3)).filter(ImageFilter.GaussianBlur(0.6))
            flat.putalpha(mask)
        im = flat.convert("RGBA")
    edge = im.getchannel("A").point(lambda v: 255 if v > 60 else 0).getbbox()
    if not edge or edge[2] - edge[0] < 60 or edge[3] - edge[1] < 60:
        return None
    return im.crop(edge)


def parent(sid, names, by):
    """Trainer Galleries and the like came in another set's packs."""
    short = re.sub(
        r"\s+(Trainer Gallery|Galarian Gallery|Classic Collection|Shiny Vault|Radiant Collection|Unown Collection|Energy)$", "", names[sid]
    )
    if short == names[sid]:
        return ""
    return by.get(fold(short)) or by.get(fold(short + " Celebration")) or ""


def learn_covers():
    """One product picture for every set in every language: its pack, or else the box or deck it came in."""
    if Image is None:
        return
    book, art = read("covers.json", {"sets": {}, "tried": {}}), stock()
    packs = read("packart.json", {"sets": {}, "tried": {}})
    english = [x["id"] for x in fetch("/sets") if not POCKET.match(x["id"])]
    byset = {g["sid"]: (k, g) for k, g in shop["groups"].items() if g.get("sid")}

    def pictures_of(sid):
        if sid.startswith("cn_"):
            url = world.cover_of(sid)
            return [url] if url else []
        key, g = byset.get(sid, (sid[3:] if sid.startswith("jp_") else "", None))
        if g is None and not key:
            return []
        if g is None or "boxes" not in g:
            base = SHOP.rsplit("/", 1)[0] + "/85" if sid.startswith("jp_") else None
            found = boxes(shop_get("/%s/products" % key.replace("jp_", ""), base))
            g = g if g is not None else shop["groups"].setdefault(sid, {"at": time.time(), "name": "", "sid": sid, "packs": []})
            g["boxes"] = found
        return [u + "_in_1000x1000.jpg" for u in g["boxes"]] + [u + "_400w.jpg" for u in g["boxes"]]

    todo = [
        i
        for i in english + [s["id"] for k in ("jp", "cn") for s in world.newest(k)]
        if i not in art and i not in book["sets"] and time.time() - book["tried"].get(i, 0) > (3 if young(i) else 30) * 86400
    ]
    for n, sid in enumerate(todo):
        try:
            for url in pictures_of(sid):
                try:
                    time.sleep(min(0.1, PAUSE))
                    with urllib.request.urlopen(urllib.request.Request(url, headers=AGENT), timeout=40) as r:
                        im = lift(r.read(9_000_000))
                except urllib.error.HTTPError:
                    continue
                if im is None:
                    continue
                name = re.sub(r"[^A-Za-z0-9.]", "_", sid) + ".webp"
                booster = (
                    sid.startswith("cn_")
                    and re.search(r"^(补充包|强化包|宝石包 VOL|收集啦151 [旅望惊聚])", world.sets[sid]["native"])
                    and 0.4 < im.width / im.height < 0.74
                )
                im.save(os.path.join(PACKART if booster else COVERS, name), "WEBP", quality=88)
                if booster:
                    packs["sets"].setdefault(sid, []).append([name, im.width, im.height])
                    save(os.path.join(DATA, "packart.json"), packs)
                else:
                    book["sets"][sid] = [name, im.width, im.height]
                break
            book["tried"][sid] = time.time()
        except Exception as e:
            print("cover", sid, repr(e), flush=True)
        if n % 25 == 24:
            save(os.path.join(DATA, "covers.json"), book)
            save(os.path.join(DATA, "shop.json"), shop)
    save(os.path.join(DATA, "covers.json"), book)
    save(os.path.join(DATA, "shop.json"), shop)
    memory.pop("tiles", None)


def set_tiles(lang):
    """Every set, newest first, each drawn the same way whatever language it is in."""
    book, art = read("covers.json", {"sets": {}}), stock()
    stamp = (len(book["sets"]), len(art), len(world.sets), len(fetch("/cards")))
    saved = memory.get("tiles", (None, {}))
    if saved[0] != stamp:
        saved = memory["tiles"] = (stamp, {})
    if lang in saved[1]:
        return saved[1][lang]

    def cover(*ids):
        for i in ids:
            if art.get(i):
                f, w, h = art[i][0]
                return {"src": "/packart/" + f, "w": w, "h": h}
            if book["sets"].get(i):
                f, w, h = book["sets"][i]
                return {"src": "/covers/" + f, "w": w, "h": h}
        return None

    out = []
    if lang == "en":
        rare, dates, groups = read("rarities.json", {}), read("dates.json", {}), {}
        names = {x["id"]: x.get("name", "") for x in fetch("/sets")}
        by = {fold(n): i for i, n in names.items()}
        for c in physical(fetch("/cards")):
            groups.setdefault(home_set(c["id"]), []).append(c)
        for x in all_sets():
            i = x["id"]
            own = cover(i, parent(i, names, by))
            best = (
                None
                if own
                else max(groups.get(i, [None]), key=lambda c: (bool(c and c["image"]), tier(rare.get(c["id"])) if c else 0), default=None)
            )
            out.append(
                {
                    "id": i,
                    "lang": "en",
                    "name": x["name"],
                    "year": dates.get(i, {}).get("date", "")[:4],
                    "count": x["count"],
                    "cover": own,
                    "card": best,
                }
            )
    else:
        for k in {"jp": ["jp"], "cn": ["cn", "tw"]}.get(lang, []):
            for t in world.newest(k):
                own = cover(t["id"], t.get("twin", ""))
                best = (
                    None
                    if own
                    else world.brief(
                        world.cards[
                            max(
                                t["cards"],
                                key=lambda i: (
                                    bool(world.image(world.cards[i])),
                                    tier(world.cards[i]["rarity"]),
                                    world.cards[i]["rarity"] in world.ART,
                                    not world.cards[i]["copy"],
                                ),
                            )
                        ]
                    )
                )
                out.append(
                    {
                        "id": t["id"],
                        "lang": k,
                        "name": t["name"],
                        "year": t["date"][:4],
                        "count": len(t["cards"]),
                        "cover": own,
                        "card": best,
                    }
                )
    saved[1][lang] = out
    return out


def cut_out(raw):
    """Take a pack photo off its white background. Returns None if it isn't a single upright pack."""
    im = Image.open(io.BytesIO(raw)).convert("RGB")
    if im.height < 250:
        return None
    im.thumbnail((760, 1000))
    room = Image.new("RGB", (im.width + 8, im.height + 8), "white")
    room.paste(im, (4, 4))
    work = room.copy()
    ImageDraw.floodfill(work, (0, 0), (255, 0, 254), thresh=42)
    mask = ImageChops.difference(work, Image.new("RGB", work.size, (255, 0, 254))).convert("L").point(lambda v: 255 if v else 0)
    mask = mask.filter(ImageFilter.MedianFilter(5)).filter(ImageFilter.MinFilter(3)).filter(ImageFilter.GaussianBlur(0.7))
    edge = mask.point(lambda v: 255 if v > 128 else 0).getbbox()
    if not edge or not 0.4 < (edge[2] - edge[0]) / (edge[3] - edge[1]) < 0.74 or edge[3] - edge[1] < 240:
        return None
    room.putalpha(mask)
    return room.crop(edge)


def stock():
    """Pack pictures that are ready: {set id: [file, ...]}"""
    return {k: v for k, v in read("packart.json", {}).get("sets", {}).items() if v}


def learn_packs(most=1):
    if Image is None:
        return
    book = read("packart.json", {"sets": {}, "tried": {}})
    want = {}
    for g in shop["groups"].values():
        if g.get("sid"):
            want.setdefault(g["sid"], []).extend(g["packs"])
    for sid, urls in want.items():
        for url in dict.fromkeys(urls):
            if len(book["sets"].get(sid, [])) >= most:
                break
            if time.time() - book["tried"].get(url, 0) < 60 * 86400:
                continue
            for size in ("_in_1000x1000.jpg", "_400w.jpg", "_200w.jpg"):
                try:
                    time.sleep(min(0.2, PAUSE))
                    with urllib.request.urlopen(urllib.request.Request(url + size, headers=AGENT), timeout=40) as r:
                        art = cut_out(r.read(9_000_000))
                except Exception as e:
                    print("pack art", sid, url + size, repr(e), flush=True)
                    continue
                if art:
                    name = "%s-%s.webp" % (re.sub(r"[^A-Za-z0-9.]", "_", sid), url.rsplit("/", 1)[-1])
                    art.save(os.path.join(PACKART, name), "WEBP", quality=90)
                    book["sets"].setdefault(sid, []).append([name, art.width, art.height])
                break
            book["tried"][url] = time.time()
        save(os.path.join(DATA, "packart.json"), book)


def learn_dates():
    book = read("dates.json", {})
    for x in fetch("/sets"):
        if x["id"] not in book and not POCKET.match(x["id"]):
            try:
                d = fetch("/sets/" + urllib.parse.quote(x["id"], safe=""))
                book[x["id"]] = {"date": d.get("releaseDate") or "", "code": (d.get("abbreviation") or {}).get("official") or ""}
            except Exception as e:
                print("dates", x["id"], repr(e), flush=True)
    save(os.path.join(DATA, "dates.json"), book)
    lists.pop("worked", None)


# ---------- artists ----------

NOT_NAMES = re.compile(
    r"\b(ex|gx|v|vmax|vstar|v-union|break|legend|star|lv\.? ?x|prime|m|mega|alolan|galarian|hisuian|paldean|radiant|shining|dark|light|delta species|tag team)\b|[\u2605\u2606\u03b4]|\S+['\u2019]s\b",
    re.I,
)


def person(name):
    """Career facts worked out from the catalogue. The biography is fetched separately because it can be slow."""
    cs, dates, rare = fetch(query(illustrator="eq:" + name)), read("dates.json", {}), read("rarities.json", {})
    cs = [c for c in cs if "/tcgp/" not in (c.get("image") or "") and not POCKET.match(set_of(c))] if isinstance(cs, list) else []
    far = {
        k: [
            world.brief(c)
            for c in sorted(
                (world.cards[i] for i in world.artists.get(name, []) if i in world.cards),
                key=lambda c: world.sets[c["set"]]["date"],
                reverse=True,
            )
            if c["lang"] == k
        ]
        for k in ("jp", "cn")
    }
    if not cs:
        if not far["jp"] and not far["cn"]:
            raise NotFound()
        both = far["jp"] + far["cn"]
        return {
            "name": name,
            "cards": len(both),
            "sets": len({world.cards[c["id"]]["set"] for c in both}),
            "from": "",
            "to": "",
            "first": None,
            "latest": None,
            "known": [],
            "chase": 0,
            "subjects": [],
            "more": far,
        }
    names = {x["id"]: x.get("name", "") for x in fetch("/sets")}
    when = lambda c: dates.get(set_of(c), {}).get("date", "")
    proper = [c for c in cs if when(c) and "promo" not in names.get(set_of(c), "").lower()] or [c for c in cs if when(c)]
    proper.sort(key=lambda c: (when(c), len(str(c.get("localId"))), str(c.get("localId"))))
    tell = lambda c: dict(brief(c), set=names.get(set_of(c), ""), year=when(c)[:4])
    subjects = {}
    for c in cs:
        n = " ".join(NOT_NAMES.sub(" ", re.sub(r"\(.*?\)", " ", c.get("name", ""))).split())
        if len(n) > 2 and "energy" not in n.lower() and "&" not in n:
            subjects[n] = subjects.get(n, 0) + 1
    top = sorted((c for c in cs if c.get("image") or c["id"] in pictures), key=lambda c: (tier(rare.get(c["id"])), when(c)), reverse=True)
    known, seen = [], set()
    for c in top:
        if fold_name(c.get("name")) not in seen and tier(rare.get(c["id"])) >= 2:
            seen.add(fold_name(c.get("name")))
            known.append(tell(c))
    return {
        "name": name,
        "cards": len(cs),
        "sets": len({set_of(c) for c in cs}),
        "from": when(proper[0])[:4] if proper else "",
        "to": when(proper[-1])[:4] if proper else "",
        "first": tell(proper[0]) if proper else None,
        "latest": tell(proper[-1]) if proper else None,
        "known": known[:10],
        "chase": sum(tier(rare.get(c["id"])) >= 4 for c in cs),
        "more": far,
        "subjects": [[n, k] for n, k in sorted(subjects.items(), key=lambda x: (-x[1], x[0]))[:6] if k > 1],
    }


class Page(html.parser.HTMLParser):
    """Pulls paragraphs, list items and outside links out of a wiki article, section by section."""

    SKIP = ("table", "style", "script", "figure", "sup", "nav", "aside")

    def __init__(self):
        super().__init__()
        self.on, self.skip, self.section, self.mode, self.text, self.href = 0, 0, "", "", [], None
        self.out, self.links, self.label = {"": []}, [], []

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "div":
            if self.on:
                self.on += 1
            elif "mw-parser-output" in (a.get("class") or ""):
                self.on = 1
        if not self.on:
            return
        if tag in self.SKIP:
            self.skip += 1
        elif not self.skip and tag in ("p", "li", "h2", "h3"):
            self.mode, self.text = tag, []
        if tag == "a" and not self.skip and "external" in (a.get("class") or ""):
            self.href, self.label = a.get("href") or "", []

    def handle_endtag(self, tag):
        if not self.on:
            return
        if tag == "div":
            self.on -= 1
        if tag in self.SKIP:
            self.skip = max(0, self.skip - 1)
        elif not self.skip and tag == self.mode:
            text = " ".join("".join(self.text).split())
            text = re.sub(r"\s*\[\s*edit\s*\]", "", text)
            if tag in ("h2", "h3"):
                self.section = text.lower()
                self.out.setdefault(self.section, [])
            elif text:
                self.out[self.section].append((tag, text))
            self.mode = ""
        if tag == "a" and self.href is not None:
            self.links.append((self.section, " ".join("".join(self.label).split()), self.href))
            self.href = None

    def handle_data(self, data):
        if self.on and not self.skip:
            if self.mode:
                self.text.append(data)
            if self.href is not None:
                self.label.append(data)


PLACES = [
    ("instagram.com", "Instagram"),
    ("twitter.com", "X"),
    ("x.com", "X"),
    ("bsky.app", "Bluesky"),
    ("pixiv.net", "Pixiv"),
    ("youtube.com", "YouTube"),
    ("tumblr.com", "Tumblr"),
    ("facebook.com", "Facebook"),
    ("behance.net", "Behance"),
    ("artstation.com", "ArtStation"),
    ("threads.net", "Threads"),
    ("threads.com", "Threads"),
    ("tiktok.com", "TikTok"),
    ("weibo.com", "Weibo"),
    ("deviantart.com", "DeviantArt"),
    ("linkedin.com", "LinkedIn"),
    ("note.com", "note"),
    ("skeb.jp", "Skeb"),
    ("booth.pm", "BOOTH shop"),
    ("wikipedia.org", "Wikipedia"),
]


def socials(links, name):
    out = []
    for section, label, href in links:
        u = urllib.parse.urlsplit("https:" + href if href.startswith("//") else href)
        host = re.sub(r"^(www|m|mobile|en|ja)\.", "", (u.hostname or "").lower())
        if "external" not in section or u.scheme not in ("http", "https") or not host or "archive.org" in host or "bulbagarden" in host:
            continue
        kind = next((n for h, n in PLACES if host == h or host.endswith("." + h)), None)
        kind = kind or (
            "Website" if re.search(r"site|page|blog|portfolio|home", label, re.I) or fold(name) in fold(host) else label[:40] or host
        )
        if u.geturl() not in [x["url"] for x in out]:
            again = sum(x["name"].split(" (")[0] == kind for x in out)
            out.append({"name": kind + (" (%d)" % (again + 1) if again else ""), "url": u.geturl()})
    return out[:10]


def bio(name):
    """One article, fetched when someone opens that artist, then kept for two months."""
    key = os.path.join("cache", "bio-" + hashlib.sha256(name.encode()).hexdigest()[:24] + ".json")
    old = read(key, None)
    if old and time.time() - old["at"] < (60 if old.get("text") else 7) * 86400:
        return old
    out = {"at": time.time(), "text": [], "links": [], "trivia": [], "url": ""}
    for title in dict.fromkeys((name, name.title() if name.isupper() or name.islower() else name)):
        url = WIKI + urllib.parse.quote(title.replace(" ", "_"))
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=dict(AGENT, Accept="text/html")), timeout=25) as r:
                text = r.read(6_000_000).decode("utf-8", "replace")
        except urllib.error.HTTPError as e:
            if e.code == 404:
                continue
            raise
        page = Page()
        page.feed(text)
        lead = [t for k, t in page.out[""] if k == "p"]
        if not re.search(r"illustrat|artist|designer|studio", " ".join(lead), re.I):
            continue  # a page about something else with the same name
        size, keep = 0, []
        for t in lead:
            if size + len(t) > 1100 and keep:
                break
            keep.append(t)
            size += len(t)
        out.update(text=keep, url=url, links=socials(page.links, name), trivia=[t for k, t in page.out.get("trivia", []) if k == "li"][:3])
        break
    save(os.path.join(DATA, key), out)
    return out


# ---------- packs ----------


def learn_rarities():
    """Which rarity each card is, taken from the catalogue's own lists."""
    book = {}
    for r in fetch("/rarities"):
        if isinstance(r, str):
            for c in fetch(query(rarity="eq:" + r)):
                book[c["id"]] = r
    if book:
        save(os.path.join(DATA, "rarities.json"), book)


def tier(r):
    """0 common, 1 uncommon, 2 rare, 3 very rare, 4 the ones people chase."""
    r = (r or "").lower()
    if r in ("", "none", "common"):
        return 0
    if r == "uncommon":
        return 1
    if any(k in r for k in ("illustration", "secret", "hyper", "special", "crown", "gold", "rainbow")):
        return 4
    if r in ("art rare", "character rare", "character super rare", "ultra rare uncommon") or "shiny secret" in r:
        return 4
    return 2 if r in ("rare", "rare holo", "holo rare", "promo", "classic collection") else 3


def new_pack():
    """Ten cards from one random set, all from that set's own list, best saved for last."""
    s, art = read("packs.json", {}), stock()
    if s.get("sealed") and s["sealed"].get("art"):
        return s["sealed"]
    if not art:
        raise Problem("The packs are still being stocked. Try again in a few minutes.")
    groups, rare = {}, read("rarities.json", {})
    for c in physical(fetch("/cards")):
        if c["image"]:
            groups.setdefault(home_set(c["id"]), []).append(c)
    names = {x["id"]: x for x in fetch("/sets")}
    for sid in art:
        if sid in world.sets:  # Japanese packs: only the ordinary printing of each card
            x = world.sets[sid]
            names[sid] = {"id": sid, "name": x["name"], "cardCount": {"official": x["official"], "total": 0}}
            groups[sid] = [world.brief(world.cards[i]) for i in world.packable(sid)]
            rare.update({i: world.cards[i]["rarity"] for i in x["cards"]})
            if sum(tier(world.cards[i]["rarity"]) >= 2 for i in x["cards"]) < 6:
                groups[sid] = []
    fit = [
        i
        for i, cs in groups.items()
        if i in art
        and i in names
        and len(cs) >= 20
        and "promo" not in names[i].get("name", "").lower()
        and (names[i].get("cardCount") or {}).get("official")
        and len(cs) >= 0.7 * (names[i]["cardCount"].get("total") or 1)
    ]
    fresh = [i for i in fit if i not in s.get("lately", [])]
    if not fit:
        raise NotFound()
    pool = fresh or fit
    kinds = {}
    for i in pool:
        kinds.setdefault(i[:2] if i in world.sets else "en", []).append(i)
    odds = admin.read()["mix"]
    if not sum(odds[k] for k in kinds):
        odds = dict.fromkeys(odds, 1)
    sid = random.choice(kinds[random.choices(list(kinds), [odds[k] for k in kinds])[0]])
    main = names[sid]["cardCount"]["official"]
    tiers = {n: [] for n in range(5)}
    for c in groups[sid]:
        beyond = c["number"].isdigit() and int(c["number"]) > main  # secret rares are numbered past the end of the set
        tiers[max(tier(rare.get(c["id"])), 4 if beyond and c["id"] not in rare else 0)].append(c)
    best = random.choices((2, 3, 4), (45, 33, 22))[0]
    best = next((n for n in (best, 3, 2, 4, 1, 0) if tiers[n]), 0)
    picks, used = [], set()
    for want in [0] * 5 + [1] * 3 + [2, best]:
        order = sorted(range(5), key=lambda n: (abs(n - want), n))
        left = next(([c for c in tiers[n] if c["id"] not in used] for n in order if any(c["id"] not in used for c in tiers[n])), None)
        if left:
            c = random.choice(left)
            used.add(c["id"])
            picks.append(c)
    level = {c["id"]: n for n, cs in tiers.items() for c in cs}
    picks.sort(key=lambda c: level[c["id"]])
    got = s.get("got", {})
    year = (
        world.sets[sid]["date"][:4]
        if sid in world.sets
        else str(fetch("/sets/" + urllib.parse.quote(sid, safe="")).get("releaseDate") or "")[:4]
    )
    file, w, h = random.choice(art[sid])
    pack = {
        "id": "%d" % (time.time() * 1000),
        "art": {"src": "/packart/" + file, "w": w, "h": h},
        "set": {
            "id": sid,
            "name": names[sid].get("name", ""),
            "logo": names[sid].get("logo"),
            "year": year,
            "lang": sid[:2] if sid in world.sets else "",
        },
        "cards": [dict(card(c["id"]), tier=level[c["id"]], new=c["id"] not in got) for c in picks],
    }
    with lock:
        s = read("packs.json", {})
        if s.get("sealed") and s["sealed"].get("art"):
            return s["sealed"]
        s["sealed"], s["lately"] = pack, (s.get("lately", []) + [sid])[-min(15, len(fit) // 2) :] if len(fit) > 1 else []
        save(os.path.join(DATA, "packs.json"), s)
    return pack


def shelf():
    """A few pack photos to dress the Packs page."""
    names = {x["id"]: x.get("name", "") for x in fetch("/sets")}
    art = [(sid, a) for sid, arts in stock().items() if "promo" not in names.get(sid, "").lower() for a in arts]
    return [{"src": "/packart/" + a[0], "w": a[1], "h": a[2]} for _, a in random.sample(art, min(9, len(art)))]


def home_set(cid):
    if world.is_ours(cid):
        return world.cards[cid]["set"] if cid in world.cards else ""
    if "homes" not in memory or time.time() - memory["homes"][0] > 3600:
        memory["homes"] = (time.time(), {c["id"]: set_of(c) for c in fetch("/cards")})
    return memory["homes"][1].get(cid, "")


def open_pack(body):
    """Counts the cards once, however many times the page asks."""
    with lock:
        s = read("packs.json", {})
        pack = s.get("sealed")
        if pack and pack["id"] == str(body.get("id")):
            got = s.setdefault("got", {})
            for c in pack["cards"]:
                got[c["id"]] = got.get(c["id"], 0) + 1
            s["recent"] = ([c["id"] for c in reversed(pack["cards"])] + s.get("recent", []))[:120]
            s["opened"], s["sealed"] = s.get("opened", 0) + 1, None
            save(os.path.join(DATA, "packs.json"), s)
    return binder()


def reset_packs(body):
    """Empties the pack collection. The old one is set aside on the server, in case it was a mistake."""
    if body.get("sure") is not True:
        raise Problem("Nothing was reset.")
    with lock:
        path = os.path.join(DATA, "packs.json")
        if os.path.exists(path):
            os.replace(path, os.path.join(DATA, "packs-before-reset-%d.json" % (time.time() * 1000)))
    return binder()


def pack_of(sid):
    art = stock().get(sid)
    return "/packart/" + art[0][0] if art else None


def binder():
    s = read("packs.json", {})
    got, tally = s.get("got", {}), {}
    for i in got:
        tally[home_set(i)] = tally.get(home_set(i), 0) + 1
    show = everywhere()
    sets = [
        {
            "id": i,
            "name": world.sets[i]["name"],
            "logo": None,
            "cover": pack_of(i),
            "lang": world.sets[i]["lang"],
            "have": n,
            "of": max(n, len(world.packable(i))),
            "extra": 0,
        }
        for i, n in tally.items()
        if i in world.sets
    ]
    sets += [
        {
            "id": x["id"],
            "name": x.get("name", ""),
            "logo": x.get("logo"),
            "cover": pack_of(x["id"]),
            "have": tally[x["id"]],
            "of": max(tally[x["id"]], (x.get("cardCount") or {}).get("total", 0)),
            "extra": 0,
        }
        for x in fetch("/sets")
        if x["id"] in tally
    ]
    return {
        "cards": len(got),
        "copies": sum(got.values()),
        "packs": s.get("opened", 0),
        "total": len(physical(fetch("/cards"))) + sum(c["lang"] in ("jp", "cn") and not c["copy"] for c in list(world.cards.values())),
        "sets": sorted(sets, key=lambda x: (-x["have"] / max(1, x["of"]), x["name"])),
        "recent": [c for c in map(show, dict.fromkeys(s.get("recent", []))) if c],
    }


def binder_set(sid):
    x, got = one_set(sid), read("packs.json", {}).get("got", {})
    if world.is_ours(sid):
        fits = set(world.packable(sid))
        x["cards"] = [c for c in x["cards"] if c["id"] in fits or c["id"] in got]
    for c in x["cards"]:
        c["have"] = got.get(c["id"], 0)
    n = sum(1 for c in x["cards"] if c["have"])
    return dict(x, have=n, of=len(x["cards"]), extra=0)


# ---------- notes that come with a card ----------


def give(body):
    c = card(str(body["id"]))
    with lock:
        s = load_state()
        s["gifts"] = [g for g in s["gifts"] if g["id"] != c["id"]]
        if body.get("on", True):
            s["gifts"].append({"id": c["id"], "name": c["name"], "image": c["image"], "note": str(body.get("note", ""))[:300]})
        save(STATE, s)
    if body.get("on", True):
        threading.Thread(target=alerts.gift, daemon=True).start()
    return s["gifts"]


def saved_things():
    """Everything the two of them put in themselves. No private names or keys."""
    return {
        "loved": load_state(),
        "packs": read("packs.json", {}),
        "tracked": track.all(),
        "stores": stores.read()["stores"],
        "real cards": dict(owned(), ticked=read("have.json", {})),
        "settings": admin.read(),
        "painting": paint.read(),
        "wanted and binder pages": plans.read(),
    }


def office():
    """How the gallery is doing, for the admin page."""
    size = sum(os.path.getsize(os.path.join(at, n)) for at, _, ns in os.walk(DATA) for n in ns if os.path.exists(os.path.join(at, n)))
    list_ = os.path.join(CACHE, hashlib.sha256(b"/cards").hexdigest() + ".json")
    p = read("packs.json", {})
    return dict(
        admin.read(),
        health={
            "now": busy["now"],
            "since": admin.began,
            "clock": time.time(),
            "fresh": os.path.getmtime(list_) if os.path.exists(list_) else 0,
            "cards": len(physical(fetch("/cards"))),
            "abroad": len(world.cards),
            "sets": len(fetch("/sets")),
            "size": size,
            "edge": paint.helper_state(),
            "free": shutil.disk_usage(DATA).free,
            "loved": len(load_state()["loved"]),
            "opened": p.get("opened", 0) if isinstance(p, dict) else 0,
            "tracked": len(track.all()),
            "alerts": alerts.load()["on"],
            "bad": alerts.load()["bad"],
            "log": list(admin.log)[::-1],
        },
        stores=stores.everyone(),
    )


def office_change(body):
    try:
        if body.get("run") == "cards":
            if busy["now"] != "done":
                raise ValueError("It's already working on it: " + busy["now"] + ".")
            admin.force[0] = True
            admin.wake.set()
        elif "buzz" in body:
            text = " ".join(str(body["buzz"]).split())[:200]
            if not text:
                raise ValueError("Write something first.")
            alerts.note(text)
        elif "store" in body:
            stores.edit(str(body["store"].get("host", "")), body["store"])
        else:
            admin.change(body)
    except (ValueError, TypeError, KeyError, AttributeError) as e:
        raise Problem(str(e) if isinstance(e, ValueError) else "That didn't make sense.")
    return office()


canvases = {}


def canvas_art(cid):
    """The largest clean picture of a card, from this server, so the page may read its colours."""
    if cid in canvases:
        return canvases[cid]
    c, places = card(cid), []
    if cid.startswith("my_"):
        return paint.picture(cid + ".jpg")
    if (c["image"] or "").startswith("/pic/"):
        places.append(lambda: world.raw_picture(cid))
    elif c["image"]:
        parts = c["image"].split("|")
        places += [
            lambda u=u: fetch_picture(u) for u in ([parts[1]] if len(parts) == 2 else [c["image"] + "/high.png", c["image"] + "/high.webp"])
        ]
    for n in (0, 1):
        try:
            places.append(lambda u=spare(cid, "high", n): fetch_picture(u))
        except NotFound:
            break
    for place in places:
        try:
            body = place()
            if body and (body[:4] in (b"\x89PNG", b"RIFF") or body[:2] == b"\xff\xd8"):
                while len(canvases) >= 6:
                    canvases.pop(next(iter(canvases)))
                canvases[cid] = body
                return body
        except Exception as e:
            print("painting picture", cid, repr(e), flush=True)
    raise NotFound()


def fetch_picture(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers=AGENT), timeout=30) as r:
        return r.read(12_000_000)


def track_change(body):
    try:
        track.change(body)
    except ValueError as e:
        raise Problem(str(e))
    return tracked()


def tracked():
    """Their tracked sets and products, with a picture, a release date and the last time each was spotted."""
    if not track.all():
        return []
    tiles = {t["id"]: t for k in ("en", "jp", "cn") for t in set_tiles(k)}
    n, seen, out = news(), watch.read()["events"], []
    dates = {track.key(x["name"], x["lang"]): x["date"] for x in n["coming"] + n["out"]}
    for t in track.all():
        tile = tiles.get(t["set"]) or {}
        spot = next((e for e in seen if track.matches(e["title"], [t])), None)
        out.append(
            dict(
                t,
                cover=tile.get("cover"),
                card=tile.get("card"),
                date=dates.get(t["id"], "") if t["kind"] == "set" else "",
                spot={k: spot[k] for k in ("shop", "at", "url")} if spot else None,
            )
        )
    return out


def in_stock():
    """Looks through their stores for the things they track. Only runs when they open the app, a few searches per store at a time."""
    things, places = track.all(), stores.everyone()
    if not things or not places:
        return {"items": [], "left": 0, "trouble": [], "stores": len(places)}
    sets = [track.core(t["name"]) for t in things if t["kind"] == "set"]
    names = list(dict.fromkeys(t["name"] for t in things if t["kind"] == "set" or not any(s <= track.core(t["name"]) for s in sets)))

    def visit(s):
        found, spare, left, trouble = {}, 6, 0, ""
        for words in [""] + names:  # the whole shelf first: it is shown in News anyway, and often has everything
            if not stores.handy(s["host"], words):
                if trouble or not spare:
                    left += 1
                    continue
                spare -= 1
                if found:
                    time.sleep(0.4)
            try:
                for x in stores.look(s["host"], words)["items"]:
                    ids = track.matches(x["title"], things) if x["in"] else []
                    if ids:
                        found[x["id"]] = dict(x, shop=s["name"], host=s["host"], **{"for": ids})
            except stores.Quiet as e:
                trouble = str(e)
        return list(found.values()), 0 if trouble else left, {"host": s["host"], "name": s["name"], "why": trouble} if trouble else None

    with ThreadPoolExecutor(6) as pool:
        seen = list(pool.map(visit, places))
    kinds = {t["id"]: t["kind"] for t in things}
    items = sorted((x for l, _, _ in seen for x in l), key=lambda x: (kinds.get(x["for"][0]) != "product", not x["was"]))
    return {"items": items, "left": max(n for _, n, _ in seen), "trouble": [t for _, _, t in seen if t], "stores": len(places)}


def store_shelf(host, words, only=""):
    """What a store has right now. If it can't be shown, the page still gets the store's name and link."""
    try:
        r = stores.shelf(host, words)
        if only:
            r["items"] = [x for x in r["items"] if track.matches(x["title"], [t for t in track.all() if t["id"] == only])]
        return r
    except KeyError:
        raise NotFound()
    except stores.Quiet as e:
        return {
            "trouble": str(e),
            "items": [],
            "store": next((s for s in stores.everyone() if s["host"] == host), {"name": host, "host": host}),
        }


def spotted(eid):
    try:
        return watch.details(eid)
    except KeyError:
        raise NotFound()
    except stores.Quiet:
        return {}


def store_change(body):
    try:
        if "profile" in body:
            return {"profile": stores.profile(str(body["profile"]).strip())}
        return (
            stores.drop(str(body["host"])) if body.get("on") is False else stores.add(str(body["host"])[:300], str(body.get("name") or ""))
        )
    except ValueError as e:
        raise Problem(str(e))


def alert_change(body):
    try:
        return dict(
            alerts.change(body),
            restocks=watch.view()["connected"],
            gifted=bool(load_state()["notes"]),
            soon=admin.read()["restocks"] == "soon",
        )
    except ValueError as e:
        raise Problem(str(e))


def set_have(body):
    cid, on = str(body["id"]), bool(body["on"])
    with lock:
        have = read("have.json", {})
        have.pop(cid, None)
        if on:
            card(cid)
            have[cid] = 1
        save(os.path.join(DATA, "have.json"), have)
    return {"have": cid in mine()}


def love(body):
    cid, on = str(body["id"]), bool(body["on"])
    c = card(cid) if on else None
    with lock:
        s = load_state()
        s["loved"] = [x for x in s["loved"] if x["id"] != cid]
        if on:
            s["loved"].insert(0, c)
        save(STATE, s)
        return s["loved"]


# ---------- the web server ----------

# Files the page is built from. Everything here is checked for changes on every visit, so an edit shows up on reload.
PAGE_FILES = {
    "/": "index.html",
    "/manifest.json": "manifest.json",
    **{"/" + name: name for name in sorted(os.listdir(HERE)) if re.match(r"^[a-z-]+\.(js|css)$", name)},
}
# Files that hardly ever change, so browsers may keep them (in seconds).
STILL_FILES = {"/icon.png": DAY, "/font.woff2": 365 * DAY}
KINDS = {
    "html": "text/html; charset=utf-8",
    "js": "text/javascript; charset=utf-8",
    "css": "text/css; charset=utf-8",
    "json": "application/manifest+json",
    "png": "image/png",
    "woff2": "font/woff2",
}
JSON_KIND = "application/json; charset=utf-8"
# Printed pages are only kept for a while. Opening an old one shows this.
EXPIRED = b"""<!doctype html>
<html lang="en">
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<title>Page expired</title>
<link rel="stylesheet" href="/style.css">
<main class="page">
<div class="empty">
<h1>This page has expired</h1>
<p>Pages to print are only kept for about an hour. Your painting is still saved, so open it and make them again.</p>
<a class="btn main" href="/#loved/painting">Go to your paintings</a>
</div>
</main>
"""
WORTH_SHRINKING = 1000  # bytes; smaller answers gain nothing from compression

page_files = {}  # path: (when it was changed, its fingerprint, the file, the file compressed)


def page_file(path):
    """One of the page's own files, read and compressed once for each version of it."""
    full = os.path.join(HERE, PAGE_FILES[path])
    changed = os.stat(full).st_mtime_ns
    if path not in page_files or page_files[path][0] != changed:
        with open(full, "rb") as f:
            data = f.read()
        page_files[path] = (changed, '"%s"' % hashlib.sha256(data).hexdigest()[:20], data, gzip.compress(data, 9))
    return page_files[path][1:]


def picture_kind(data):
    if data[:4] == b"\x89PNG":
        return "image/png"
    return "image/webp" if data[:4] == b"RIFF" else "image/jpeg"


def plain(fn):
    """Lets a "that isn't right" from the painting code reach the screen in its own words."""

    def run(*args):
        try:
            return fn(*args)
        except ValueError as e:
            raise Problem(str(e) if type(e) is ValueError else "That didn't make sense.") from e
        except (TypeError, KeyError, AttributeError) as e:
            raise Problem("That didn't make sense.") from e

    return run


def digits(text, most):
    return int(re.sub(r"\D", "", text)[:most] or 0)


# What the page can ask for. Each function gets the words after the "?" as a dictionary of text, where a missing one is "".
QUESTIONS = {
    "/api/loved": lambda q: load_state()["loved"],
    "/api/plans": lambda q: plans.view(mine()),
    "/api/gifts": lambda q: load_state()["gifts"],
    "/api/notes": lambda q: load_state()["notes"],
    "/api/similar": lambda q: similar(q["id"]),
    "/api/person": lambda q: person(q["name"][:120]),
    "/api/bio": lambda q: bio(q["name"][:120]),
    "/api/palette": lambda q: palette(q["id"]),
    "/api/colour": lambda q: by_colour(q["hex"]),
    "/api/scenes": lambda q: scenes(),
    "/api/binder": lambda q: binder(),
    "/api/shelf": lambda q: shelf(),
    "/api/binderset": lambda q: binder_set(q["id"]),
    "/api/allsets": lambda q: set_tiles(q["lang"] or "en"),
    "/api/store": lambda q: store_shelf(q["host"], q["q"], q["for"]),
    "/api/spotted": lambda q: spotted(q["id"]),
    "/api/wall": lambda q: wall(q["seed"][:40], q["kind"] or "art", q["lang"] or "en", digits(q["at"], 7)),
    "/api/relay": lambda q: dict(watch.setup(), profile=stores.profile()),
    "/api/tracked": lambda q: tracked(),
    "/api/instock": lambda q: in_stock(),
    "/api/admin": lambda q: office(),
    "/api/paint": lambda q: paint.desk(),
    "/api/painting": lambda q: plain(paint.sitting)(q["id"], card(paint.base(q["id"]))),
    "/api/news": lambda q: news(q["tz"] or None),
    "/api/alerts": lambda q: alert_change({}),
    "/api/coverage": lambda q: coverage(),
    "/api/card": lambda q: card(q["id"]),
    "/api/artist": lambda q: by_artist(q["name"][:120]),
    "/api/search": lambda q: search(q["q"]),
    "/api/type": lambda q: by_type(q["name"]),
    "/api/sets": lambda q: my_sets(),
    "/api/set": lambda q: one_set(q["id"]),
    "/api/collection": lambda q: collection(),
}

# What the page can change. Each function gets what was sent. "/api/import" is the odd one out: it gets the raw file.
CHANGES = {
    "/api/next": lambda b: next_card(bool(b.get("first")), bool(b.get("admin")), bool(b.get("abroad"))),
    "/api/loved": lambda b: love(b),
    "/api/plans": plain(lambda b: plans.change(b, mine(), card, lambda: load_state()["loved"])),
    "/api/have": lambda b: set_have(b),
    "/api/gift": lambda b: give(b),
    "/api/undo": lambda b: undo_import(),
    "/api/pack": lambda b: new_pack(),
    "/api/open": lambda b: open_pack(b),
    "/api/resetpacks": lambda b: reset_packs(b),
    "/api/resetloved": lambda b: reset_loved(b),
    "/api/alerts": lambda b: alert_change(b),
    "/api/stores": lambda b: store_change(b),
    "/api/track": lambda b: track_change(b),
    "/api/admin": lambda b: office_change(b),
    "/api/paint": plain(paint.change),
    "/api/paintmake": plain(paint_pages.make),
    "/api/paintpic": plain(paint.bring),
    "/api/edge": plain(lambda b: paint.edge(b, canvas_art)),
}
# The most each may be sent, in bytes. Anything not listed is a few words at most.
ROOM = {
    "/api/import": 20_000_000,
    "/api/paint": 1_000_000,
    "/api/edge": 100_000,
    "/api/paintmake": 40_000_000,
    "/api/paintpic": 40_000_000,
}
USUAL_ROOM = 5000


class Handler(BaseHTTPRequestHandler):
    server_version = "gallery"

    def log_message(self, *a):
        pass

    # ---------- sending things back ----------

    def send(self, code, body, kind=JSON_KIND, cache="no-store", **headers):
        """Sends an answer. Extra headers use _ for -, as in Content_Disposition."""
        if not isinstance(body, bytes):
            body = json.dumps(body, ensure_ascii=False).encode()
        if kind == JSON_KIND and len(body) > WORTH_SHRINKING and self.takes_gzip():
            body = gzip.compress(body, 5)
            headers.update(Content_Encoding="gzip", Vary="Accept-Encoding")
        self.send_response(code)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", cache)
        self.send_header("X-Content-Type-Options", "nosniff")
        for name, value in headers.items():
            self.send_header(name.replace("_", "-"), value)
        self.end_headers()
        self.wfile.write(body)

    def takes_gzip(self):
        return "gzip" in (self.headers.get("Accept-Encoding") or "")

    def not_found(self):
        self.send(404, {"error": "not found"})

    def answer(self, fn):
        """Runs one of the functions above and turns whatever happens into an answer."""
        try:
            self.send(200, fn())
        except NotFound:
            self.not_found()
        except Problem as e:
            self.send(400, {"error": str(e)})
        except (BrokenPipeError, ConnectionResetError):
            pass  # they have already moved on
        except Exception as e:
            print("error:", self.path, repr(e), flush=True)
            self.send(502, {"error": "catalogue unavailable"})

    def send_picture(self, fn, keep_for):
        """Like answer(), for pictures. "fn" returns the picture's bytes, or None if there isn't one."""
        try:
            data = fn()
            if data:
                self.send(200, data, picture_kind(data), "max-age=%d" % keep_for)
            else:
                self.not_found()
        except (BrokenPipeError, ConnectionResetError):
            pass
        except NotFound:
            self.not_found()
        except Exception as e:
            print("picture:", self.path[:80], repr(e), flush=True)
            self.not_found()

    def send_page_file(self, path):
        fingerprint, data, small = page_file(path)
        if self.headers.get("If-None-Match") == fingerprint:
            self.send_response(304)
            self.send_header("ETag", fingerprint)
            self.send_header("Cache-Control", "no-cache")
            return self.end_headers()
        headers = {"ETag": fingerprint, "Vary": "Accept-Encoding"}
        if self.takes_gzip():
            data = small
            headers["Content_Encoding"] = "gzip"
        kind = KINDS[PAGE_FILES[path].rsplit(".", 1)[-1]]
        self.send(200, data, kind, "no-cache", **headers)  # "no-cache" means "check with me first", not "don't keep it"

    def send_download(self, name, kind, data, save=True):
        how = "attachment" if save else "inline"
        self.send(200, data, kind, Content_Disposition='%s; filename="%s"' % (how, name))

    def send_elsewhere(self, address):
        self.send_response(302)
        self.send_header("Location", address)
        self.send_header("Content-Length", "0")
        self.send_header("Cache-Control", "max-age=%d" % DAY)
        self.end_headers()

    # ---------- what's being asked for ----------

    def parts(self):
        """The address's path, and the words after the "?"."""
        u = urllib.parse.urlsplit(self.path)
        q = collections.defaultdict(str, {k: v[0] for k, v in urllib.parse.parse_qs(u.query).items()})
        return u.path, q

    def do_GET(self):
        path, q = self.parts()
        if path in QUESTIONS:
            return self.answer(lambda: QUESTIONS[path](q))
        if path in PAGE_FILES:
            return self.send_page_file(path)
        if path in STILL_FILES:
            with open(os.path.join(HERE, path[1:]), "rb") as f:
                return self.send(200, f.read(), KINDS[path.rsplit(".", 1)[-1]], "max-age=%d" % STILL_FILES[path])
        if path == "/paint/art":
            return self.send_picture(lambda: canvas_art(paint.base(q["id"])), DAY)
        if path.startswith("/mypic/"):
            return self.send_picture(lambda: paint.picture(path[7:]), 365 * DAY)
        if path == "/api/backup":
            data = json.dumps(saved_things(), ensure_ascii=False, indent=1).encode()
            return self.send_download("card-gallery-%s.json" % datetime.date.today().isoformat(), "application/json", data)

        if m := re.match(r"^/paint/file/([\w-]{8,20})$", path):
            if file := paint_pages.files.get(m.group(1)):
                name, kind, data, _ = file
                return self.send_download(name, kind, data, save=bool(q["save"]))
            return self.send(404, EXPIRED, KINDS["html"])
        if m := re.match(r"^/alt/([01])/(low|high)/(.+)$", path):
            try:
                return self.send_elsewhere(spare(urllib.parse.unquote(m.group(3)), m.group(2), int(m.group(1))))
            except NotFound:
                return self.not_found()
        if m := re.match(r"^/pic/(low|high)/((?:cn|tw)_[a-z0-9]+)\.webp$", path):
            return self.send_picture(lambda: picture(m.group(2), m.group(1)), 30 * DAY)
        if m := re.match(r"^/(covers|packart)/[A-Za-z0-9_.-]+\.webp$", path):
            full = os.path.join(DATA, path[1:])
            if os.path.exists(full):
                with open(full, "rb") as f:
                    return self.send(200, f.read(), "image/webp", "max-age=%d" % ((30 if m.group(1) == "covers" else 365) * DAY))
        self.not_found()

    def do_POST(self):
        path, q = self.parts()
        length = self.headers.get("Content-Length") or "0"
        if not length.isdecimal():  # a minus sign would mean "keep reading for ever"
            self.close_connection = True
            return self.send(400, {"error": "That didn't make sense."})
        length = int(length)
        if path == "/api/heard":  # a Discord notification from the phone that gets them, as plain text
            if not 0 < length <= 8000:
                self.close_connection = True
                return self.send(400, {"error": "empty or too long"})
            heard = watch.heard(q["key"], self.rfile.read(length).decode("utf-8", "replace"))
            return self.send(200, heard) if heard else self.send(403, {"error": "wrong key"})

        # Insisting on this content type means only this page can change things, not another site open in the browser.
        known = path in CHANGES or path == "/api/import"
        if not known or self.headers.get("Content-Type") != "application/json":
            self.close_connection = True
            return self.not_found()
        if length > ROOM.get(path, USUAL_ROOM):
            self.close_connection = True
            return self.send(413, {"error": "That file is too big."})
        body = self.rfile.read(length)
        if path == "/api/import":
            return self.answer(lambda: import_collectr(body))
        try:
            change = json.loads(body)
        except ValueError:
            change = None
        if not isinstance(change, dict):
            return self.send(400, {"error": "That didn't make sense."})
        self.answer(lambda: CHANGES[path](change))


class Server(ThreadingHTTPServer):
    request_queue_size = 64  # the usual 5 can turn visitors away when a page asks for many things at once


if __name__ == "__main__":
    use_shop()
    memory.clear()
    print("Gallery running on port", PORT, flush=True)
    if os.environ.get("WARM", "1") == "1":
        threading.Thread(target=get_ready, daemon=True).start()
        threading.Thread(target=alerts.forever, args=(lambda: news()["coming"],), daemon=True).start()
    Server(("0.0.0.0", PORT), Handler).serve_forever()
