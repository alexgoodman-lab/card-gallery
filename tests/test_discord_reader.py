import sys, os, json, shutil, time

sys.dont_write_bytecode = True
sys.path.insert(0, "app")
import stores
import watch as W

F = [0]


def ok(n, c):
    F[0] += not c
    print("PASS" if c else "FAIL", n)


shutil.rmtree("j", ignore_errors=True)
os.mkdir("j")
stores.start("j")
stores.save(
    {
        "stores": [
            {"name": n, "host": h, "where": "", "page": "/"}
            for n, h in (("Corner! Cards", "cornercards.example"), ("Pretend Sports & Games", "pretendsports.example"))
        ],
        "profile": "",
    }
)
W.start("j")
k = W.setup()["key"]
sent = []
W.tell = sent.extend
H = lambda t, **a: W.heard(k, t, **a)["found"]
ok("wrong key refused", W.heard("nope", "@LCS: Pretend Sports & Games Pokemon X Booster Box") is None and W.view()["connected"] is False)
T = {
    "Restock Server (#🌲|shop-pretendsports)\n@LCS: Pretend Sports & Games Pokemon Chaos Rising Checklane Blister Pack/Case — Pack": [
        "Pokemon Chaos Rising Checklane Blister Pack/Case — Pack"
    ],
    "Restock Server (#🌲|shop-pretendsports)\n@LCS: Pretend Sports & Games Pokemon Chaos Rising Checklane Blister Pack/Case — Inner (16 Packs)": [],
    "Restock Server\n@LCS: Pretend Sports & Games Pokemon Chaos Rising Checklane Blister Pack/Case — Sealed Case (18 Inners)": [],
    "Restock Server\n@LCS: Pretend Sports & Games 📅 Not orderable · Pokemon Flowing Fists Checklane Blister Pack / Box PRE ORDER — Case (18 Inners)": [],
    "Restock Server\n@LCS: Pretend Sports & Games 1992 Comic Images Spider-Man II 30th Anniversary Pack / Box — Pack": [],
    "#🌲|shop-cornercards\n@LCS: Corner! Cards Pokemon Delta Reign Elite Trainer Box": ["Pokemon Delta Reign Elite Trainer Box"],
    "#🌲|shop-cornercards\n@LCS: Corner! Cards Pitch Black Booster Box": ["Pitch Black Booster Box"],
    "#🌲|shop-luckypebble\n@LCS: Lucky Pebble Games Pokémon 151 Booster Bundle": ["Pokémon 151 Booster Bundle"],
    "#general\nhey anyone at the Pokemon league tonight?": [],
    "": [],
}
for t, want in T.items():
    if t:
        got = H(t)
        ok(repr(t[-60:]) + " → " + str(got), got == want)
ok("same thing twice in six hours: once", H("#🌲|shop-cornercards\n@LCS: Corner! Cards Pokemon Delta Reign Elite Trainer Box") == [])
ok("again tomorrow: yes", len(H("@LCS: Corner! Cards Pokemon Delta Reign Elite Trainer Box", now=time.time() + 90000)) == 1)
v = W.view()["restocks"]
ok(
    "links go to the shop's own search: " + str(v[0]["url"]),
    v[0]["url"].startswith("https://cornercards.example/search?q=Pokemon%20Delta")
    and [e["url"] for e in v if e["shop"] == "Lucky Pebble Games"] == [""],
)
ok("passed to the phone alerts", len(sent) == 5 and W.view()["connected"])
print("FAILED:", F[0])
