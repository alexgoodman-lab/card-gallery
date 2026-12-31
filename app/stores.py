"""Card stores nearby. When someone opens News, each store's shelf is fetched live through Shopify's official shopping
service (Storefront Catalog), with photos, prices and stock. Nothing is checked while nobody is looking, prices and stock are
forgotten after 10 minutes, and a store that asks us to slow down is left alone for as long as it says.
"""

import ipaddress
import json
import os
import re
import socket
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

SCHEME = os.environ.get("STORE_SCHEME", "https://")
EXAMPLE = "https://shopify.dev/ucp/agent-profiles/examples/2026-08-25/valid-with-capabilities.json"  # Shopify's own, for trying things out
START = []  # add shops from the #admin page, under Stores. Any shop that runs on Shopify works
SEALED = re.compile(
    r"booster|elite trainer|\betb\b|bundle|blister|\btins?\b|collection|\bpacks?\b|premium|battle deck|build (and|&) battle|starter|display|\bbox\b",
    re.I,
)
NOT = re.compile(
    r"single card|\bsingles?:|code cards?|sleeves\b|deck box|(binder|figure|play ?mat)s?\b(?!.*collection)|portfolio|top ?loader|acrylic|protector|\bpsa\b|\bcgc\b|\bbgs\b|graded|slab|plush|coin\b|divider|storage|league cup|tournament|ticket|entry|digimon|yu-?gi-?oh|one piece|lorcana|magic|spider-?man|marvel|hockey|baseball|basketball|football|upper deck|topps(?!.*pok)|gundam|dragon ball",
    re.I,
)
BULK = re.compile(r"\bcase\b(?! file)|\binners?\b", re.I)
lock, gates = threading.Lock(), {}
file, kept, wait = "", {}, {}


class Quiet(Exception):
    """The store can't be shown right now. The text is shown on the page."""


class Stay(urllib.request.HTTPRedirectHandler):
    """A store that sends us somewhere else isn't followed, so it can't point the gallery at another device at home."""

    def redirect_request(self, *_):
        return None


opener = urllib.request.build_opener(Stay)


def public(host):
    """False if the name leads to this computer, the home network or anywhere else that isn't the open internet."""
    found = {ipaddress.ip_address(a[4][0].split("%")[0]) for a in socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)}
    found = [getattr(ip, "ipv4_mapped", None) or ip for ip in found]
    return bool(found) and all(ip.is_global and not ip.is_multicast for ip in found)


def start(folder):
    global file
    file = os.path.join(folder, "stores.json")


def read():
    try:
        with open(file, encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        return {"stores": [dict(s) for s in START], "profile": ""}


def save(d):
    tmp = "%s.%d.tmp" % (file, threading.get_ident())
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False)
    os.replace(tmp, file)


def ask(host, words, limit, cursor=""):
    """One search on one store."""
    if wait.get(host, 0) > time.time():
        raise Quiet("busy")
    catalog = {
        "query": words,
        "context": {"address_country": "CA", "currency": "CAD", "intent": "Sealed Pokemon card products"},
        "pagination": dict({"limit": limit}, **({"cursor": cursor} if cursor else {})),
    }
    body = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "tools/call",
        "params": {
            "name": "search_catalog",
            "arguments": {"meta": {"ucp-agent": {"profile": read().get("profile") or EXAMPLE}}, "catalog": catalog},
        },
    }
    req = urllib.request.Request(
        SCHEME + host + "/api/ucp/mcp",
        json.dumps(body).encode(),
        {
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream",
            "User-Agent": "CardGallery/7.0 (home shopping page)",
        },
    )
    try:
        if SCHEME == "https://" and not public(host):  # the tests use pretend stores on this computer
            raise Quiet("inside")
        with opener.open(req, timeout=25) as r:
            raw = r.read(8_000_000).decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        after = str(e.headers.get("Retry-After") or "")
        if e.code == 429 or e.code == 503:
            wait[host] = time.time() + max(60, min(3600, int(after) if after.isdigit() else 60))
            raise Quiet("busy")
        raise Quiet("closed")
    except Quiet:
        raise
    except Exception:
        raise Quiet("away")
    if raw.lstrip().startswith(("event:", "data:")):
        raw = next((l[5:] for l in raw.splitlines()[::-1] if l.startswith("data:")), "{}")
    try:
        out = json.loads(raw)
        res = out.get("result") or {}
        found = res.get("structuredContent") or json.loads(
            next((c["text"] for c in res.get("content", []) if c.get("type") == "text"), "{}")
        )
    except (ValueError, AttributeError, TypeError):
        raise Quiet("closed")
    if out.get("error") or res.get("isError") or not isinstance(found.get("products"), list):
        print("store", host, str(out.get("error") or res)[:300], flush=True)
        raise Quiet("closed")
    return found


def money(p):
    return (
        None if not isinstance(p, dict) or p.get("amount") is None else {"cents": int(p["amount"]), "in": str(p.get("currency") or "CAD")}
    )


def before(v):
    """The price before a sale, only when the store itself lists one that is higher than today's."""
    now, was = money(v.get("price")), money(v.get("list_price"))
    return was if now and was and was["in"] == now["in"] and was["cents"] > now["cents"] else None


def item(p, host):
    """What the page needs to know about one product, or None if it isn't sealed Pokemon."""
    title = " ".join(str(p.get("title") or "").split())
    url = str(p.get("url") or "")
    if not SEALED.search(title) or NOT.search(title) or not url.startswith("https://" if SCHEME == "https://" else "http"):
        return None
    kinds = []
    for v in p.get("variants") or []:
        name = "" if str(v.get("title")) in ("Default Title", "None", title) else str(v.get("title"))
        if not BULK.search(name) and not (not name and BULK.search(title)):
            kinds.append(
                {
                    "id": re.sub(r"\D", "", str(v.get("id") or "").rsplit("/", 1)[-1]),
                    "name": name,
                    "price": money(v.get("price")),
                    "was": before(v),
                    "in": bool((v.get("availability") or {}).get("available")),
                }
            )
    if not kinds and BULK.search(title):
        return None
    ready = sorted((k for k in kinds if k["in"] and k["price"]), key=lambda k: k["price"]["cents"])
    first = ready[0] if ready else next((k for k in kinds if k["price"]), None)
    if first and first["name"] and first["id"] and "variant=" not in url:  # straight to the pack or the box the price is for
        url += ("&" if "?" in url else "?") + "variant=" + first["id"]
    media = next(
        (
            str(m.get("url"))
            for m in p.get("media") or []
            if m.get("type", "image") == "image" and str(m.get("url", "")).startswith(("https://", SCHEME))
        ),
        "",
    )
    return {
        "id": host + ":" + (re.sub(r"\D", "", str(p.get("id") or "").rsplit("/", 1)[-1]) or title),
        "title": title,
        "url": url,
        "image": media,
        "in": bool(ready),
        "price": first["price"] if first else money((p.get("price_range") or {}).get("min")),
        "was": first["was"] if first and ready else None,
        "kind": first["name"] if first else "",
        "more": len({k["price"]["cents"] for k in ready}) > 1,
        "pokemon": bool(re.search(r"pok[eé]mon", title, re.I)),
    }


def shelf(host, words=""):
    """A store's sealed Pokemon products, in stock first. Remembered for 10 minutes at most."""
    s = next((s for s in read()["stores"] if s["host"] == host), None)
    if not s:
        raise KeyError(host)
    return dict(look(host, words), store=face(s))


def look(host, words=""):
    words = " ".join(words.split())[:80]
    key = (host, words.lower())
    with lock:
        for k in [k for k, v in kept.items() if time.time() - v[0] > 600]:
            del kept[k]
        gate = gates.setdefault(host, threading.Lock())
    with gate:
        if key not in kept:
            got = ask(
                host,
                ("pokemon " + re.sub(r"pok[eé]mon", "", words, flags=re.I)).strip()
                if words
                else "pokemon booster box elite trainer box bundle tin collection",
                50,
            )
            seen, out = set(), []
            for p in got["products"]:
                x = item(p, host)
                if x and x["url"] not in seen:
                    seen.add(x["url"])
                    out.append(x)
            kept[key] = (time.time(), sorted(out, key=lambda x: not x["in"]))
        return {"at": kept[key][0], "items": kept[key][1]}


def handy(host, words=""):
    """Whether this search is still remembered, so asking again costs the store nothing."""
    k = kept.get((host, " ".join(words.split())[:80].lower()))
    return bool(k) and time.time() - k[0] <= 600


def face(s):
    return {"name": s["name"], "host": s["host"], "where": s.get("where", ""), "page": "https://" + s["host"] + s.get("page", "")}


def everyone():
    return [face(s) for s in read()["stores"]]


def clean(text):
    host = (urllib.parse.urlsplit(text.strip() if "//" in text else "//" + text.strip()).hostname or "").lower().removeprefix("www.")
    if not re.match(r"^[a-z0-9-]+(\.[a-z0-9-]+)*\.[a-z]{2,}$", host) or host.endswith(
        (".local", ".lan", ".internal", ".home", ".test", ".localhost", ".arpa")
    ):
        raise ValueError("That doesn't look like a store's web address.")
    return host


def add(text, name=""):
    """Kept only if the store really answers with sealed Pokemon products."""
    host = clean(text)
    if any(s["host"] == host for s in read()["stores"]):
        raise ValueError("That store is already on your list.")
    if len(read()["stores"]) >= 12:
        raise ValueError("That's 12 stores already. Remove one first.")
    try:
        got = look(host)
    except Quiet as e:
        raise ValueError(
            {
                "busy": "That store is busy right now. Try again in a minute.",
                "away": "That store didn't answer. Check the address.",
                "inside": "That address leads somewhere on your own network, not to a store.",
            }.get(str(e), "That store's shelf can't be shown here. It may use a different kind of website.")
        )
    if not got["items"]:
        raise ValueError("No sealed Pokémon products turned up there.")
    with lock:
        d = read()
        d["stores"].append(
            {"name": " ".join(name.split())[:50] or host.split(".")[0].replace("-", " ").title(), "host": host, "where": "", "page": ""}
        )
        save(d)
    return everyone()


def edit(host, to):
    """A new name, a new place, or one step up the list."""
    with lock:
        d = read()
        i = next((i for i, s in enumerate(d["stores"]) if s["host"] == host), None)
        if i is None:
            raise ValueError("That store isn't on the list any more.")
        s = d["stores"][i]
        if "name" in to:
            s["name"] = " ".join(str(to["name"]).split())[:50] or s["name"]
        if "where" in to:
            s["where"] = " ".join(str(to["where"]).split())[:60]
        if to.get("up") and i:
            d["stores"].insert(i - 1, d["stores"].pop(i))
        save(d)
    return everyone()


def drop(host):
    with lock:
        d = read()
        d["stores"] = [s for s in d["stores"] if s["host"] != host]
        save(d)
    return everyone()


def profile(url=None):
    with lock:
        d = read()
        if url is not None:
            if url and not re.match(r"^https://[A-Za-z0-9.-]+/\S{3,300}$", url):
                raise ValueError("That needs to be a public address that starts with https://")
            d["profile"] = url
            save(d)
        return d.get("profile", "")
