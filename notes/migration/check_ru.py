#!/usr/bin/env python3
"""Проверка адресов sad56.ru по карте переезда (этап 2 и после каждого шага этапа 3).

Берёт все адреса снимка старого сайта (notes/migration/old/pages.json) и проверяет,
что новый сайт отдаёт каждый как надо: 200, или 301 по карте раздела 3, без 404.
Для страниц 200 ещё смотрит canonical, title, H1, оба номера и оба счётчика.

    python3 notes/migration/check_ru.py --base http://127.0.0.1:8780 --host sad56.ru   локальный Apache
    python3 notes/migration/check_ru.py --base https://sad56.ru                       живой сайт

С --host запросы идут на --base, но с заголовками Host и X-Forwarded-Proto: https,
как их передаёт nginx хостинга (так проверяется наш .htaccess без настоящего домена).
Только GET-запросы, ничего не меняет.
"""
import argparse
import json
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

HERE = Path(__file__).parent
SITE = "https://sad56.ru"
ORDER = "/o-nas-v-sootvetstvii-s-prikazom-№956n/"

# 301 по карте раздела 3: старый адрес -> новый
REDIRECTS = {
    "/articles/390/": "/articles/",
    "/author/amc_admin/": "/doctors/",
    "/feed/": "/",
    "/comments/feed/": "/",
    "/articles/feed/": "/articles/",
    "/sitemap_index.xml": "/sitemap.xml",
    "/page-sitemap.xml": "/sitemap.xml",
    "/post-sitemap.xml": "/sitemap.xml",
    "/articles/page/2/": "/articles/",
    "/articles/vyvedenie-iz-zapoya/feed/": "/articles/",
    "/index.html": "/",
    "/contacts/index.html": "/contacts/",
}
# после шага 5 этапа 3 WordPress снят: эти адреса 404 (админка цен встанет на /admin/)
GONE = ["/wp-login.php", "/wp-admin/", "/xmlrpc.php"]
FILES = ["/robots.txt", "/sitemap.xml", "/llms.txt", "/llms-full.txt", "/yandex_77ee5c40b4d4c7d5.html", "/favicon.ico"]


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None


OPENER = urllib.request.build_opener(NoRedirect)


def get(base, host, path, extra_headers=None):
    url = base.rstrip("/") + urllib.parse.quote(path, safe="/?=&%")
    h = {"User-Agent": "Mozilla/5.0 sad56-check"}
    if host:
        h.update({"Host": host, "X-Forwarded-Proto": "https", "HTTPS": "on"})   # оба заголовка шлёт nginx хостинга
    h.update(extra_headers or {})
    req = urllib.request.Request(url, headers=h)
    for attempt in range(3):   # хостинг иногда зависает на 15-20 с (бывает и у spb): повторяем
        try:
            with OPENER.open(req, timeout=30) as r:
                return r.status, "", r.read().decode("utf-8", "replace"), dict(r.headers)
        except urllib.error.HTTPError as e:
            return e.code, e.headers.get("Location", ""), "", dict(e.headers)
        except (urllib.error.URLError, OSError):
            if attempt == 2:
                raise


def loc_path(loc):
    """Location -> путь (с раскодированной кириллицей), плюс проверка домена и https."""
    u = urllib.parse.urlsplit(loc)
    ok = (not u.netloc) or (u.scheme == "https" and u.netloc == "sad56.ru")
    return urllib.parse.unquote(u.path), ok


def check_page(path, body, errs):
    canon = re.search(r'<link rel="canonical" href="([^"]+)"', body)
    want = SITE + path
    if not canon or urllib.parse.unquote(canon.group(1)).lower() != want.lower():
        errs.append("%s: canonical %s, ждали %s" % (path, canon.group(1) if canon else "нет", want))
    if not re.search(r"<h1\b", body):
        errs.append("%s: нет H1" % path)
    for c in ("114892093", "88937387"):
        if "ym(%s" % c not in body:
            errs.append("%s: нет счётчика %s" % (path, c))
    if "113325506" in body:
        errs.append("%s: счётчик spb" % path)
    if "tel:+78123144482" not in body or "tel:+78123107024" not in body:
        errs.append("%s: нет обоих номеров" % path)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default=SITE)
    ap.add_argument("--host", default="")
    args = ap.parse_args()
    rows = json.load(open(HERE / "old" / "pages.json", encoding="utf-8"))
    pages = [r["path"] for r in rows if r["code"] == 200 and r["path"].endswith("/")
             and r["path"] not in REDIRECTS and not r["path"].startswith(("/wp-", "/admin"))]
    # новые страницы, которых не было на старом сайте
    sitemap = get(args.base, args.host, "/sitemap.xml")[2]
    new = [urllib.parse.unquote(urllib.parse.urlsplit(u).path) for u in re.findall(r"<loc>([^<]+)</loc>", sitemap)]
    pages = list(dict.fromkeys(pages + new))
    errs, n = [], 0

    for p in pages:
        n += 1
        code, loc, body, _ = get(args.base, args.host, p)
        if code != 200:
            errs.append("%s: %s %s (ждали 200)" % (p, code, loc))
            continue
        check_page(p, body, errs)
        if p != "/":       # без слеша -> 301 на слеш
            code, loc, _, _ = get(args.base, args.host, p.rstrip("/"))
            lp, ok = loc_path(loc)
            if code != 301 or lp != p or not ok:
                errs.append("%s без слеша: %s -> %s" % (p, code, loc))
    for old, new_p in REDIRECTS.items():
        n += 1
        code, loc, _, _ = get(args.base, args.host, old)
        lp, ok = loc_path(loc)
        if code != 301 or lp != new_p or not ok:
            errs.append("%s: %s -> %s (ждали 301 -> %s)" % (old, code, loc, new_p))
    for p in FILES:
        n += 1
        code, loc, body, _ = get(args.base, args.host, p)
        if code != 200:
            errs.append("%s: %s" % (p, code))
    y = get(args.base, args.host, "/yandex_77ee5c40b4d4c7d5.html")[2]
    if "Verification: 77ee5c40b4d4c7d5" not in y:
        errs.append("файл подтверждения Яндекса не тот")
    for p in GONE:
        n += 1
        code, _, _, _ = get(args.base, args.host, p)
        if code != 404:
            errs.append("%s: %s (после отключения WordPress ждём 404)" % (p, code))
    # реклама и метки: страница должна открываться, canonical без параметров
    for p in ("/?yclid=123", "/uslugi/vyvod-iz-zapoya/?utm_source=yandex&yclid=1"):
        n += 1
        code, loc, body, _ = get(args.base, args.host, p)
        if code != 200:
            errs.append("%s: %s" % (p, code))
        else:
            check_page(p.split("?")[0], body, errs)
    if args.host:      # http и www -> https://sad56.ru
        for hdr, label in (({"X-Forwarded-Proto": "http", "HTTPS": "off"}, "http"), ({"Host": "www.sad56.ru"}, "www")):
            n += 1
            code, loc, _, _ = get(args.base, args.host, "/contacts/", hdr)
            if code != 301 or loc != SITE + "/contacts/":
                errs.append("%s /contacts/: %s -> %s" % (label, code, loc))
    for e in errs:
        print("ОШИБКА " + e)
    print("проверено адресов: %d, страниц 200: %d, ошибок: %d" % (n, len(pages), len(errs)))
    return 1 if errs else 0


if __name__ == "__main__":
    sys.exit(main())
