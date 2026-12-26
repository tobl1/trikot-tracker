"""Shop-Anbindungen: Abfrage eines Shops je nach Plattform und Plattform-Erkennung"""

import time

from ..basis import RADAR_LIMIT, SHOPIFY_PAGE_CAP
from ..netz import Http, SHOPIFY_GATE
from ..rhythmus import rhythm
from .shopify import (
    shopify_collections, shopify_currency, shopify_full, shopify_newest, shopify_recent, shopify_search,
)
from .lightspeed import lightspeed_run
from .thosedays import thosedays_run
from .suchseiten import cfs_run, html_run, idosell_run, prestashop_run, smartweb_run
from .wix import WIX_STORES_APP, wix_run
from .woo import woo_endpoint, woo_recent, woo_run


def run_shop(shop, mode, matcher, platforms, currencies):
    name, base = shop["name"], shop["url"].rstrip("/")
    plat = (shop.get("plattform") or "auto").lower()
    http = Http(delay=float(shop["pause"]) if shop.get("pause") else None)   # z. B. robots.txt Crawl-delay
    t0 = time.time()
    status = {"name": name, "plattform": plat, "produkte": 0, "fehler": "", "info": ""}
    try:
        if plat == "aus":
            status["fehler"] = "deaktiviert" + (f" ({shop['hinweis']})" if shop.get("hinweis") else "")
            return [], status
        if mode == "priority" and str(shop.get("schnellcheck", "ja")).lower() in ("nein", "false", "no", "aus"):
            status["info"] = "nur im Gesamtlauf"
            return [], status
        if plat == "fyj":
            status["plattform"] = "über FYJ"
            status["fehler"] = ""
            status["info"] = "wird über FindYourJersey abgedeckt"
            return [], status
        if plat == "smartweb":
            items, n = smartweb_run(http, name, base, matcher.queries(only_high=(mode == "priority")),
                                    shop.get("waehrung", "DKK"))
            status.update(produkte=n)
            return items, status
        if plat == "html":
            items, n = html_run(http, name, base, matcher.queries(only_high=(mode == "priority")), matcher, shop,
                                newest=mode in ("drop", "radar"))
            status.update(produkte=n)
            return items, status
        if plat == "wix":
            items, n = wix_run(http, name, base)
            status.update(produkte=n)
            return items, status
        if plat == "thosedays":
            if mode not in ("full", "priority"):
                status["info"] = "nur Gesamt- und Schnell-Run (Browser)"
                return [], status
            items, n = thosedays_run(name, base, mode)
            status.update(produkte=n)
            return items, status
        if plat == "lightspeed":
            items, n = lightspeed_run(http, name, base, pages=1 if mode in ("drop", "radar") else None,
                                      limit=RADAR_LIMIT if mode == "radar" else 100)
            status.update(produkte=n)
            return items, status
        if plat == "idosell":
            items, n = idosell_run(http, name, base, matcher.queries(only_high=(mode == "priority")), matcher)
            status.update(produkte=n)
            return items, status
        if plat == "prestashop":
            items, n = prestashop_run(http, name, base, matcher.queries(only_high=(mode == "priority")),
                                      matcher, shop.get("suchpfad", "/szukaj"))
            status.update(produkte=n)
            return items, status
        if plat == "cfs":
            qs = matcher.queries(only_high=(mode == "priority"))
            items, n = cfs_run(http, name, base, qs)
            status.update(plattform="cfs", produkte=n)
            return items, status
        if plat == "auto":
            known = platforms.get(base)
            http.gate = SHOPIFY_GATE   # die Erkennung fragt zuerst Shopify-Pfade ab
            if mode == "full" or not known or known == "unbekannt":
                data = http.get(f"{base}/products.json", {"limit": 1})
                if isinstance(data, dict) and "products" in data:
                    detected = "shopify"
                else:
                    ep = woo_endpoint(http, base)
                    detected = ("woo:" + ep) if ep else "unbekannt"
                    if ep:
                        http.codes.pop(404, None)   # 404 der Shopify-Probe ist bei Woo-Shops normal
                if detected == "unbekannt" and known and known != "unbekannt":
                    detected = known   # vermutlich nur ein Aussetzer, bekannte Plattform behalten
                known = platforms[base] = detected
            plat = known
            if plat != "shopify":
                http.gate = None
        status["plattform"] = plat.split(":")[0]
        if plat == "shopify" and mode == "priority":
            # Seit dem Neuheiten-Radar (alle 30 Min.) überflüssig und teuer: die Shopify-Suche nach allen Thiago- und
            # Sondertrikot-Begriffen dauerte 70 Min. mit Drosselung (429) und blockierte das Radar (05.10.2026).
            # Neues findet das Radar, Älteres der Gesamt-Run; der Schnell-Run fragt nur noch Such-Shops ab
            status["info"] = "Schnell-Run: Shopify-Shops laufen über das Radar"
            return [], status
        if plat == "shopify":
            cur = shop.get("waehrung") or currencies.get(base, "")
            # jedes Mal, die Währung hängt vom Markt (Land) ab; beim Radar reicht die gemerkte (halbe Last)
            if not shop.get("waehrung") and not (mode == "radar" and cur):
                cur = shopify_currency(http, base) or cur
                currencies[base] = cur
            if mode == "radar":
                items, n = shopify_newest(http, name, base, cur, shop.get("_seit"))
            elif mode == "drop":
                items, n = shopify_recent(http, name, base, cur)
            elif mode == "full":
                stamps = []
                items, n = shopify_full(http, name, base, currency=cur, stamps=stamps)
                status["rhythmus"] = rhythm(stamps)
                closed = n == 0 and http.codes.get(401)   # Passwortseite: alles ist zu, Suche wären ca. 90 Abrufe (20 Min.) umsonst
                if n == 0 and not http.limited and not closed:   # manche Shops sperren products.json: erst Collection, dann Suche
                    items, n = shopify_full(http, name, base, "/collections/all/products.json", cur)
                if n == 0 and not http.limited and not closed:
                    items, n = shopify_search(http, name, base, matcher.queries(), matcher, cur)
                    status["info"] = "nur Suche (products.json gesperrt)"
                elif n >= SHOPIFY_PAGE_CAP * 250 and not http.limited:
                    # Shopify liefert max. 100 Seiten (neueste zuerst). Ältere Artikel: für Thiago und seine
                    # Sondertrikots vollständig über die Kollektionen der Vereine (Barça, Bayern, Liverpool, Spanien),
                    # alles andere über die Shop-Suche
                    known_urls = {it["url"] for it in items}
                    handles = shopify_collections(http, base, matcher.high_team_terms())
                    for h in handles:
                        more, _ = shopify_full(http, name, base, f"/collections/{h}/products.json", cur)
                        items += [it for it in more if it["url"] not in known_urls]
                        known_urls |= {it["url"] for it in more}
                    extra, _ = shopify_search(http, name, base, matcher.queries(), matcher, cur)
                    items += [it for it in extra if it["url"] not in known_urls]
                    status["info"] = (f"Katalog bei {n} gekappt, ältere Artikel per Kollektionen ({len(handles)}) "
                                      f"und Suche")
            else:
                items, n = shopify_search(http, name, base, matcher.queries(True), matcher, cur, pages=1)
        elif plat.startswith("woo:") and mode in ("drop", "radar"):
            items, n = woo_recent(http, name, plat[4:], per_page=RADAR_LIMIT if mode == "radar" else 100)
        elif plat.startswith("woo:"):
            ep = plat[4:]
            items, n = woo_run(http, name, ep, None if mode == "full" else matcher.queries(True))
        else:
            # Sperre (403/401) ehrlich benennen statt "nicht erkannt", z. B. Shops, die Rechenzentrums-IPs blocken
            status["fehler"] = blocked_text(http) or "Shopsystem nicht automatisch erkannt"
            return [], status
        status["produkte"] = n
        return items, status
    except Exception as e:  # ein kaputter Shop soll nie den ganzen Lauf stoppen
        status["fehler"] = f"{type(e).__name__}: {str(e)[:120]}"
        return [], status
    finally:
        if not status["fehler"] and plat not in ("aus", "fyj"):
            if mode == "full" and getattr(http, "abgebrochen", None) and status["produkte"]:
                # zählt als Fehler: Treffer der fehlenden Seiten werden so nicht als "weg" ausgeblendet, FYJ springt ein
                status["fehler"] = (f"unvollständig, Abruf brach nach {status['produkte']} Produkten ab "
                                    f"(HTTP {http.abgebrochen})")
            elif http.limited:
                status["fehler"] = f"unvollständig, {http.limited}x gedrosselt (HTTP 429)"
            elif status["produkte"] == 0 and blocked_text(http):
                status["fehler"] = blocked_text(http)
            elif status["produkte"] == 0 and mode == "full":
                status["fehler"] = "keine Produkte erhalten" + (
                    f" ({codes_text(http)})" if http.codes and not getattr(http, "nojson", 0) else
                    f" ({http.nojson}x Webseite statt Daten, vermutlich Bot-Prüfung für Server)" if getattr(http, "nojson", 0) else "")
        if http.codes and not status["fehler"]:
            status["info"] = "; ".join(x for x in (status.get("info"), codes_text(http)) if x)
        status["sekunden"] = round(time.time() - t0, 1)
        status["anfragen"] = http.count


def codes_text(http):
    """'HTTP 404 ×3, 403 ×1': Antworten außer 200, häufigste zuerst"""
    return "HTTP " + ", ".join(f"{c} ×{n}" for c, n in http.codes.most_common())


def blocked_text(http):
    """Text, wenn der Shop nicht zugänglich ist, sonst leer. 401 = Shopify-Passwortseite (Shop geschlossen,
    oft vor einem Drop; so bei Kick It Vintage und Oh Calcio am 05.10.2026), 403 = Sperre für Server-Adressen"""
    if http.codes.get(403):
        return "gesperrt (HTTP 403), blockt vermutlich Server-Adressen"
    if http.codes.get(401):
        return "geschlossen (Passwortseite, HTTP 401), z. B. vor einem Drop"
    return ""


def detect_platform(base):
    """Shopsystem eines Kandidaten erkennen (je eine Anfrage): shopify, woo, wix oder unbekannt"""
    http = Http(SHOPIFY_GATE)
    data = http.get(f"{base}/products.json", {"limit": 1})
    if isinstance(data, dict) and "products" in data:
        return "shopify"
    http.gate = None
    if woo_endpoint(http, base):
        return "woo"
    tokens = http.get(f"{base}/_api/v1/access-tokens")
    if ((tokens or {}).get("apps") or {}).get(WIX_STORES_APP):
        return "wix"
    return "unbekannt"
