"""Japanese and Chinese cards, from public catalogues that are rebuilt every week.

jp  Japanese                TCGplayer's Japanese catalogue
cn  Chinese, mainland       PTCG-CHS-Datasets
tw  Chinese, Taiwan         PTCG-database
The last good copy is always kept, so nothing disappears if a source does.
"""

import collections
import datetime
import gzip
import json
import os
import re
import threading
import time
import unicodedata
import urllib.error
import urllib.request

HOME = os.environ.get("WORLD", "https://github.com/KewaiiGamer/tcgjson/releases/download/")
NAMES = os.environ.get("CNSETS", "https://raw.githubusercontent.com/lisiyi9680/simplified-chinese-pokemon-tcg-set-codes/HEAD/sets.json")
PHOTOS = os.environ.get("PHOTOS", "")  # only set while testing
CNPICS = os.environ.get("CNPICS", "https://raw.githubusercontent.com/KewaiiGamer/PTCG-CHS-Datasets/HEAD/")
FILES = {"jp": "pokemon-japan.json.gz", "tw": "pokemon-chinese-traditional.json.gz", "cn": "pokemon-chinese-simplified.json.gz"}
LEAST = {"jp": 20000, "tw": 9000, "cn": 14000}
LABEL = {"jp": "Japanese", "cn": "Chinese (mainland)", "tw": "Chinese (Taiwan)"}
AGENT = {"User-Agent": "CardGallery/6.0.0"}
CJK = re.compile(r"[\u3040-\u30ff\u3400-\u9fff]")
KIND = {
    "草": "Grass",
    "火": "Fire",
    "水": "Water",
    "雷": "Lightning",
    "超": "Psychic",
    "斗": "Fighting",
    "恶": "Darkness",
    "钢": "Metal",
    "妖": "Fairy",
    "龙": "Dragon",
    "无色": "Colorless",
}
FIRST = {
    "伽勒尔": "Galarian",
    "阿罗拉": "Alolan",
    "洗翠": "Hisuian",
    "帕底亚": "Paldean",
    "光辉": "Radiant",
    "超级": "Mega",
    "火箭队的": "Team Rocket's",
}
TRAINERS = {
    "高级球": "Ultra Ball",
    "宝可梦交替": "Switch",
    "宝可梦捕捉器": "Pokémon Catcher",
    "厉害钓竿": "Super Rod",
    "短裤小子": "Youngster",
    "超级球": "Great Ball",
    "学习装置": "Exp. Share",
    "奇树": "Iono",
    "古兹马": "Guzma",
    "竹兰": "Cynthia",
    "莉莉艾": "Lillie",
    "精灵球": "Poké Ball",
    "伤药": "Potion",
    "离洞绳": "Escape Rope",
    "等级球": "Level Ball",
    "奇巴纳": "Raihan",
    "粉碎之锤": "Crushing Hammer",
    "反击捕捉器": "Counter Catcher",
    "朋友手册": "Pal Pad",
    "哈乌": "Hau",
    "玛俐": "Marnie",
    "妮莫": "Nemona",
    "竹兰的霸气": "Cynthia's Ambition",
    "火箭队的坂木": "Team Rocket's Giovanni",
}
CN_RARE = {
    "C": "Common",
    "U": "Uncommon",
    "R": "Rare",
    "RR": "Double Rare",
    "RRR": "Triple Rare",
    "AR": "Art Rare",
    "SAR": "Special Art Rare",
    "SR": "Super Rare",
    "UR": "Ultra Rare",
    "HR": "Hyper Rare",
    "CHR": "Character Rare",
    "CSR": "Character Super Rare",
    "SSR": "Shiny Secret Rare",
    "S": "Shiny Rare",
    "ACE": "ACE Rare",
    "PR": "Prism Rare",
    "K": "Radiant Rare",
    "A": "Amazing Rare",
}
TWIN = {"SV11BF": "sv11b", "SV9aF": "sv9a"}
NAMES_TW = {
    "SV9aF": "Heat Wave Arena",
    "SV11BF": "Black Bolt",
    "SV3 F": "Ruler of the Black Flame",
    "SV2a F": "Pokemon Card 151",
    "SVP1 F": "ex Special Set",
    "SVAM": "Starter Set ex Sprigatito & Lucario ex",
    "SVAL": "Starter Set ex Fuecoco & Ampharos ex",
    "SI": "Start Deck 100",
    "SVTM": "Battle Deck Meowscarada ex",
    "SVTS": "Battle Deck Gardevoir ex",
    "SVTH": "Battle Deck Scizor ex",
    "SVTL": "Battle Deck Tera Charizard ex",
    "SVTG": "Battle Deck Tera Garchomp ex",
    "SVTR": "Battle Deck Miraidon ex",
    "MTH": "Battle Deck Mega Sharpedo ex",
    "MTL": "Battle Deck Mega Charizard X ex",
    "MTK": "Battle Deck Mega Dragonite ex",
    "MTS": "Battle Deck Mega Gardevoir ex",
    "SVQP": "Beginner Deck ex Pikachu",
    "SVQL": "Beginner Deck ex Charizard",
    "SDM": "Beginner Deck V Mewtwo",
    "SDP": "Beginner Deck V Pikachu",
    "SDL": "Beginner Deck V Charizard",
    "SVPS": "ex Special Set Ceruledge ex",
    "SVPN": "ex Special Set Sylveon ex",
    "SVO": "Battle Deck Marnie's Morpeko & Grimmsnarl ex",
    "SO": "Special Deck Set Charizard VSTAR vs Rayquaza VMAX",
    "SCA": "V Starter Decks: Partners",
    "SCB": "V Starter Decks: Challenge",
    "SCC": "V Starter Decks: Evolution",
    "SCD": "V Starter Decks: Power",
    "SC1D": "V Starter Decks: Sword & Shield",
    "SC2D": "V Starter Decks: Infinite Power",
    "SC1a": "Sword & Shield Set A",
    "SC1b": "Sword & Shield Set B",
    "SC2a": "Infinite Power Set A",
    "SC2b": "Infinite Power Set B",
    "AS5a": "Double Burst Set A",
    "As5b": "Double Burst Set B",
    "AS5D": "GX Starter Decks: Double Burst",
    "AS6a": "Legendary Clash Set A",
    "AS6b": "Legendary Clash Set B",
    "AS6Dout": "GX Starter Decks: Legendary Clash",
    "AC1a": "All Stars Collection Set A",
    "AC1b": "All Stars Collection Set B",
    "AC1D": "GX Starter Decks: All Stars",
    "AC2a": "Dreams Come True Collection Set A",
    "AC2b": "Dreams Come True Collection Set B",
    "AC2D": "GX Starter Decks: Dreams Come True",
}
NAMES_CN = {
    "30thKPZSTTZ1": "30th Celebration Card Display Set: Greninja ex",
    "30thKPZSTTZ2": "30th Celebration Card Display Set: Sylveon ex",
    "30thSCZSLH": "Display Box: Espeon ex & Umbreon ex",
    "30th-P-01": "30th Celebration First Partner Set Vol. 1",
    "30th-P-02": "30th Celebration First Partner Set Vol. 2",
    "30th-P-03": "30th Celebration First Partner Set Vol. 3",
    "151PROMOf": "Art Figure Set: Collect 151",
    "151PROMOf2": "Art Figure Set: Water Life",
    "151PROMOf3": "Art Figure Set: Eevee & Friends",
    "PROMO_Lisia": "Lisia's Shining Gift Box",
    "PROMOR": "Team Rocket's Grand Plan Gift Box",
    "PROMO_26HL": "2026 Premier Events: Summer",
    "PROMOEEVEE": "Eevee & Friends Gift Box",
    "promosvPaldea": "Paldea Trainers Charm Set & Battle Box",
    "PROMOCBB01": "Gem Pack Badge Set",
    "PROMOSV08": "Cheek Rub Plush Display Box",
    "PROMOSV07": "Ancient & Future Gym Pack",
    "PROMOSV151m1": "Collect 151 Partner Box: Bulbasaur",
    "PROMOSV151m2": "Collect 151 Partner Box: Charmander",
    "PROMOSV151m3": "Collect 151 Partner Box: Squirtle",
    "PROMOSV05": "Collect 151 First Partner Display Set",
    "PROMOSV04": "Metal Deck Case Set",
    "PROMOSV03": "City League Promos: Scarlet & Violet",
    "PROMOSV01": "Super League Promos: Scarlet & Violet",
    "PROMO25": "Friends' Gathering Gift Box",
    "PROMO24": "Charizard VSTAR Collection Box",
    "PROMO23": "Mewtwo VSTAR Battle Box",
    "PROMO20": "Battle Gift Box: Hisui Days",
    "PROMO17": "Card Album Box: Pearl",
    "PROMO18": "Card Album Box: Diamond",
    "PROMO16": "Diamond & Pearl Gift Box",
    "PROMO15": "City League Promos: Sword & Shield",
    "PROMO12": "V-UNION Box: Pikachu Gathering",
    "PROMO10": "First Anniversary Box",
    "PROMO11": "First Anniversary Special Box",
    "PROMO8": "Charizard VMAX Battle Box",
    "PROMO7": "Charizard VMAX Collection Box",
    "PROMO4": "Super League Promos: Sword & Shield",
    "PROMO3": "Promo Cards: Sword & Shield",
    "PROMO2": "Super League Promos: Sun & Moon",
    "PROMO": "Promo Cards: Sun & Moon",
}
ART = {"Art Rare", "Special Art Rare", "Character Rare", "Character Super Rare"}  # the picture fills the card
COPY = re.compile(r"mirror|pattern|stamped|jumbo|\d(st|nd|rd|th) place|winner|top (left|right)|bottom (left|right)", re.I)
lock = threading.Lock()
sets, cards, artists = {}, {}, {}
place = ""


def start(folder):
    global place
    place = os.path.join(folder, "world")
    os.makedirs(place, exist_ok=True)
    build()


def path(name):
    return os.path.join(place, name)


def keep(name, data):
    tmp = path(name) + ".tmp"
    with open(tmp, "wb" if isinstance(data, bytes) else "w", **({} if isinstance(data, bytes) else {"encoding": "utf-8"})) as f:
        f.write(data) if isinstance(data, bytes) else json.dump(data, f, ensure_ascii=False)
    os.replace(tmp, path(name))


def read(name, empty):
    try:
        with gzip.open(path(name), "rt", encoding="utf-8") if name.endswith(".gz") else open(path(name), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError, EOFError):
        return empty


def get(url, most=60_000_000):
    with urllib.request.urlopen(urllib.request.Request(url, headers=AGENT), timeout=90) as r:
        return r.read(most)


def update():
    """Once a day, look for a newer weekly copy. Each file is checked before it replaces the old one."""
    now = read("state.json", {})
    if time.time() - now.get("at", 0) < 20 * 3600 and cards and os.path.exists(path("cncovers.json")):
        return
    today, changed = datetime.datetime.now(datetime.UTC).date(), False
    for back in range(45):
        tag = "extra-" + (today - datetime.timedelta(back)).strftime("%Y%m%d")
        missing = [k for k in FILES if now.get(k, "") < tag]
        if not missing:
            break
        for k in missing:
            try:
                raw = get(HOME + tag + "/" + FILES[k])
            except urllib.error.HTTPError as e:
                if e.code == 404:
                    if k == missing[0]:
                        break  # no release that day
                    continue
                raise
            data = json.loads(gzip.decompress(raw))
            if len(data["products"]) < LEAST[k]:
                print("world:", k, tag, "looks incomplete, keeping the old copy", flush=True)
                continue
            keep(FILES[k], raw)
            now[k], changed = tag, True
            if k == "cn":
                try:
                    learn_cn(json.loads(gzip.decompress(get(HOME + tag + "/ptcg-chs-infos.json.gz"))))
                except Exception as e:
                    print("world: chinese artists", repr(e), flush=True)
        if all(now.get(k) for k in FILES):
            break
        time.sleep(0.2)
    if now.get("cn") and not os.path.exists(path("cncovers.json")):
        try:
            learn_cn(json.loads(gzip.decompress(get(HOME + now["cn"] + "/ptcg-chs-infos.json.gz"))))
            changed = True
        except Exception as e:
            print("world: chinese covers", repr(e), flush=True)
    try:
        keep("cnsets.json", {x["set_code"]: x["en_name"] for x in json.loads(get(NAMES))["sets"]})
    except Exception as e:
        print("world: chinese set names", repr(e), flush=True)
    if all(now.get(k) for k in FILES):
        now["at"] = time.time()
    keep("state.json", now)
    if changed or not cards:
        build()


def learn_cn(raw):
    """Artist, Pokedex number and type for each mainland card."""
    kinds = {x["dictCode"]: KIND.get(x["dictValue"], "") for x in raw["dict"].get("attribute", [])}
    out = {}
    for s in raw["collections"]:
        for c in s["cards"]:
            d = c.get("details") or {}
            who = [w for w in d.get("illustratorName") or [] if w]
            out[c["id"]] = [", ".join(who), d.get("pokedexCode") or "", kinds.get(d.get("attribute"), "")]
    keep("cninfo.json", out)
    keep("cncovers.json", {s["commodityCode"]: s["image"] for s in raw["collections"] if s.get("commodityCode") and s.get("image")})


def clean(name):
    return re.sub(r"\s+-\s+[A-Za-z]*\d+[A-Za-z]*(/[\w-]+)?(?=\s|$)", "", name).strip()


def plain(text):
    return re.sub(r"[\W_]", "", unicodedata.normalize("NFKC", text or "")).lower()


def build():
    s2, c2 = {}, {}
    try:
        for lang, fn in (("jp", build_jp), ("tw", build_tw), ("cn", build_cn)):
            data = read(FILES[lang], None)
            if data:
                fn(data, s2, c2)
    except Exception as e:
        print("world: build", repr(e), flush=True)
        if cards:
            return
    for c in c2.values():
        s2[c["set"]]["cards"].append(c["id"])
    for sid in [k for k, s in s2.items() if not s["cards"]]:
        del s2[sid]
    for s in s2.values():
        s["cards"].sort(key=lambda i: order(c2[i]["number"]))
        tops = collections.Counter(m.group(1) for i in s["cards"] if (m := re.match(r"^\w+/(\d+)$", c2[i]["number"])))
        s["official"] = int(tops.most_common(1)[0][0]) if tops else 0
    with lock:
        # Never empty them first: someone could be looking at a card right now
        sets.update(s2), cards.update(c2)
        for old in [i for i in cards if i not in c2]:
            del cards[old]
        for old in [i for i in sets if i not in s2]:
            del sets[old]
    use_artists()


def packable(sid):
    """One of each numbered card in a set, which is what can come out of its packs."""
    s, seen, out = sets[sid], set(), []
    for i in s["cards"]:
        c = cards[i]
        if s["lang"] != "cn" and c["copy"] or image(c) is None or s["lang"] == "cn" and c["number"] in seen:
            continue
        seen.add(c["number"])
        out.append(i)
    return out


def in_words(native):
    """English for the kinds of promo pack that keep coming out."""
    n = {k: i + 1 for i, k in enumerate("一二三四五六七八九")}
    m = re.search(r"第([一二三四五六七八九十]+)弹", native)
    vol = ""
    if m:
        t = m.group(1)
        vol = " Vol. %d" % ((n.get(t[0], 1) * 10 if t[0] != "十" else 10) + n.get(t[-1], 0) if "十" in t else n[t])
    for word, name in (("活动奖赏包", "Event Reward Pack"), ("活动特别包", "Event Special Pack"), ("任务奖赏包", "Mission Reward Pack")):
        if native.startswith(word):
            return name + vol
    m = re.match(r"^(\d{4})宝可梦(?:卡牌)?(.*?)大师赛.*?特典$", native)
    cities = {
        "广州": "Guangzhou",
        "北京": "Beijing",
        "上海": "Shanghai",
        "深圳": "Shenzhen",
        "杭州": "Hangzhou",
        "苏州": "Suzhou",
        "成都": "Chengdu",
        "武汉": "Wuhan",
        "南京": "Nanjing",
    }
    if m:
        city = next((e for c, e in cities.items() if c in native), "")
        return ("%s Masters %s Promos" % (city, m.group(1))).strip()
    if re.match(r"^\d{4}宝可梦世界锦标赛", native):
        return "World Championships %s Promo" % native[:4]
    return native


def order(n):
    m = re.match(r"^(\D*)(\d+)", n or "")
    return (m.group(1), int(m.group(2)), n) if m else ("~", 0, n or "")


def build_jp(data, s2, c2):
    for s in data["sets"]:
        code = s.get("abbreviation") or ""
        name = re.sub(r"^\s*%s\s*:\s*" % re.escape(code), "", s["name"], flags=re.I) if code else s["name"]
        s2["jp_%s" % s["setId"]] = {
            "id": "jp_%s" % s["setId"],
            "lang": "jp",
            "code": code[:1].upper() + code[1:],
            "name": name,
            "date": (s.get("releaseDate") or "")[:10],
            "cards": [],
        }
    seen = set()
    for p in sorted(data["products"], key=lambda p: (bool(COPY.search(p["name"])), p["productId"])):
        sid, name, num = "jp_%s" % p["setId"], clean(p["name"]), p.get("collectorNumber") or ""
        copy = bool(COPY.search(name)) or bool(num) and (sid, num, re.sub(r"\s*[(\[].*", "", name)) in seen
        seen.add((sid, num, re.sub(r"\s*[(\[].*", "", name)))
        base = re.sub(r"_(200w|400w|in_1000x1000)\.jpg$", "", (p.get("imageUrls") or [""])[0])
        if PHOTOS:
            base = PHOTOS + base.rsplit("/", 1)[-1]
        c2["jp_%s" % p["productId"]] = {
            "id": "jp_%s" % p["productId"],
            "lang": "jp",
            "set": sid,
            "name": name,
            "native": p.get("nameNative") or "",
            "number": num,
            "rarity": "" if p.get("rarity") in (None, "None") else p["rarity"],
            "artist": "",
            "type": "",
            "copy": copy,
            "image": base + "_400w.jpg|" + base + "_in_1000x1000.jpg" if base else None,
        }


def build_tw(data, s2, c2):
    twins = {s["code"].lower(): (s["date"], s["name"], s["id"]) for s in s2.values() if s["lang"] == "jp" and s["code"]}
    for s in data["sets"]:
        code = s.get("abbreviation") or ""
        name = re.sub(r"^\s*%s\s*:\s*" % re.escape(code), "", s["name"], flags=re.I)
        s2["tw_%s" % s["setId"]] = {
            "id": "tw_%s" % s["setId"],
            "lang": "tw",
            "code": code,
            "name": NAMES_TW.get(code) or twins.get(code.split(" ")[0].lower(), ("", ""))[1] or name,
            "date": twins.get(code.split(" ")[0].lower(), ("", ""))[0],
            "twin": twins.get(code.split(" ")[0].lower(), ("", "", ""))[2] or twins.get(TWIN.get(code, ""), ("", "", ""))[2],
            "cards": [],
        }
    for p in data["products"]:
        m = re.search(r"/([a-z]+\d+)\.\w+$", p["imageUrls"][0])
        if m:
            c2["tw_" + m.group(1)] = {
                "id": "tw_" + m.group(1),
                "lang": "tw",
                "set": "tw_%s" % p["setId"],
                "name": p["name"],
                "native": p.get("nameNative") or "",
                "number": p.get("collectorNumber") or "",
                "rarity": "",
                "artist": "",
                "type": "",
                "copy": False,
                "raw": p["imageUrls"][0],
            }


def build_cn(data, s2, c2):
    info, english = read("cninfo.json", {}), read("cnsets.json", {})
    for s in data["sets"]:
        code = s.get("abbreviation") or ""
        native = re.sub(r"^\s*%s\s*:\s*" % re.escape(code), "", s["name"])
        s2["cn_%s" % s["setId"]] = {
            "id": "cn_%s" % s["setId"],
            "lang": "cn",
            "code": code,
            "name": NAMES_CN.get(code) or english.get(code) or in_words(native),
            "native": native,
            "date": s.get("releaseDate") or "",
            "cards": [],
        }
    dex, same = collections.defaultdict(collections.Counter), {}
    for p in data["products"]:
        n = info.get(p["sourceId"].split(":")[1], ["", "", ""])[1]
        if not CJK.search(p["name"]):
            same.setdefault(re.sub(r"\s*\([^)]*\)$", "", p["nameNative"]), re.sub(r"\s*\([^)]*[★✦✧◇][^)]*\)$", "", p["name"]))
            if n:
                dex[n][
                    re.sub(r"^(Galarian|Alolan|Hisuian|Paldean|Radiant|Mega|Dark|Light|Shining) ", "", p.get("nameAlias") or p["name"])
                ] += 1
    seen = set()
    for p in sorted(data["products"], key=lambda p: len(re.findall(r"[★✦✧]", p.get("rarity") or ""))):
        key = p["sourceId"].split(":")[1]
        who, n, kind = info.get(key, ["", "", ""])
        native, rare = re.sub(r"\s*\([^)]*\)$", "", p["nameNative"]), re.sub(r"(?<=.)[★✦✧◇]+$", "", p.get("rarity") or "")
        name = re.sub(r"\s*\([^)]*[★✦✧◇][^)]*\)$", "", p["name"])
        if CJK.search(name):
            name = same.get(native) or name
        if CJK.search(name):
            name = in_english(native, dex[n].most_common(1)[0][0] if dex.get(n) else "", same) or name
        art = (p["yorenCode"], rare, who)  # same words, same artist, same rarity: the same picture on another foil
        c2["cn_" + key] = {
            "id": "cn_" + key,
            "lang": "cn",
            "set": "cn_%s" % p["setId"],
            "name": name,
            "native": native,
            "number": p.get("collectorNumber") or "",
            "rarity": CN_RARE.get(rare, ""),
            "artist": who,
            "type": kind,
            "copy": art in seen,
            "raw": p["imageUrls"][0],
        }
        seen.add(art)


def in_english(native, species, same):
    """The cards with ex, V and the like are filed without an English name, but the ordinary card of that Pokemon has one."""
    if native in TRAINERS:
        return TRAINERS[native]
    m = re.match(r"^基本(草|火|水|雷|超|斗|恶|钢|妖)能量$", native)
    if m:
        return "Basic %s Energy" % KIND[m.group(1)]
    m = re.match(r"^(.*?)\s*(ex|EX|GX|VMAX|VSTAR|V-UNION|V)?$", native)
    body, tail, out = m.group(1), m.group(2), []
    for one in body.split("&"):
        head = ""
        for c, e in FIRST.items():
            if one.startswith(c):
                head, one = head + e + " ", one[len(c) :].strip()
        name = same.get(one) or (species if species and "&" not in body else "")
        if not name or CJK.search(name):
            return ""
        out.append(head + name)
    return " & ".join(out) + (" " + tail if tail else "")


# ---------- who drew the Japanese cards ----------


def learn_artists(ask, pause):
    """The open database lists every card by each artist. A name is only used when set, number and Japanese name all agree."""
    book = read("artists.json", {"asked": {}, "of": {}})
    todo = [n for n in ask("/illustrators") if isinstance(n, str) and time.time() - book["asked"].get(n, 0) > 14 * 86400]
    for k, name in enumerate(todo):
        try:
            for c in ask("/cards?illustrator=" + urllib.request.quote("eq:" + name, safe=":")):
                book["of"][c["id"]] = [name, c.get("name", "")]
            book["asked"][name] = time.time()
        except Exception as e:
            print("world: artist", name, repr(e), flush=True)
        if k % 40 == 39:
            keep("artists.json", book)
        time.sleep(pause)
    if todo:
        keep("artists.json", book)
        use_artists()


def use_artists():
    book, found = read("artists.json", {"of": {}})["of"], {}
    for i, (who, name) in book.items():
        sid, _, n = i.rpartition("-")
        if n.isdigit():
            found[(sid.lower(), int(n))] = (who, plain(name))
    for c in list(cards.values()):
        if c["lang"] == "jp" and c["native"]:
            m = re.match(r"^(\d+)(/|$)", c["number"])
            hit = found.get((sets[c["set"]]["code"].lower(), int(m.group(1)))) if m else None
            if hit and hit[1] and hit[1] == plain(c["native"]):
                c["artist"] = hit[0]
    by = {}
    for c in list(cards.values()):
        if c["artist"] and not c["copy"]:
            by.setdefault(c["artist"], []).append(c["id"])
    artists.clear()
    artists.update(by)


# ---------- reading it ----------


def is_ours(cid):
    return cid[:3] in ("jp_", "cn_", "tw_")


def image(c):
    return c.get("image") or ("/pic/low/%s.webp|/pic/high/%s.webp" % (c["id"], c["id"]) if c.get("raw") else None)


def brief(c, have=0):
    out = {"id": c["id"], "name": c["name"], "number": c["number"], "code": c["number"], "image": image(c), "lang": c["lang"]}
    if have:
        out["have"] = have
    return out


def full(c, have=0):
    s = sets[c["set"]]
    return dict(
        brief(c),
        native=c["native"],
        artist=c["artist"],
        rarity=c["rarity"],
        set=s["name"],
        setId=s["id"],
        type=c["type"],
        have=have,
        printed=LABEL[c["lang"]],
    )


def art(lang):
    return [i for i, c in list(cards.items()) if c["lang"] == lang and not c["copy"] and c["rarity"] in ART]


def newest(lang):
    return sorted((s for s in list(sets.values()) if s["lang"] == lang), key=lambda s: (s["date"], s["id"]), reverse=True)


def search(words, raw):
    """English names, or the name as printed."""
    out = {"jp": [], "cn": [], "tw": []}
    number = re.match(r"^(.*?)\s*#?0*(\d+)(/\S+)?$", words)
    for c in list(cards.values()):
        name = c["name"].lower()
        hit = words in name or bool(CJK.search(raw)) and raw in c["native"]
        if not hit and number and number.group(1):
            hit = number.group(1) in name and re.match(r"^0*%s(\D|$)" % number.group(2), c["number"]) is not None
        if hit:
            out[c["lang"]].append(c)
    return {
        k: sorted(v, key=lambda c: (c["copy"], not c["name"].lower().startswith(words), sets[c["set"]]["date"] or "0"), reverse=False)
        for k, v in out.items()
    }


def cover_of(sid):
    """The product photo of a mainland Chinese set."""
    p = read("cncovers.json", {}).get(sets[sid]["code"]) if sid in sets and sets[sid]["lang"] == "cn" else None
    return CNPICS + urllib.request.quote(p) if p else None


def raw_picture(cid):
    c = cards.get(cid)
    if not c or not c.get("raw"):
        return None
    return get(c["raw"], 9_000_000)
