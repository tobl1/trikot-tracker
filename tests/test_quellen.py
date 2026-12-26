"""Vertragstests für die Shop-Anbindungen: jede Anbindung bekommt Beispieldaten im Format des echten Shops
(Shopify-JSON, WooCommerce-Store-API, Magento-HTML, IdoSell-HTML, Wix-GraphQL, JSON-LD) und muss daraus die
richtigen Artikel lesen. Ohne Netz: FakeHttp liefert die Antworten. Fällt hier etwas um, ist eine Anbindung kaputt"""
import json
import sys
from collections import Counter
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import tracker  # noqa: E402

M = tracker.Matcher(yaml.safe_load((ROOT / "watchlist.yaml").read_text(encoding="utf-8")))


class FakeHttp:
    """Antwortet nach Regeln (URL-Teilstring, optional Prüffunktion auf die Parameter) statt echter Abrufe"""
    def __init__(self, routes):
        self.routes = routes          # [(teilstring, antwort oder funktion(params) -> antwort)]
        self.calls = []
        self.count = self.limited = 0
        self.codes = Counter()
        self.gate = None
        self.last_status = None
        self.s = type("S", (), {"headers": {}})()

    def _answer(self, url, params):
        self.calls.append((url, params))
        self.count += 1
        for key, val in self.routes:
            if key in url:
                return val(params or {}) if callable(val) else val
        return None

    def get(self, url, params=None, want="json"):
        return self._answer(url, params)

    def post(self, url, json=None, headers=None):
        return self._answer(url, json)


def labels(it):
    return {l for l, _ in M.labels(it["match_text"], it.get("fyj_reissue", False), it.get("desc", ""))}


def passt(it):
    return bool(labels(it)) and M.size_ok(it["size_text"], tracker.norm(it["match_text"]))


# ---------------------------------------------------------------------------
# Shopify
# ---------------------------------------------------------------------------
def shopify_prod(title, handle, variants, tags=(), published="2026-10-04T10:00:00+02:00", body="", typ="Shirt"):
    return {"title": title, "handle": handle, "product_type": typ, "tags": list(tags), "body_html": body,
            "published_at": published, "images": [{"src": "//cdn.shopify.com/s/files/x.jpg"}], "variants": variants}


def var(title, available=True, price="79.99", o1=None):
    return {"title": title, "available": available, "price": price, "option1": o1 or title}


def test_shopify_einzelstueck_groesse_aus_titel_und_tag():
    p = shopify_prod("2019/20 - Bayern Munich - Thiago #6", "bayern-1920-thiago", [var("Default Title")], tags=["XL"],
                     body="<p>Condition: 9/10 very good</p>")
    it = tracker.shopify_to_item("VFA", "https://vfa.com", p, currency="EUR")
    assert it["url"] == "https://vfa.com/products/bayern-1920-thiago"
    assert it["image"] == "https://cdn.shopify.com/s/files/x.jpg"
    assert it["price"] == "79.99 EUR" and it["typ"] == "Shirt"
    assert passt(it) and labels(it) == {"Thiago"}
    assert tracker.condition_info(it["title"], it["desc"])[0] == "9/10"


def test_shopify_groessen_varianten_nur_verfuegbare_zaehlen():
    p = shopify_prod("2012-13 Barcelona Home Shirt", "barca-1213", [var("M"), var("XL", available=False)])
    it = tracker.shopify_to_item("Shop", "https://s.com", p)
    assert it["size_text"] == "__keine__" and not passt(it)          # XL ausverkauft, nur M da
    p["variants"][1]["available"] = True
    it = tracker.shopify_to_item("Shop", "https://s.com", p)
    assert it["size_text"] == "XL" and passt(it)
    assert tracker.shopify_to_item("Shop", "https://s.com", shopify_prod("x", "x", [var("XL", available=False)])) is None


def test_shopify_full_blaettert_und_sammelt_zeitstempel():
    page1 = [shopify_prod(f"Shirt {i}", f"h{i}", [var("XL")]) for i in range(250)]
    page2 = [shopify_prod("2012-13 Barcelona Home Shirt (XL)", "barca", [var("Default Title")])]
    http = FakeHttp([("/products.json", lambda p: {"products": page1 if p["page"] == 1 else page2 if p["page"] == 2 else []})])
    stamps = []
    items, n = tracker.shopify_full(http, "Shop", "https://s.com", currency="GBP", stamps=stamps)
    assert n == 251 and len(stamps) == 251 and len(http.calls) == 2   # Seite 2 hat < 250 Artikel: Schluss
    assert any(passt(it) for it in items)


def test_shopify_recent_stoppt_bei_alten_artikeln():
    old = "2020-01-01T10:00:00+00:00"
    page1 = [shopify_prod(f"Shirt {i}", f"h{i}", [var("XL")], published=old if i == 249 else tracker.now().isoformat())
             for i in range(250)]
    http = FakeHttp([("/products.json", lambda p: {"products": page1})])
    items, n = tracker.shopify_recent(http, "Shop", "https://s.com")
    assert n == 250 and len(http.calls) == 1


def test_shopify_suche_vorfilter_ueber_handle():
    page = '<a href="/products/2012-13-barcelona-home-shirt-thiago-11-xl">x</a><a href="/products/random-cap">y</a>'
    js = {"title": "2012-13 Barcelona Home Shirt Thiago #11 (XL)", "handle": "2012-13-barcelona-home-shirt-thiago-11-xl",
          "variants": [{"title": "Default Title", "available": True, "price": 8999, "option1": "Default Title"}],
          "images": ["//cdn.shopify.com/y.jpg"], "type": "Shirt"}
    http = FakeHttp([("/search", page), (".js", js)])
    items, n = tracker.shopify_search(http, "Shop", "https://s.com", ["thiago"], M, "EUR")
    assert n == 2 and len(items) == 1
    assert items[0]["price"] == "89.99 EUR" and passt(items[0])
    assert not any("random-cap" in u for u, _ in http.calls if u.endswith(".js"))   # Mütze nicht nachgeladen


# ---------------------------------------------------------------------------
# WooCommerce
# ---------------------------------------------------------------------------
def woo_prod(name, sizes, in_stock=True, price="12999"):
    return {"name": name, "permalink": "https://w.com/p/" + name.replace(" ", "-").lower(), "is_in_stock": in_stock,
            "attributes": [{"name": "Size", "terms": [{"name": s} for s in sizes]}],
            "prices": {"price": price, "currency_code": "EUR", "currency_minor_unit": 2},
            "images": [{"src": "https://w.com/i.jpg"}], "description": "<p>Zustand: 8/10</p>"}


def test_woo_groesse_preis_bestand():
    it = tracker.woo_to_item("RB", woo_prod("Bayern 2013/14 Thiago #6 Shirt", ["XL"]))
    assert it["price"] == "129.99 EUR" and it["size_text"] == "XL" and passt(it)
    assert tracker.woo_to_item("RB", woo_prod("x", ["XL"], in_stock=False)) is None
    assert not passt(tracker.woo_to_item("RB", woo_prod("Bayern 2013/14 Thiago #6 Shirt", ["L"])))


def test_woo_run_blaettert():
    full = [woo_prod(f"Shirt {i}", ["XL"]) for i in range(100)]
    http = FakeHttp([("/wc/store", lambda p: full if p.get("page") == 1 else [woo_prod("Spain 2010 Home Shirt Thiago", ["XXL"])])])
    items, n = tracker.woo_run(http, "RB", "https://w.com/wp-json/wc/store/v1/products")
    assert n == 101 and any(passt(it) for it in items)


# ---------------------------------------------------------------------------
# Classic Football Shirts (Magento-Suchseite)
# ---------------------------------------------------------------------------
CFS_PAGE = """<ol><li class="product-item"><a href="/2020-21-liverpool-away-shirt-thiago-6-8-10-xl-liva1.html">
<img alt="2020-21 Liverpool Away Shirt Thiago #6 - 8/10 - (XL)" src="https://cfs.img/a.jpg"></a>
<span class="price">£89.99</span></li>
<li class="product-item"><a href="/2015-16-psg-home-shirt-t-silva-2-m.html"><img alt="2015-16 PSG Home Shirt T.Silva #2 (M)"></a></li></ol>"""


def test_cfs_suche_liest_titel_preis_bild():
    http = FakeHttp([("/catalogsearch/result/", CFS_PAGE)])
    items, n = tracker.cfs_run(http, "CFS", "https://cfs.co.uk", ["thiago"])
    assert n == 2 and len(http.calls) == 2              # Seite 2 liefert nichts Neues: Schluss
    thiago = [it for it in items if passt(it)]
    assert len(thiago) == 1 and thiago[0]["price"] == "£89.99"
    assert thiago[0]["url"] == "https://cfs.co.uk/2020-21-liverpool-away-shirt-thiago-6-8-10-xl-liva1.html"
    assert tracker.condition_info(thiago[0]["title"], "")[0] == "8/10"


# ---------------------------------------------------------------------------
# Classic-Shirts (IdoSell)
# ---------------------------------------------------------------------------
IDO_SEARCH = """<div class="product" data-product_id="1"><a class="product__name" href="/product-eng-1-2013-14-bayern.html">
2013-14 BAYERN MUNCHEN *THIAGO* SHIRT</a><strong class="price">£54.99<span>x</span></strong><img src="/img/1.jpg"></div>
<div class="product" data-product_id="2"><a class="product__name" href="/product-eng-2-cap.html">BAYERN CAP</a></div>"""
IDO_DETAIL = """<div class="projector_sizes__name">L</div><div class="projector_sizes__name">XL</div>"""


def test_idosell_sammelangebot_groesse_von_produktseite():
    http = FakeHttp([("/search.php", IDO_SEARCH), ("product-eng-1", IDO_DETAIL)])
    items, n = tracker.idosell_run(http, "Classic-Shirts", "https://classic-shirts.com", ["thiago"], M)
    assert n == 2 and len(items) == 1
    it = items[0]
    assert it["size_text"] == "L XL" and it["price"] == "£54.99" and it["pruefen"] and passt(it)
    assert it["image"] == "https://classic-shirts.com/img/1.jpg"


# ---------------------------------------------------------------------------
# Wix (neuer Katalog V3: Kategorie "All Products" suchen)
# ---------------------------------------------------------------------------
def test_wix_v3_sucht_kategorie_all_products():
    prod = {"id": "1", "name": "Spain 2010 Away Shirt", "urlPart": "spain-2010-away", "price": 95, "currency": "EUR",
            "isInStock": True, "media": [{"url": "abc.jpg"}], "options": [{"title": "Size", "selections": [{"value": "XL"}]}],
            "description": '{"nodes":[{"textData":{"text":"Condition: Excellent"}}]}'}

    def post(body):
        if "categories" in body.get("query", ""):
            return {"data": {"catalog": {"categories": {"list": [{"id": "c1", "name": "Shirts"}, {"id": "c9", "name": "All Products"}]}}}}
        lst = [prod] if body["variables"]["cid"] == "c9" else []
        return {"data": {"catalog": {"category": {"productsWithMetaData": {"totalCount": len(lst), "list": lst}}}}}
    http = FakeHttp([("access-tokens", {"apps": {tracker.WIX_STORES_APP: {"instance": "tok"}}}), ("storefront-web/api", post)])
    items, n = tracker.wix_run(http, "089kits", "https://www.089kits.de")
    assert n == 1 and len(items) == 1
    it = items[0]
    assert it["url"] == "https://www.089kits.de/product-page/spain-2010-away" and it["price"] == "95 EUR"
    assert it["image"] == "https://static.wixstatic.com/media/abc.jpg" and passt(it)
    assert tracker.condition_info(it["title"], it["desc"])[0] == "Excellent"


# ---------------------------------------------------------------------------
# Eigene Shopsysteme (Such-Ergebnisseite + Produktseite mit JSON-LD)
# ---------------------------------------------------------------------------
HTML_CFG = {"suche": "/suche?q={q}", "link": "a.product-url", "groessen": "select.size option"}
HTML_SEARCH = """<a class="product-url" href="/p/thiago-bayern">Adidas FC Bayern Trikot 6 Thiago Alcantara 2015/16 heim € 99,99</a>
<a class="product-url" href="/p/schal">FC Bayern Schal</a>"""
HTML_PRODUCT = """<script type="application/ld+json">{"@type": "Product", "description": "Zustand: sehr gut",
"image": ["/img/t.jpg"], "offers": {"price": "99.99", "priceCurrency": "EUR", "availability": "https://schema.org/InStock"}}</script>
<select class="size"><option>XL</option></select>"""
HTML_SOLD = HTML_PRODUCT.replace("InStock", "OutOfStock")


def test_html_anbindung():
    http = FakeHttp([("/suche", HTML_SEARCH), ("/p/thiago-bayern", HTML_PRODUCT)])
    items, n = tracker.html_run(http, "Originaltrikot", "https://ot.de", ["thiago"], M, HTML_CFG)
    assert n == 2 and len(items) == 1
    it = items[0]
    assert it["title"] == "Adidas FC Bayern Trikot 6 Thiago Alcantara 2015/16 heim"   # Preis abgeschnitten
    assert it["price"] == "99.99 EUR" and it["size_text"] == "XL" and it["image"] == "https://ot.de/img/t.jpg"
    assert passt(it)
    http = FakeHttp([("/suche", HTML_SEARCH), ("/p/thiago-bayern", HTML_SOLD)])
    assert tracker.html_run(http, "Originaltrikot", "https://ot.de", ["thiago"], M, HTML_CFG)[0] == []   # verkauft


# ---------------------------------------------------------------------------
# FindYourJersey
# ---------------------------------------------------------------------------
def fyj_row(desc, url, reissue="false", size="XL"):
    return {"description": desc, "sourceUrl": url, "isReissue": reissue, "size": size, "currentValue": 50,
            "currency": "GBP", "sourceType": "retailer", "imageUrl": "https://i/x.jpg", "player": None, "team": "x"}


def test_fyj_filtert_marktplaetze_direkte_shops_und_zaehlt_nachbauten(monkeypatch):
    rows = [fyj_row("2013-14 Bayern Thiago #6 Shirt XL", "https://www.kitshop.com/a"),
            fyj_row("2013-14 Bayern Thiago #6 Shirt XL (Reissue)", "https://www.kitshop.com/b", reissue="true"),
            fyj_row("Thiago Bayern Trikot", "https://www.ebay.de/itm/1"),
            fyj_row("Thiago Bayern Trikot", "https://vfa.com/products/x"),
            dict(fyj_row("2013-14 Bayern Thiago #6 Shirt XL", "https://brechodofutebol.com/p"), currency="BRL")]   # nicht Europa
    tracker.FYJ_DOMAIN_STATS.clear()
    http = FakeHttp([("findyourjersey", lambda p: rows if p.get("page") == 1 and p.get("search") == "thiago" else [])])
    m = tracker.Matcher({"spieler": [{"name": "Thiago", "suche": ["thiago"], "prioritaet": "hoch"}]})
    items, n = tracker.fyj_run(http, m, True, skip_domains={"vfa.com"})
    assert {it["url"] for it in items} == {"https://www.kitshop.com/a", "https://www.kitshop.com/b"}
    # XL und XXL werden einzeln abgefragt, doppelte Zeilen fasst erst die Auswertung über die URL zusammen
    assert [it["fyj_reissue"] for it in items] == [False, True, False, True]   # "true" kommt als Text
    assert tracker.FYJ_DOMAIN_STATS["kitshop.com"] == [4, 2]               # XL und XXL abgefragt: doppelt gezählt


# ---------------------------------------------------------------------------
# Seitenprüfung (verkauft? Hersteller?)
# ---------------------------------------------------------------------------
def test_check_page_json_ld():
    page = """<script type="application/ld+json">{"@graph": [{"@type": "Product", "description": "CONDITION: 8/10",
    "brand": {"name": "Official"}, "offers": [{"availability": "http://schema.org/OutOfStock"}]}]}</script>"""
    res = tracker.check_page(FakeHttp([("x.com", page)]), "https://x.com/p")
    assert res == {"verfuegbar": False, "desc": "CONDITION: 8/10", "marke": "Official"}
    assert tracker.check_page(FakeHttp([]), "https://x.com/p") is None   # Seite nicht erreichbar


# ---------------------------------------------------------------------------
# Ehrliche Quellenwerte, sicheres Speichern, Postausgang
# ---------------------------------------------------------------------------
import trikot.melden  # noqa: E402
import trikot.quellen  # noqa: E402
import trikot.speicher  # noqa: E402
from trikot.lauf import stock_collapse  # noqa: E402


def run_shop_mit(monkeypatch, http, shop):
    monkeypatch.setattr(trikot.quellen, "Http", lambda *a, **k: http)
    return trikot.quellen.run_shop(shop, "full", M, {}, {})


def test_run_shop_meldet_sperre_statt_keine_produkte(monkeypatch):
    http = FakeHttp([])
    http.codes[403] = 2                     # Shop blockt Server-Adressen
    items, st = run_shop_mit(monkeypatch, http, {"name": "CFS", "url": "https://cfs.co.uk", "plattform": "cfs"})
    assert items == [] and st["fehler"].startswith("gesperrt (HTTP 403)")


def test_run_shop_keine_produkte_mit_codes(monkeypatch):
    http = FakeHttp([])
    http.codes[404] = 1
    _, st = run_shop_mit(monkeypatch, http, {"name": "CFS", "url": "https://cfs.co.uk", "plattform": "cfs"})
    assert st["fehler"] == "keine Produkte erhalten (HTTP 404 ×1)"


def test_run_shop_ok_mit_hinweis(monkeypatch):
    http = FakeHttp([("/catalogsearch/result/", CFS_PAGE)])
    http.codes[404] = 3                      # einzelne tote Links sind kein Fehler, aber sichtbar
    items, st = run_shop_mit(monkeypatch, http, {"name": "CFS", "url": "https://cfs.co.uk", "plattform": "cfs"})
    assert items and st["fehler"] == "" and st["info"] == "HTTP 404 ×3"


def test_bestandseinbruch_dreimal_dann_echt():
    c = {}
    assert stock_collapse(c, "VFA", 25000, 24000) == ""                      # normal
    assert stock_collapse(c, "VFA", 9000, 25000).startswith("Bestandseinbruch: 9000 statt 25000")
    assert stock_collapse(c, "VFA", 9000, 25000).startswith("Bestandseinbruch")
    assert stock_collapse(c, "VFA", 9000, 25000) == ""                         # 3. Mal: gilt als echt
    assert stock_collapse({}, "Klein", 10, 80) == ""                           # kleine Shops nicht prüfen
    c = {"VFA": 1}
    assert stock_collapse(c, "VFA", 24000, 25000) == "" and "VFA" not in c     # erholt: Zähler weg


def test_kaputte_datei_bricht_ab(tmp_path):
    f = tmp_path / "seen.json"
    f.write_text('{"a": 1', encoding="utf-8")                                    # abgeschnitten
    with pytest.raises(trikot.speicher.DatenFehler):
        trikot.speicher.load_json(f, {}, strict=True)
    assert trikot.speicher.load_json(f, {"leer": True}) == {"leer": True}       # unkritische Dateien: Standard
    assert trikot.speicher.load_json(tmp_path / "fehlt.json", [], strict=True) == []


def test_speichern_ohne_zwischendatei(tmp_path):
    f = tmp_path / "x" / "status.json"
    trikot.speicher.save_json(f, {"b": 2, "a": 1})
    assert json.loads(f.read_text(encoding="utf-8")) == {"a": 1, "b": 2}
    assert not list(f.parent.glob("*.tmp"))


def test_postausgang(tmp_path, monkeypatch):
    monkeypatch.setattr(trikot.speicher, "OUTBOX_FILE", tmp_path / "postausgang.json")
    trikot.melden.POSTAUSGANG.clear()
    trikot.melden.push("🔥 Thiago · Shop", "Text", 5, "https://x", "https://img", ["fire"])
    trikot.melden.push("⚽ 2 neue Treffer", "Text", 3)
    assert trikot.melden.save_outbox() == 2 and not trikot.melden.POSTAUSGANG
    saved = json.loads((tmp_path / "postausgang.json").read_text(encoding="utf-8"))
    assert [e["title"] for e in saved] == ["🔥 Thiago · Shop", "⚽ 2 neue Treffer"]
    from cryptography.hazmat.primitives.asymmetric import ec
    from trikot import webpush
    key = ec.generate_private_key(ec.SECP256R1())
    st = {"push_abos": {"a": {"blob": webpush.seal_abo({"endpoint": "https://web.push.apple.com/x", "keys": {"p256dh": "x", "auth": "y"}},
                                                       webpush.public_key_b64(key)), "seit": "1"}}}
    monkeypatch.setattr(trikot.melden.webpush, "send", lambda s, msg, k: 201 if msg["title"].startswith("🔥") else 500)
    sent, left, dropped, problems = trikot.melden.send_outbox(st, key)
    assert (sent, left, dropped) == (1, 1, 0)                                    # einer klappt, einer bleibt
    assert st["push_zuletzt"]                                                    # App prüft damit den Empfang
    left = json.loads((tmp_path / "postausgang.json").read_text(encoding="utf-8"))
    assert [e["title"] for e in left] == ["⚽ 2 neue Treffer"]
    left[0]["zeit"] = "2020-01-01T00:00:00+00:00"                               # zu alt: verwerfen
    (tmp_path / "postausgang.json").write_text(json.dumps(left), encoding="utf-8")
    assert trikot.melden.send_outbox(st, key)[:3] == (0, 0, 1)


def test_probelauf_schreibt_nichts_in_den_postausgang(capsys):
    trikot.melden.POSTAUSGANG.clear()
    trikot.melden.push("Titel", "Text", dry=True)
    assert not trikot.melden.POSTAUSGANG and "[PUSH p3] Titel" in capsys.readouterr().out


# ---------------------------------------------------------------------------
# Neuheiten-Radar
# ---------------------------------------------------------------------------
import datetime as _dt  # noqa: E402

from trikot.lauf import radar_due, radar_job, radar_shops  # noqa: E402


def test_radar_kleine_seiten_weiterblaettern_nur_wenn_alles_neu():
    t = tracker.now()
    neu = lambda i: shopify_prod(f"Shirt {i}", f"h{i}", [var("XL")], published=(t - _dt.timedelta(minutes=i)).isoformat())
    page1 = [neu(i) for i in range(40)]                           # alle 40 neuer als die letzte Prüfung
    page2 = [neu(i) for i in range(40, 80)]
    http = FakeHttp([("/products.json", lambda p: {"products": page1 if p["page"] == 1 else page2})])
    items, n = tracker.shopify_newest(http, "Shop", "https://s.com", "EUR", since=t - _dt.timedelta(minutes=50))
    assert n == 80 and len(http.calls) == 2 and all(c[1]["limit"] == 40 for c in http.calls)
    http = FakeHttp([("/products.json", lambda p: {"products": page1})])
    tracker.shopify_newest(http, "Shop", "https://s.com", "EUR", since=t - _dt.timedelta(minutes=10))
    assert len(http.calls) == 1                                   # Seite reicht schon bis zur letzten Prüfung


def test_radar_faellig_und_auswahl():
    t = tracker.now()
    assert radar_due({}, t)
    assert not radar_due({"radar_zeit": (t - _dt.timedelta(minutes=10)).isoformat()}, t)
    assert radar_due({"radar_zeit": (t - _dt.timedelta(minutes=30)).isoformat()}, t)
    shops = [{"name": "A", "url": "https://a.com"}, {"name": "B", "url": "https://b.com/"},
             {"name": "C", "url": "https://c.com", "plattform": "wix"}, {"name": "D", "url": "https://d.com", "sperren": "ja"},
             {"name": "E", "url": "https://e.com"}, {"name": "F", "url": "https://f.com", "plattform": "cfs"}]
    platforms = {"https://a.com": "shopify", "https://b.com": "woo:https://b.com/wp-json/wc/store/v1/products",
                 "https://d.com": "shopify", "https://e.com": "unbekannt"}
    assert [s["name"] for s in radar_shops(shops, platforms)] == ["A", "B"]
    job = radar_job({"name": "A", "url": "https://a.com"}, {"A": t.isoformat()})
    assert job["_seit"] == t and radar_job({"name": "X", "url": "x"}, {})["_seit"] is None


def test_run_shop_radar_spart_waehrungsabfrage(monkeypatch):
    http = FakeHttp([("/products.json", {"products": [shopify_prod("2019/20 Bayern Munich Thiago #6 (XL)", "t", [var("Default Title")])]})])
    shop = {"name": "VFA", "url": "https://vfa.com", "_seit": None}
    items, st = run_shop_mit_modus(monkeypatch, http, shop, "radar", {"https://vfa.com": "shopify"}, {"https://vfa.com": "EUR"})
    assert len(items) == 1 and items[0]["price"] == "79.99 EUR" and st["fehler"] == ""
    assert not any("cart.js" in u for u, _ in http.calls)        # gemerkte Währung genügt


def run_shop_mit_modus(monkeypatch, http, shop, mode, platforms, currencies):
    monkeypatch.setattr(trikot.quellen, "Http", lambda *a, **k: http)
    return trikot.quellen.run_shop(shop, mode, M, platforms, currencies)


def test_token_erinnerung():
    from trikot.lauf import token_reminder
    end = _dt.date.fromisoformat(tracker.CRON_TOKEN_ABLAUF)
    assert token_reminder(end - _dt.timedelta(days=60)) == []
    assert "läuft am" in token_reminder(end - _dt.timedelta(days=10))[0][1]
    assert "abgelaufen" in token_reminder(end + _dt.timedelta(days=1))[0][1]


def test_shop_mit_passwortseite(monkeypatch):
    http = FakeHttp([])
    http.codes[401] = 1
    _, st = run_shop_mit(monkeypatch, http, {"name": "Kick It", "url": "https://k.de", "plattform": "cfs"})
    assert st["fehler"].startswith("geschlossen (Passwortseite")


def test_thiago_immer_mit_push():
    from trikot.lauf import stays_silent
    thiago, hsv = {"labels": ["Thiago"]}, {"labels": ["HSV 1990-2016"]}
    assert not stays_silent(thiago, False, True, set())              # neue Quelle: Thiago trotzdem einzeln
    assert stays_silent(hsv, False, True, set())                      # andere: still, Sammelnachricht
    assert stays_silent(hsv, False, False, {"HSV 1990-2016"})        # neue Kategorie: still
    assert not stays_silent(hsv, False, False, set())
    assert stays_silent(thiago, True, False, set())                   # Erstlauf: alles still


# Meldungen vom 05.10.2026 (VFA: Hose, Trainingsshirt, falsches Größen-Schlagwort; trikotcult "drittes Trikot")
def test_vfa_produktart_short_ist_hose():
    assert M.type_excluded("Short") and M.type_excluded("Shorts") and not M.type_excluded("Maillot")


def test_beschreibung_training_und_hose():
    from trikot.zustand import desc_excluded
    assert desc_excluded("Etat : Excellent Taille : XL Le maillot en détail : Maillot d'entrainement porté par les Blaugrana",
                         "2009/10 - Barcelone (XL)") == "Beschreibung: Trainingsshirt"
    assert desc_excluded("Etat : Neuf Le short en détail : Short en excellent état", "2008/09 - Barcelone (XL)") == "Beschreibung: Hose"
    assert desc_excluded("Etat : Excellent Le maillot en détail : Maillot domicile porté par Messi", "2009/10 - Barcelone (XL)") == ""
    # 06.10.2026: Torwarttrikot nur in der Beschreibung
    assert desc_excluded("Le maillot en détail : Maillot gardien possédant un design original. Joueurs : Víctor Valdés",
                         "2012/13 - Barcelone (XL)") == "Beschreibung: Torwarttrikot"
    assert desc_excluded("Spain National Team 2010 World Cup Away Fan Kit Official Product Size: XL Condition: Excellent "
                         "Manufacturer: In-House Color: Blue", "Spain 2010 World Cup - Fan Kit").startswith("Beschreibung: kein Original")
    assert desc_excluded("Size: XL Condition: Excellent Manufacturer: Adidas Color: Red", "Spain 2010 Home") == ""
    assert not M.labels("2012-13 Barcelona Nike Reversible Padded Bench Coat - 8/10 - (XL)")
    assert desc_excluded("Home shirt. Our goalkeeper Valdés kept 20 clean sheets", "Barcelona 2010/11 Home XL") == ""


def test_groesse_im_titel_schlaegt_schlagwort():
    p = shopify_prod("2009/10 - Barcelone (L)", "b", [var("Default Title")], tags=["Taille XL"])
    assert not passt(tracker.shopify_to_item("VFA", "https://vfa.com", p))
    p = shopify_prod("2009/10 - Barcelone (XL)", "b", [var("Default Title")], tags=["Taille XL"])
    assert passt(tracker.shopify_to_item("VFA", "https://vfa.com", p))
    p = shopify_prod("Real Madrid drittes Trikot 2012/13 - M", "r", [var("Default Title")], tags=["XL"])
    assert tracker.shopify_to_item("Trikotcult", "https://t.de", p)["size_text"] == "Real Madrid drittes Trikot 2012/13 - M"
    p = shopify_prod("FC Barcelona Heimtrikot 2009/10", "f", [var("Default Title")], tags=["XL"])   # ohne Größe im Titel
    assert passt(tracker.shopify_to_item("Trikotcult", "https://t.de", p))


def test_drittes_trikot_ist_third():
    from test_matching import M_LFC   # Matcher mit dem früheren Eintrag Liverpool Third 2022/23
    assert {l for l, _ in M_LFC.labels("Liverpool FC drittes Trikot 2022/23 - XL")} == {"Liverpool Third 2022/23"}
    assert {l for l, _ in M.labels("Liverpool FC Heimtrikot 2022/23 - XL")} == set()
    assert {l for l, _ in M.labels("Chamarra Brasil 94 2006")} == set()


# ---------------------------------------------------------------------------
# Prüfen vor dem Push
# ---------------------------------------------------------------------------
import trikot.pruefung  # noqa: E402
from trikot.pruefung import hold_unchecked  # noqa: E402


def entry(url, **kw):
    e = {"url": url, "title": "2009-10 BARCELONA SHIRT XL", "labels": ["Barça 2008-2013"], "prios": ["hoch"],
         "last": "T", "shop": "Classic-Shirts", "pruefen": True}
    e.update(kw)
    return e


def test_ungepruefte_treffer_warten_auf_die_seitenpruefung():
    ts = tracker.now().isoformat()
    a = entry("https://classic-shirts.com/a")                                  # Prüfung gescheitert (z. B. 429)
    b = entry("https://classic-shirts.com/b", geprueft=ts)                     # geprüft: sofort pushen
    c = entry("https://topbinz.co.uk/c", pruef_fehler=403)                     # gesperrt: nicht prüfbar, pushen
    d = entry("https://vfa.com/products/d", pruefen=False)                     # Shopify direkt: keine Prüfung nötig
    out = hold_unchecked([a, b, c, d], {}, ts)
    assert out == [b, c, d] and a["push_offen"] == ts and c["ungeprueft"] and "ungeprueft" not in b


def test_zurueckgehaltene_werden_spaeter_freigegeben_oder_verworfen():
    t0 = (tracker.now() - _dt.timedelta(hours=2)).isoformat()
    ts = tracker.now().isoformat()
    ok = entry("https://x/ok", push_offen=t0, geprueft=ts)
    weg = entry("https://x/weg", push_offen=t0, geprueft=ts, aussortiert="Hersteller Official")
    noch = entry("https://x/noch", push_offen=t0)
    alt = entry("https://x/alt", push_offen=(tracker.now() - _dt.timedelta(hours=30)).isoformat())
    seen = {e["url"]: e for e in (ok, weg, noch, alt)}
    out = hold_unchecked([], seen, ts)
    assert out == [ok, alt] and alt["ungeprueft"]
    assert "push_offen" not in weg and noch["push_offen"] == t0


def test_freigegebener_treffer_zaehlt_ab_der_push_als_neu():
    t0 = (tracker.now() - _dt.timedelta(hours=2)).isoformat()
    ts = tracker.now().isoformat()
    neu = entry("https://x/neu", first=t0, push_offen=t0, geprueft=ts)
    billiger = entry("https://x/alt", first="2026-09-01T00:00:00+00:00", push_offen=t0, geprueft=ts)   # alter Treffer
    assert hold_unchecked([], {"a": neu, "b": billiger}, ts) == [neu, billiger]
    assert neu["first"] == ts and billiger["first"] == "2026-09-01T00:00:00+00:00"


def test_seitenpruefung_zaehlt_fehler_und_sortiert_aus(monkeypatch):
    ts = tracker.now().isoformat()
    official = """<script type="application/ld+json">{"@type": "Product", "description": "CONDITION: 8/10",
    "brand": {"name": "Official"}, "offers": [{"availability": "InStock"}]}</script>"""

    class H(FakeHttp):
        def get(self, url, params=None, want="json"):
            self.last_status = {"ok": 200, "voll": 429, "weg": 404}[url.rsplit("/", 1)[1]]
            return official if self.last_status == 200 else None
    monkeypatch.setattr(trikot.pruefung, "Http", lambda *a, **k: H([]))
    seen = {k: entry(f"https://classic-shirts.com/{k}", last=ts) for k in ("ok", "voll", "weg")}
    n, fails = trikot.pruefung.enrich(seen, ts, 10, M)
    assert n == 3 and seen["ok"]["aussortiert"] == "Hersteller Official" and seen["ok"]["geprueft"] == ts
    assert seen["voll"]["pruef_fehler"] == 429 and "geprueft" not in seen["voll"]
    assert seen["weg"]["verkauft"] == ts
    assert dict(fails["classic-shirts.com"]) == {429: 1, 404: 1}


# ---------------------------------------------------------------------------
# Vereinsfilter mit Kontext (Schlagwörter, Produktart, Produktadresse)
# ---------------------------------------------------------------------------
def test_vereinsfilter_nutzt_schlagwoerter():
    p = shopify_prod("Thiago #6 Away Shirt XL", "away-shirt-thiago-6", [var("Default Title")], tags=["Liverpool", "Premier League"])
    it = tracker.shopify_to_item("Shop", "https://s.com", p)
    assert {l for l, _ in M.labels(it["match_text"], ctx=it["ctx"])} == {"Thiago"}
    assert M.labels(it["match_text"]) == []                                  # ohne Kontext: Verein fehlt
    p = shopify_prod("Thiago #6 Away Shirt XL", "away-shirt-thiago-6", [var("Default Title")], tags=["PSG"])
    it = tracker.shopify_to_item("Shop", "https://s.com", p)
    assert M.labels(it["match_text"], ctx=it["ctx"]) == []                   # anderer Verein: weiter nein
    # Titel nennt anderen Verein: Kontext zählt nicht (Henry nur Arsenal, Shop-Schlagwort "Arsenal")
    assert M.labels("Henry Barcelona TREBLE SEASON 2008 2009 Away Soccer Jersey Shirt XL", ctx="arsenal barcelona") == []
    # Kontext ersetzt nie den Spielernamen und gilt nicht für Sondertrikots
    assert M.labels("Away Shirt 2021/22 XL", ctx="liverpool thiago") == []


def test_woo_kontext_aus_kategorien():
    p = woo_prod("Thiago Alcantara #6 Shirt", ["XL"])
    p["categories"] = [{"name": "FC Bayern München"}]
    it = tracker.woo_to_item("RB", p)
    assert {l for l, _ in M.labels(it["match_text"], ctx=it["ctx"])} == {"Thiago"}


# ---------------------------------------------------------------------------
# Gekappte Kataloge: Thiago-Vereine über Kollektionen
# ---------------------------------------------------------------------------
def test_kollektionen_der_thiago_vereine():
    terms = M.high_team_terms()
    assert {"bayern", "liverpool", "barcelone", "espagne"} <= set(terms)
    cols = [{"handle": "fc-barcelone-tous-les-maillots", "title": "FC Barcelone", "products_count": 6844},
            {"handle": "bayern-munichtouslesmaillots", "title": "Bayern Munich", "products_count": 3572},
            {"handle": "france-tous-les-maillots", "title": "France", "products_count": 23341},
            {"handle": "juventus-tous-les-maillots", "title": "Juventus", "products_count": 4449},
            {"handle": "espagne", "title": "Espagne", "products_count": 1577}]
    http = FakeHttp([("/collections.json", {"collections": cols})])
    assert tracker.shopify_collections(http, "https://vfa.com", terms) == [
        "fc-barcelone-tous-les-maillots", "bayern-munichtouslesmaillots", "espagne"]


def test_gekappter_katalog_liest_kollektionen(monkeypatch):
    big = [shopify_prod(f"Shirt {i}", f"h{i}", [var("XL")]) for i in range(250)]
    old = shopify_prod("2009/10 - Barcelone (XL)", "2009-10-barcelone-xl-3", [var("Default Title")])

    def products(p):
        return {"products": big}
    http = FakeHttp([("/collections.json", {"collections": [{"handle": "fc-barcelone", "title": "FC Barcelone",
                                                            "products_count": 1}]}),
                     ("/collections/fc-barcelone/products.json", lambda p: {"products": [old] if p["page"] == 1 else []}),
                     ("/products.json", products), ("/cart.js", {"currency": "EUR"}), ("/search", "")])
    items, st = run_shop_mit_modus(monkeypatch, http, {"name": "VFA", "url": "https://vfa.com"}, "full",
                                   {"https://vfa.com": "shopify"}, {})
    assert any(it["title"] == "2009/10 - Barcelone (XL)" for it in items)
    assert st["info"].startswith("Katalog bei 25000 gekappt, ältere Artikel per Kollektionen (1)")


# ---------------------------------------------------------------------------
# Warum Treffer, wackelige Angaben
# ---------------------------------------------------------------------------
def test_begruendung_und_groessenquelle():
    why = {}
    M.labels("2009/10 - Barcelone (XL)", why=why)
    assert why["Barça 2008-2013"] == "Team „barcelone“, Saison „2009/10“, Variante egal, ohne fremden Flock"
    why = {}
    M.labels("Thiago #6 Away Shirt XL", ctx="liverpool", why=why)
    assert why["Thiago"] == "Name „thiago“, Team laut Shop „liverpool“"
    p = shopify_prod("2012-13 Barcelona Home Shirt", "b", [var("Default Title")], tags=["XL"])
    assert tracker.shopify_to_item("S", "https://s.com", p)["size_src"] == "schlagwort"
    p = shopify_prod("2012-13 Barcelona Home Shirt (XL)", "b", [var("Default Title")])
    assert tracker.shopify_to_item("S", "https://s.com", p)["size_src"] == "titel"
    from trikot.berichte import doubt
    assert doubt({"groesse_quelle": "schlagwort"}).startswith("Größe nur aus einem Schlagwort")
    assert doubt({"push_offen": "t"}) == "Shop-Seite wird noch geprüft" and doubt({}) == ""


# Flock nur in der Beschreibung (trikotcult.de, 05.10.2026)
@pytest.mark.parametrize("desc,flock", [
    ("Heimtrikot Real Madrid aus der Saison 2023/24 in der Größe XL. Flock: Toni Kroos #8 + La Liga Badge Zustand: Sehr gut", "Toni Kroos #8"),
    ("Auswärtstrikot Hamburger SV aus der Saison 2008/09 in der Größe XL. Flock: Ruud van Nistelrooy #22 + Bundesliga Batch", "Ruud van Nistelrooy #22"),
    ("Heimtrikot Juventus Turin aus der Saison 2011/12 in der Größe L. Flock Arturo Vidal #22 Zustand: Sehr gut", "Arturo Vidal #22"),
    ("Atletico Madrid Heimtrikot. Flock: La Liga Badge Zustand: Sehr gut", ""),
    ("Flock: ohne Zustand: gut", ""),
    ("Etat : Excellent Joueurs : Henry, Touré, Iniesta, Abidal", ""),
])
def test_flock_aus_beschreibung(desc, flock):
    from trikot.zustand import desc_flock
    assert desc_flock(desc) == flock


def test_flock_aus_beschreibung_im_abgleich():
    from trikot.zustand import desc_flock
    title = "Hamburger SV Auswärtstrikot 2008/09 - XL"
    text = title + " " + desc_flock("Flock: Ruud van Nistelrooy #22 + Bundesliga Batch")
    assert {l for l, _ in M.labels(text)} >= {"HSV 1990-2016"}
    sonder = "FC Barcelona Heimtrikot 2011/12 - XL " + desc_flock("Flock: Xavi #6 + La Liga Badge Zustand: Sehr gut")
    assert M.labels(sonder) == []          # fremder Flock: kein Thiago-Sondertrikot



def test_postausgang_an_die_app(tmp_path, monkeypatch):
    from cryptography.hazmat.primitives.asymmetric import ec
    from trikot import webpush
    monkeypatch.setattr(trikot.speicher, "OUTBOX_FILE", tmp_path / "postausgang.json")
    key = ec.generate_private_key(ec.SECP256R1())
    sub = lambda n: {"endpoint": f"https://web.push.apple.com/{n}", "keys": {"p256dh": "x", "auth": "y"}}
    st = {"push_abos": {"a": {"blob": webpush.seal_abo(sub("iphone"), webpush.public_key_b64(key)), "seit": "1"},
                        "b": {"blob": webpush.seal_abo(sub("alt"), webpush.public_key_b64(key)), "seit": "2"}}}
    trikot.melden.POSTAUSGANG.clear()
    trikot.melden.push("🔥 Thiago", "Bayern 15/16", 5, "https://x")
    trikot.melden.push("✅ Push aus der App ist aktiv", "…", 4, nur_abo="a")
    trikot.melden.save_outbox()
    calls = []
    monkeypatch.setattr(trikot.melden.webpush, "send", lambda s, msg, k: calls.append((s["endpoint"], msg["title"])) or (410 if "alt" in s["endpoint"] else 201))
    sent, left, dropped, problems = trikot.melden.send_outbox(st, key)
    assert sent == 2 and left == 0
    assert ("https://web.push.apple.com/iphone", "✅ Push aus der App ist aktiv") in calls
    assert not any(t == "✅ Push aus der App ist aktiv" and "alt" in u for u, t in calls)
    assert "b" not in st["push_abos"] and problems[0][0] == "App-Push"           # erloschenes Abo ausgetragen


def test_schnellrun_ueberspringt_shopify(monkeypatch):
    http = FakeHttp([])
    items, st = run_shop_mit_modus(monkeypatch, http, {"name": "VFA", "url": "https://vfa.com"}, "priority",
                                   {"https://vfa.com": "shopify"}, {})
    assert items == [] and st["fehler"] == "" and http.calls == []          # keine einzige Anfrage
    assert "Radar" in st["info"]


# Topbinz (ShopWired): Neuheiten-Seite im Radar, 10 Sek. Pause laut robots.txt
TB_TILE = """<article class="item-box product-box" data-product-id="1"><h3 class="product-box-title item-box-title">
<a href="https://www.topbinzfootballshirts.co.uk/bayern-munich-thiago-6-2015-16-home-shirt-xl">Bayern Munich Thiago #6 2015/16 Home Shirt - XL</a></h3>
<span class="price">£95.00</span></article>"""
TB_PAGE = """<script type="application/ld+json">{"@type": "Product", "offers": {"price": "95.00", "priceCurrency": "GBP",
"availability": "https://schema.org/InStock"}, "image": "https://cdn.ecommercedns.uk/x.jpg"}</script>"""
TB = {"name": "Topbinz", "url": "https://www.topbinzfootballshirts.co.uk", "plattform": "html", "pause": 10,
      "suche": "/search/products?keywords={q}", "link": "article.product-box h3 a", "neu": "/new-in"}


def test_topbinz_radar_liest_nur_neuheiten(monkeypatch):
    made = []

    def fake(*a, **k):
        h = FakeHttp([("/new-in", TB_TILE), ("thiago-6-2015-16", TB_PAGE)])
        made.append(k.get("delay"))
        return h
    monkeypatch.setattr(trikot.quellen, "Http", fake)
    items, st = trikot.quellen.run_shop(TB, "radar", M, {}, {})
    assert made == [10.0] and len(items) == 1 and items[0]["price"] == "95.00 GBP" and passt(items[0])
    from trikot.lauf import radar_shops
    assert [s["name"] for s in radar_shops([TB], {})] == ["Topbinz"]


def test_preissenkung_in_originalwaehrung():
    from trikot.lauf import price_drop
    assert price_drop("£100.00", "£80.00") == 20
    assert price_drop("100.00 EUR", "97.00 EUR") == 0          # unter 5 %
    assert price_drop("£100.00", "120.00 EUR") == 0            # andere Währung: nicht vergleichen
    assert price_drop("79.99 EUR", "89.99 EUR") == 0           # teurer
    assert price_drop("", "50 EUR") == 0


def test_shop_wieder_offen():
    from trikot.lauf import reopened
    closed = {}
    zu = {"name": "Kick It Vintage", "fehler": "geschlossen (Passwortseite, HTTP 401), z. B. vor einem Drop", "produkte": 0}
    assert reopened(closed, [zu], "t1") == [] and closed == {"Kick It Vintage": "t1"}
    assert reopened(closed, [zu], "t2") == [] and closed == {"Kick It Vintage": "t1"}      # bleibt beim ersten Mal
    schnell = {"name": "Kick It Vintage", "fehler": "", "produkte": 0}                       # z. B. Schnell-Run ohne Shopify
    assert reopened(closed, [schnell], "t3") == []
    offen = {"name": "Kick It Vintage", "fehler": "", "produkte": 40}
    assert reopened(closed, [offen], "t4") == [("Kick It Vintage", "t1")] and closed == {}


def test_seitenpruefung_gibt_nicht_erreichbaren_shop_auf(monkeypatch):
    # 06.10.2026: Classic-Shirts nicht erreichbar, 75 Seiten x 3 Versuche x 25 s kosteten 100 Min.
    ts = tracker.now().isoformat()
    calls = []

    class H(FakeHttp):
        def get(self, url, params=None, want="json"):
            calls.append(url)
            raise tracker.requests.ConnectionError("weg")
    monkeypatch.setattr(trikot.pruefung, "Http", lambda *a, **k: H([]))
    seen = {str(i): entry(f"https://classic-shirts.com/{i}", last=ts) for i in range(10)}
    n, fails = trikot.pruefung.enrich(seen, ts, 50, M)
    assert n == len(calls) == trikot.basis.HOST_FAIL_LIMIT
    assert fails["classic-shirts.com"]["übersprungen (Shop nicht erreichbar)"] == 10 - trikot.basis.HOST_FAIL_LIMIT


def test_seitenpruefung_zeitlimit(monkeypatch):
    ts = tracker.now().isoformat()
    monkeypatch.setattr(trikot.pruefung, "Http", lambda *a, **k: FakeHttp([]))
    seen = {str(i): entry(f"https://x.com/{i}", last=ts) for i in range(4)}
    n, fails = trikot.pruefung.enrich(seen, ts, 50, M, deadline=1)
    assert n == 0 and fails["x.com"]["übersprungen (Zeitlimit)"] == 4


def test_topbinz_zustand():
    from trikot.zustand import condition_info
    desc = ('Size - XL&nbsp;*Measured flat: pit to pit x top of collar to hem.60x74 Condition rating - GOODGreat colour '
            'and fabric feel. Nameset has some wear and a large stain to the front.Sponsor - Brand - PUMASKU: 4962')
    grade, note = condition_info("Italy Gattuso #4 2006/07 Away Shirt - XL", desc)
    assert grade == "Good" and note.startswith("Condition rating - GOOD Great colour") and "stain" in note


def test_netzaussetzer_erkannt():
    from trikot.lauf import net_error
    assert net_error("ConnectionError: HTTPSConnectionPool(host='www.rb-jerseys.com', port=443): Max retries")
    assert net_error("ConnectTimeout: HTTPSConnectionPool(host='3kots.com')")
    assert not net_error("gesperrt (HTTP 403), blockt vermutlich Server-Adressen")
    assert not net_error("unvollständig, 4x gedrosselt (HTTP 429)") and not net_error(None)


def test_woo_liest_mehr_als_6000_artikel():
    pages = {}

    class H(FakeHttp):
        def get(self, url, params=None, want="json"):
            self.count += 1
            page = (params or {}).get("page", 1)
            pages[page] = True
            return [woo_prod(f"Shirt {page}-{i}", ["M"]) for i in range(100)] if page <= 65 else []
    items, n = trikot.quellen.woo.woo_run(H([]), "MCV", "https://x/wp-json/wc/store/v1/products")
    assert n == 6500 and max(pages) == 66


def test_woo_groesse_im_titel_schlaegt_merkmal():
    p = woo_prod("Netherlands 2004 Home v.NISTLEROOY 10 Large 8/10", ["XL"])
    assert tracker.woo_to_item("Trikottrader", p)["size_text"] == "Netherlands 2004 Home v.NISTLEROOY 10 Large 8/10"
    p = woo_prod("Germany 2006 Away BALLACK 13 XL 9/10", ["XL"])
    assert passt(tracker.woo_to_item("Trikottrader", p))
    p = woo_prod("FC Bayern München 2009/10 Third RIBÉRY 7", ["XL"])          # ohne Größe im Titel: Merkmal zählt
    assert passt(tracker.woo_to_item("Trikottrader", p))


def test_radar_nein():
    from trikot.lauf import radar_shops
    shops = [{"name": "A", "url": "https://a.com"}, {"name": "B", "url": "https://b.com", "radar": "nein"}]
    plats = {"https://a.com": "shopify", "https://b.com": "woo:https://b.com/wp-json/wc/store/v1/products"}
    assert [s["name"] for s in radar_shops(shops, plats)] == ["A"]


def test_sitemap_shop_webador():
    # Mr.Skully (Webador): keine Suche, alle Produkte in der Sitemap, Titel und Größe stehen in der Adresse
    sitemap = """<urlset><url><loc>https://www.mrskully.de/ueber-uns</loc></url>
    <url><loc>https://www.mrskully.de/product/1/fc-bayern-muenchen-2013-14-heimtrikot-thiago-6-gr-xl</loc></url>
    <url><loc>https://www.mrskully.de/product/2/fc-bayern-muenchen-2013-14-heimtrikot-thiago-6-gr-m</loc></url></urlset>"""
    page = """<script type="application/ld+json">{"@type": "Product", "name": "FC Bayern München 2013/14 Heimtrikot Thiago #6 Gr. XL",
    "offers": {"price": "89.95", "priceCurrency": "EUR", "availability": "https://schema.org/InStock"}}</script>"""
    http = FakeHttp([("sitemap.xml", sitemap), ("/product/1/", page), ("/product/2/", page.replace("Gr. XL", "Gr. M"))])
    cfg = {"sitemap": "/sitemap.xml", "neu": "/sitemap.xml", "suche": "/sitemap.xml?{q}"}
    items, n = tracker.html_run(http, "Mr.Skully", "https://www.mrskully.de", ["thiago", "kroos"], M, cfg)
    assert n == 2 and len(items) == 2
    xl = [it for it in items if passt(it)]
    assert len(xl) == 1 and xl[0]["title"].startswith("FC Bayern München 2013/14") and xl[0]["price"] == "89.95 EUR"
    assert sum(1 for c in http.calls if "sitemap" in c[0]) == 1          # eine Sitemap statt einer Suche je Begriff


def test_drop_termin_mit_datum():
    from trikot.rhythmus import drop_due, drop_calendar
    shop = {"name": "Nostalgic", "url": "https://n.com", "drop": ["2026-10-17 06:00"]}
    at = lambda s: _dt.datetime.fromisoformat(s)
    assert drop_due(shop, {}, at("2026-10-17T06:10:00+02:00")) == "17.10. 06:00 (Termin)"
    assert drop_due(shop, {}, at("2026-10-17T05:50:00+02:00")) is None
    assert drop_due(shop, {}, at("2026-10-17T10:00:00+02:00")) is None   # nach 3 Std. vorbei
    cal = drop_calendar([shop], {})
    assert cal == [] or cal[0]["quelle"] == "termin"                       # vergangene Termine ausgeblendet


def test_rabatte_im_dashboard(tmp_path, monkeypatch):
    """Neukunden-Rabatte aus shops.yaml landen mit Name und Domain in treffer.json (Nutzer 15.10.2026)"""
    import json
    from trikot import berichte, speicher
    monkeypatch.setattr(speicher, "DASHBOARD_FILE", tmp_path / "treffer.json")
    shops = [{"name": "Cult Kits", "url": "https://www.cultkits.com", "rabatt": "10 % auf die erste Bestellung", "versand": "ab £14.95"},
             {"name": "Ohne", "url": "https://ohne.example"}]
    berichte.write_dashboard({}, {}, "full", "2026-10-15T05:30:00+02:00", {}, shops)
    data = json.loads((tmp_path / "treffer.json").read_text())
    assert data["rabatte"] == [{"shop": "Cult Kits", "host": "cultkits.com", "text": "10 % auf die erste Bestellung"}]
    assert data["versand"] == [{"shop": "Cult Kits", "host": "cultkits.com", "text": "ab £14.95"}]


# ---------------------------------------------------------------------------
# Lightspeed (We Love Football Shirts)
# ---------------------------------------------------------------------------
def ls_prod(title, code, variant, price=49.95, available=True, desc=""):
    return {"title": title, "code": code, "variant": variant, "available": available, "description": desc,
            "url": f"https://www.welovefootballshirts.com/en/{code.lower()}.html",
            "image": "https://cdn.webshopapp.com/shops/278870/files/1/50x50x2/x.jpg",
            "price": {"price": price, "price_incl": price, "currency": "eur"}, "brand": {"title": "Nike"}}


def test_lightspeed_liest_code_und_variante():
    pages = {1: [ls_prod("FC Barcelona (XL) *BNWT", "FC_Barcelona_Nike_Home_2011-2012_XL(*BNWT)", "Size XL"),
                 ls_prod("FC Barcelona (XL)", "FC_Barcelona_Nike_Away_2012-2013_#11_Thiago_XL", "Size XL", 89.95)],
             2: [ls_prod("Senegal (XL) *BNWT", "Senegal_Puma_2022-2023_Home_M(*BNWT)", "Size M"),
                 ls_prod("FC Barcelona (XXL)", "FC_Barcelona_Nike_Home_2010-2011_XXL", "Size XXL", available=False),
                 ls_prod("Netherlands (YXL)", "Netherlands_Nike_Home_2014-2015_164(YXL)", "Size YXL (164)")]}
    http = FakeHttp([("collection/page", lambda p: None)])
    http.get = lambda url, params=None, want="json": (
        http.calls.append((url, params)) or
        {"pages": 2, "products": {str(i): x for i, x in enumerate(pages.get(int(url.split("page")[1].split(".")[0]), []))}})
    items, n = tracker.lightspeed_run(http, "WLFS", "https://www.welovefootballshirts.com")
    assert n == 5 and len(http.calls) == 2 and http.calls[0][1] == {"format": "json", "limit": 100}
    assert "/en/collection/page1.ajax" in http.calls[0][0]
    by = {it["url"].split("/en/")[1]: it for it in items}
    assert len(items) == 4                                                     # ausverkauft raus
    plain_barca = by["fc_barcelona_nike_home_2011-2012_xl(*bnwt).html"]
    assert labels(plain_barca) == {"Barça 2008-2013"} and passt(plain_barca)  # "*BNWT" ist kein Flock
    assert plain_barca["price"] == "49.95 EUR" and "/600x600x2/" in plain_barca["image"]
    assert "Thiago" in labels(by["fc_barcelona_nike_away_2012-2013_#11_thiago_xl.html"])
    assert not passt(by["senegal_puma_2022-2023_home_m(*bnwt).html"])        # Variante M schlägt "(XL)" im Titel
    assert not passt(by["netherlands_nike_home_2014-2015_164(yxl).html"])     # Kindergröße


def test_lightspeed_drittes_trikot_3th():
    mk = lambda v: tracker.lightspeed_to_item("WLFS", ls_prod("Spain (XL)", f"Spain_Adidas_{v}_2010-2011_XL", "Size XL"))
    assert labels(mk("Home")) and labels(mk("3th")) == set()   # Spanien nur Heim/Auswärts, "3th" darf nicht als Heim gelten


def test_woo_abbruch_beim_blaettern_ist_fehler(monkeypatch):
    """Football & Vintage Amsterdam 11.11.2026: Seite 2 kam mit 403, 100 statt 657 Produkte galten als ganzer Bestand"""
    full = [woo_prod(f"Shirt {i}", ["XL"]) for i in range(100)]

    def antwort(p):
        if p.get("page") == 1:
            http.last_status = 200
            return full
        http.last_status = 403
        http.codes[403] += 1
        return None
    http = FakeHttp([("/wc/store", antwort)])
    _, n = tracker.woo_run(http, "FVA", "https://w.com/wp-json/wc/store/v1/products")
    assert n == 100 and http.abgebrochen == 403
    # Ende des Katalogs (leere Seite) ist kein Abbruch
    http2 = FakeHttp([("/wc/store", lambda p: full if p.get("page") == 1 else [])])
    tracker.woo_run(http2, "FVA", "https://w.com/wp-json/wc/store/v1/products")
    assert not getattr(http2, "abgebrochen", None)


def test_run_shop_meldet_abbruch_beim_blaettern(monkeypatch):
    http = FakeHttp([("/catalogsearch/result/", CFS_PAGE)])
    http.abgebrochen = 403
    items, st = run_shop_mit(monkeypatch, http, {"name": "CFS", "url": "https://cfs.co.uk", "plattform": "cfs"})
    assert st["fehler"].startswith("unvollständig, Abruf brach nach") and "403" in st["fehler"]


def test_aktionen_nur_bis_zum_enddatum():
    """Black-Friday-Aktionen (24.11.2026): nach "bis" fallen sie aus dem Export"""
    from trikot.berichte import active_deals
    shops = [{"name": "A", "url": "https://a.de", "aktion": {"text": "Black Friday: 20 % auf alles", "bis": "2026-12-01"}},
             {"name": "B", "url": "https://www.b.com", "aktion": {"text": "Black Week", "bis": "2026-11-29"}},
             {"name": "C", "url": "https://c.de"}]
    assert [a["shop"] for a in active_deals(shops, "2026-11-29")] == ["A", "B"]
    assert [a["shop"] for a in active_deals(shops, "2026-11-30")] == ["A"]
    assert active_deals(shops, "2026-12-02") == []
    assert active_deals(shops, "2026-11-24")[1]["host"] == "b.com"


def test_shops_yaml_aktionen_gueltig():
    cfg = yaml.safe_load((ROOT / "shops.yaml").read_text(encoding="utf-8"))
    for s in cfg["shops"]:
        if "aktion" in s:
            assert s["aktion"]["text"] and len(s["aktion"]["bis"]) == 10, s["name"]


# ---------------------------------------------------------------------------
# Those Days (Karten aus dem unsichtbaren Browser, 24.11.2026)
# ---------------------------------------------------------------------------
def test_thosedays_karten():
    from trikot.quellen.thosedays import card_item, card_price
    assert card_price(["€159", ".99"]) == "159.99 EUR"
    assert card_price(["€75", ".96", "€94.95", "-20%"]) == "75.96 EUR"         # reduziert: aktueller Preis
    assert card_price(["€1,250", ".00"]) == "1250.00 EUR"
    assert card_price([]) == ""
    it = card_item("Those Days", {"href": "https://thosedays.com/listing/italy-2002-away-10-totti-td-2197?x=1",
                                  "title": "Italy 2002 Away [#10 TOTTI] #TD-2197", "tags": ["XL", "VERY GOOD"],
                                  "prices": ["€120", ".00"], "img": "https://x.supabase.co/a.jpeg?r=4"})
    assert it["title"] == "Italy 2002 Away TOTTI #10" and it["url"].endswith("td-2197")
    assert it["size_text"] == "XL" and it["price"] == "120.00 EUR" and it["fyj_condition"] == "Very Good"
    assert card_item("Those Days", {"href": "", "title": "x"}) is None
    # Barça 08/09 ohne Flock = Thiago-Sondertrikot, Inter 04/05 ohne Flock = Wunschtrikot
    for title, label in [("FC Barcelona 08/09 Away #TD-10575", "Barça 2008-2013"), ("Inter Milan 04/05 Home #TD-7252", "Inter 2004-06")]:
        it = card_item("Those Days", {"href": "https://thosedays.com/listing/a", "title": title, "tags": ["XL", "GOOD"], "prices": ["€50"]})
        assert label in {l for l, _ in M.labels(it["match_text"])}
    it = card_item("Those Days", {"href": "https://thosedays.com/listing/b", "title": "FC Barcelona 10/11 Home [#10 MESSI] #TD-1",
                                  "tags": ["XL", "GOOD"], "prices": ["€90"]})
    assert "Barça 2008-2013" not in {l for l, _ in M.labels(it["match_text"])}     # fremder Flock


def test_thosedays_nur_gesamt_und_schnell_run(monkeypatch):
    calls = []
    monkeypatch.setattr(trikot.quellen, "thosedays_run", lambda name, base, mode: calls.append(mode) or ([], 7))
    shop = {"name": "Those Days", "url": "https://thosedays.com", "plattform": "thosedays"}
    for mode in ("full", "priority", "drop", "radar"):
        _, st = trikot.quellen.run_shop(shop, mode, M, {}, {})
        if mode in ("drop", "radar"):
            assert st["info"].startswith("nur Gesamt") and not st["fehler"]
    assert calls == ["full", "priority"]


def test_thosedays_ohne_browser_ist_fehler(monkeypatch):
    import builtins
    real = builtins.__import__
    monkeypatch.setattr(builtins, "__import__", lambda n, *a, **k: (_ for _ in ()).throw(ImportError(n)) if n.startswith("playwright") else real(n, *a, **k))
    _, st = trikot.quellen.run_shop({"name": "Those Days", "url": "https://thosedays.com", "plattform": "thosedays"}, "full", M, {}, {})
    assert "Playwright" in st["fehler"]


def test_zeitweise_preisgrenze():
    """Black Friday 26.11.2026: zeitweise 175 € statt 150 €, danach automatisch zurück; Thiago (200) bleibt höher"""
    from trikot.preise import effective_pg, price_limit
    pg = {"max_eur": 150, "ausnahmen": {"Thiago": 200}, "zeitweise": {"max_eur": 175, "bis": "2026-12-01"}}
    an, aus = effective_pg(pg, "2026-12-01"), effective_pg(pg, "2026-12-02")
    assert price_limit(["Kroos"], an) == 175 and price_limit(["Kroos"], aus) == 150
    assert price_limit(["Thiago"], an) == 200 and "zeitweise" not in an and pg["max_eur"] == 150
    wl = yaml.safe_load((ROOT / "watchlist.yaml").read_text(encoding="utf-8"))
    assert effective_pg(wl["preisgrenze"], "2026-11-27")["max_eur"] == 150   # seit 27.11.2026 nachmittags wieder 150 €


def test_aktion_mit_startdatum():
    from trikot.berichte import active_deals
    shops = [{"name": "Mr.Skully", "url": "https://www.mrskully.de", "aktion": {"text": "25 %", "ab": "2026-11-27", "bis": "2026-12-01"}}]
    assert active_deals(shops, "2026-11-26")[0]["ab"] == "2026-11-27"     # schon dabei, die App zeigt sie erst ab dem 27.
    assert active_deals(shops, "2026-12-02") == []


def test_rabatte_eingerechnet():
    """Aktion mit prozent nur im Zeitraum, Neukunden-Rabatt aus dem Text, nicht addiert, der höhere zählt"""
    from trikot.preise import discount_for, net_eur, shop_discounts
    shops = [{"name": "A", "url": "https://www.a.de", "aktion": {"text": "BF", "prozent": 20, "bis": "2026-12-01"},
              "rabatt": "10 % auf die erste Bestellung"},
             {"name": "B", "url": "https://b.com", "rabatt": "15 % Gutschein"},
             {"name": "C", "url": "https://c.com", "aktion": {"text": "25 %", "prozent": 25, "ab": "2026-11-28", "bis": "2026-12-01"}},
             {"name": "D", "url": "https://d.com", "aktion": {"text": "bis zu 50 %", "bis": "2026-12-01"}},
             {"name": "E", "url": "https://e.com", "rabatt": "10 %", "rabatt_einrechnen": "nein"},
             {"name": "F", "url": "https://f.com", "aktion": {"text": "BF", "prozent": 30, "bis": "2026-11-26"}, "rabatt": "5 %"}]
    d = shop_discounts(shops, today="2026-11-27")
    assert d["a.de"]["prozent"] == 20 and d["A"]["art"] == "aktion"
    assert d["B"] == {"prozent": 15.0, "art": "neukunden", "text": "15 % Gutschein"}
    assert "C" not in d and "D" not in d and "E" not in d and d["F"]["prozent"] == 5   # C startet erst, D ohne festen Wert
    assert shop_discounts(shops, today="2026-11-28")["C"]["prozent"] == 25
    assert discount_for({"url": "https://www.a.de/p/1", "shop": "FYJ"}, d)["prozent"] == 20      # FYJ-Treffer per Domain
    assert net_eur(100.0, d["A"]) == 80.0 and net_eur(100.0, None) == 100.0 and net_eur(None, d["A"]) is None


def test_shops_yaml_ohne_doppelte():
    import yaml
    shops = yaml.safe_load((Path(__file__).parent.parent / "shops.yaml").read_text(encoding="utf-8"))["shops"]
    names = [s["name"] for s in shops]
    hosts = [s["url"].split("://")[-1].split("/")[0].removeprefix("www.") for s in shops]
    assert len(names) == len(set(names)) and len(hosts) == len(set(hosts))
    for s in shops:   # Aktion mit Prozentwert: Zahl zwischen 0 und 100
        if isinstance(s.get("aktion"), dict) and "prozent" in s["aktion"]:
            assert 0 < float(s["aktion"]["prozent"]) < 100, s["name"]


def test_radar_grosser_schwung_wird_ganz_geholt():
    """19.12.2026: Casual stellte Hunderte Artikel auf einmal ein, das Radar sah nur die ersten 120"""
    t = tracker.now()
    prods = [shopify_prod(f"Shirt {i}", f"h{i}", [var("XL")], published=(t - _dt.timedelta(minutes=5)).isoformat()) for i in range(600)]
    prods += [shopify_prod(f"Alt {i}", f"a{i}", [var("XL")], published=(t - _dt.timedelta(days=3)).isoformat()) for i in range(600)]
    http = FakeHttp([("/products.json", lambda p: {"products": prods[(p["page"] - 1) * p["limit"]:p["page"] * p["limit"]]})])
    items, n = tracker.shopify_newest(http, "Shop", "https://s.com", "EUR", since=t - _dt.timedelta(minutes=30))
    urls = [i["url"] for i in items]
    assert len(urls) == len(set(urls)) and sum("/h" in u for u in urls) == 600
    assert len(http.calls) == 6                                   # 3 kleine, 3 große, dann ist die letzte Prüfung erreicht


def test_passwortseite_ohne_suche(monkeypatch):
    """Geschlossener Shopify-Shop (401): nicht noch 90 Suchabrufe hinterher"""
    import trikot.quellen as q
    http = FakeHttp([])
    http.codes[401] = 1
    http.abgebrochen = None
    monkeypatch.setattr(q, "Http", lambda *a, **k: http)
    items, st = q.run_shop({"name": "Zu", "url": "https://zu.com"}, "full", M, {"https://zu.com": "shopify"}, {})
    assert items == [] and st["fehler"].startswith("geschlossen (Passwortseite") and http.count <= 6


def test_thosedays_unvollstaendig():
    from trikot.quellen.thosedays import incomplete
    assert incomplete(24, 2006, "full") and not incomplete(1990, 2006, "full")
    assert not incomplete(100, 2006, "priority") and not incomplete(24, 0, "full")
    assert not incomplete(2880, 9000, "full")                     # Sicherung MAX_FULL erreicht


def test_drop_kalender_zeigt_oeffnung_statt_einstellen():
    from trikot.rhythmus import drop_calendar
    termin = lambda tag, h, streu: {"tag": tag, "uhrzeit": h, "minute": 24, "streuung_min": streu, "anzahl": 9}
    st = {"quellen": {"liste": [{"name": "First", "rhythmus": {"typ": "drops", "anteil": 1.0, "abstand_tage": 7,
          "termine": [termin("Do", 18, 15), termin("Mo", 12, 10), termin("Fr", 12, 621)]}}]}}
    cal = drop_calendar([{"name": "First", "url": "https://f.com", "drop": ["Do 20:00"]}], st)
    assert [(c["tag"], c["zeit"], c["quelle"]) for c in cal] == [("Mo", "12:24", "gemessen"), ("Do", "20:00", "fest")]


def test_nur_link_shop_bleibt_in_der_liste(tmp_path, monkeypatch):
    """CFS ist aus (sperrt automatische Abrufe), soll aber mit Link in "Alle Shops" stehen"""
    import json
    import trikot.berichte as b
    import trikot.speicher as sp
    monkeypatch.setattr(sp, "DASHBOARD_FILE", tmp_path / "treffer.json")
    shops = [{"name": "CFS", "url": "https://cfs.uk", "plattform": "aus", "nur_link": True}, {"name": "Weg", "url": "https://w.de", "plattform": "aus"}]
    b.write_dashboard({}, {"push_zuletzt": "2026-12-27T10:00:00+00:00"}, "drop", tracker.now().isoformat(), {}, shops)
    d = json.loads((tmp_path / "treffer.json").read_text())
    assert [s["name"] for s in d["shops"]] == ["CFS"] and d["push_zuletzt"].startswith("2026-12-27")
