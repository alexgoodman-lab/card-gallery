# Card Gallery

**100% vibe coded slop, made for fun.** I asked an AI for a Pokémon card art app my partner would use, with a tool for painting binder covers. Claude wrote the code. I had the ideas, tested it, and run it at home on [my homelab](https://github.com/alexgoodman-lab/homelab).

It isn't a product, or a showcase of my programming. It's a small, useful thing that got out of hand.

![The gallery on a phone](docs/images/gallery.png)

*This is stand-in art from the tests. The real app shows real cards.*

## What it does

- **Discover:** a random card every time you open it, full screen, one swipe to the next
- **Packs:** pretend booster packs, for the fun part without the price
- **Find:** search by card, artist or set, in English, Japanese and Chinese
- **Loved:** every card you've hearted, with sorting and search
- **Wanted:** cards you're still looking for
- **Binder pages:** plan how cards look together, in any layout, before moving the real ones
- **News:** upcoming sets, and what's in stock at the shops you add
- **Surprise cards:** pick a card, add a note, and it's the first card up next time the gallery is opened

## Paint this

![Turning a picture into lines to trace](docs/images/paint-this.png)

For painting your own binder covers and cards. Start from any card, or straighten a photo of your own. Draw a rough loop around a character, and the app:

1. finds its edge, using a small AI model that runs on your own server
2. turns it into clean lines to trace
3. prints it at the exact size you want, over several pages if it's big
4. suggests the closest paint marker for each colour

## What it's made of

Plain Python and plain JavaScript, with no framework and nothing to compile. It runs as two Docker containers: the gallery, and an edge finder that wakes up when someone's painting and gives its memory back afterwards.

| Path | What it is |
|---|---|
| `app/server.py` | The web server, English cards, packs and collections |
| `app/world.py` | Japanese and Chinese cards |
| `app/stores.py`, `track.py`, `watch.py`, `alerts.py` | Shops, things you're tracking, restocks and phone alerts |
| `app/plans.py`, `binder-pages.js` | The Wanted list and binder pages |
| `app/whats-new.js` | What's new, shown once after an update |
| `app/admin.py` | The admin page |
| `app/helper.py`, `helper_edge.py` | The edge finder |
| `app/paint*.py`, `paint*.js` | Paint this |
| `app/app.js`, `style.css`, `index.html` | Everything else on screen |
| `tests/` | About 800 checks that run against pretend websites. The AI wrote those too |

## Run it

You need Docker.

```bash
mkdir data helper && sudo chown 1000:1000 data helper
docker compose up -d
docker exec -e HOME=/tmp gallery pip install --target /data/lib pillow
docker compose restart
```

Then open `http://YOUR-SERVER:8090`. The first start downloads the card lists, and about 320 MB for the edge finder, so give it a while. The admin page is at `/#admin`.

**Keep it on your home network.** There are no logins, so anyone who can reach the page can use it.

## Run the checks

On Linux, with Python 3.13:

```bash
pip install playwright pillow pypdfium2 && playwright install chromium
python tests/test_painting.py
```

Run them one at a time from the main folder. Four of them also need copies of the card lists, and say so if they're missing.

## Fair warning

- I can explain what it does and why, but not every line of how.
- It was built for one household, on one server.
- `app.js` is over 4,000 lines long. I know.

## Where things come from

| What | From |
|---|---|
| English card lists and pictures | [TCGdex](https://tcgdex.dev), with pokemontcg.io as a backup |
| Card numbers, pack art and release dates | [TCGCSV](https://tcgcsv.com) |
| Japanese and Chinese lists | KewaiiGamer's tcgjson and PTCG-CHS-Datasets |
| English names for Chinese sets | lisiyi9680/simplified-chinese-pokemon-tcg-set-codes (MIT) |
| Artist biographies | Bulbapedia (CC BY-NC-SA 2.5, credited in the app) |
| Edge finding | SAM 2.1 small by Meta (Apache-2.0), packaged by X-AnyLabeling |
| Lettering detection | PP-OCRv3 by PaddlePaddle (Apache-2.0), packaged by RapidOCR |
| Headings font | Rounded M+ 1c ([SIL Open Font License](app/font-licence.txt)) |

This is an unofficial fan project for personal use. It isn't connected to Nintendo, Creatures, GAME FREAK or The Pokémon Company, and no card art is stored in this repo.
The code is under the [MIT License](LICENSE). The font, card data and card art belong to their owners and aren't covered by it.
