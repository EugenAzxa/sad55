#!/usr/bin/env python3
"""Снимок сайта sad56.ru (этап 0 переезда, notes/MIGRATION-sad56ru.md).

Берёт все адреса из sitemap и служебные адреса из карты раздела 3, для каждого
сохраняет HTML и паспорт: код ответа, редирект, title, description, H1,
canonical, телефоны, счётчики Метрики, текст основной части.

    python3 notes/migration/snapshot.py              снять в notes/migration/old/
    python3 notes/migration/snapshot.py --out DIR    снять в другую папку
    python3 notes/migration/snapshot.py --base URL   другой сайт (проверка сборки)

Ничего на сайте не меняет, только GET-запросы.
"""
import argparse
import csv
import hashlib
import json
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from html.parser import HTMLParser
from pathlib import Path

UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131 Safari/537.36"

# Адреса из раздела 3, которых нет в sitemap: служебные, фиды, файлы подтверждения.
EXTRA = [
    "/articles/",
    "/feed/",
    "/comments/feed/",
    "/articles/feed/",
    "/wp-login.php",
    "/wp-admin/",
    "/admin/",
    "/robots.txt",
    "/sitemap.xml",
    "/sitemap_index.xml",
    "/yandex_77ee5c40b4d4c7d5.html",
    "/assets/",
]


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None


def fetch(url, follow=True, tries=4):
    """GET с повторами: VPN иногда обрезает ответ (см. STATUS.md)."""
    opener = urllib.request.build_opener() if follow else urllib.request.build_opener(NoRedirect)
    last = None
    for i in range(tries):
        req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Encoding": "identity"})
        t0 = time.time()
        try:
            with opener.open(req, timeout=40) as r:
                body = r.read()
                res = dict(code=r.status, url=r.geturl(), body=body, secs=round(time.time() - t0, 2),
                           ctype=r.headers.get("Content-Type", ""), location="")
        except urllib.error.HTTPError as e:
            body = e.read() if hasattr(e, "read") else b""
            res = dict(code=e.code, url=url, body=body, secs=round(time.time() - t0, 2),
                       ctype=e.headers.get("Content-Type", "") if e.headers else "",
                       location=e.headers.get("Location", "") if e.headers else "")
        except Exception as e:  # обрыв канала
            last = e
            time.sleep(2 + i * 2)
            continue
        is_html = "html" in res["ctype"]
        if follow and res["code"] == 200 and is_html and b"</html>" not in res["body"].lower():
            last = "обрезанный ответ"
            time.sleep(2 + i * 2)
            continue
        return res
    raise RuntimeError(f"{url}: {last}")


class Page(HTMLParser):
    SKIP = {"script", "style", "noscript", "svg", "template"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.title = ""
        self.desc = ""
        self.canonical = ""
        self.robots = ""
        self.h1 = []
        self.h2 = []
        self.text = []
        self.tel = []
        self.imgs = []
        self._stack = []
        self._in_title = False
        self._h = None
        self._hbuf = []
        self._skip = 0

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag in self.SKIP:
            self._skip += 1
        if tag == "title":
            self._in_title = True
        elif tag == "meta":
            n = (a.get("name") or "").lower()
            if n == "description":
                self.desc = a.get("content") or ""
            elif n == "robots":
                self.robots = a.get("content") or ""
        elif tag == "link" and (a.get("rel") or "").lower() == "canonical":
            self.canonical = a.get("href") or ""
        elif tag == "a" and (a.get("href") or "").startswith("tel:"):
            self.tel.append(a["href"][4:])
        elif tag == "img":
            self.imgs.append(a.get("src") or a.get("data-src") or "")
        elif tag in ("h1", "h2"):
            self._h, self._hbuf = tag, []
        if tag in ("p", "li", "h1", "h2", "h3", "h4", "tr", "br", "div", "td", "th"):
            self.text.append("\n")

    def handle_endtag(self, tag):
        if tag in self.SKIP and self._skip:
            self._skip -= 1
        if tag == "title":
            self._in_title = False
        if tag == self._h:
            s = re.sub(r"\s+", " ", "".join(self._hbuf)).strip()
            (self.h1 if tag == "h1" else self.h2).append(s)
            self._h = None

    def handle_data(self, d):
        if self._in_title:
            self.title += d
        if self._skip:
            return
        if self._h:
            self._hbuf.append(d)
        self.text.append(d)

    def plain(self):
        t = "".join(self.text)
        t = re.sub(r"[ \t\r\f\v]+", " ", t)
        t = re.sub(r"\n\s*", "\n", t)
        return t.strip()


def slug(path):
    p = urllib.parse.unquote(path).strip("/")
    if not p:
        return "_home"
    s = re.sub(r"[^0-9A-Za-zА-Яа-яёЁ№._-]+", "__", p)
    return s[:150]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="https://sad56.ru")
    ap.add_argument("--out", default=str(Path(__file__).parent / "old"))
    args = ap.parse_args()
    base = args.base.rstrip("/")
    out = Path(args.out)
    (out / "html").mkdir(parents=True, exist_ok=True)
    (out / "text").mkdir(parents=True, exist_ok=True)

    # sitemap
    idx = fetch(base + "/sitemap_index.xml")["body"].decode("utf-8", "replace")
    maps = re.findall(r"<loc>([^<]+)</loc>", idx)
    urls = []
    for m in maps:
        m = re.sub(r"^https?://[^/]+", base, m.strip())
        body = fetch(m)["body"].decode("utf-8", "replace")
        for u in re.findall(r"<loc>([^<]+)</loc>", body):
            if re.search(r"\.(jpe?g|png|webp|gif|pdf)$", u, re.I):
                continue
            urls.append(urllib.parse.urlsplit(u.strip()).path or "/")
    in_sitemap = list(dict.fromkeys(urls))
    paths = in_sitemap + [p for p in EXTRA if p not in in_sitemap]
    (out / "sitemap-urls.txt").write_text("\n".join(in_sitemap) + "\n", encoding="utf-8")

    rows = []
    for i, path in enumerate(paths, 1):
        url = base + path
        r0 = fetch(url, follow=False)  # что отдаёт сам адрес (200 / 301 / 404)
        r = fetch(url) if r0["code"] in (301, 302, 307, 308) else r0
        # вариант без слеша: должен давать 301 на слеш
        noslash = ""
        if path.endswith("/") and path != "/":
            ns = fetch(base + path.rstrip("/"), follow=False)
            noslash = f'{ns["code"]} {urllib.parse.urlsplit(ns["location"]).path}'.strip()
        body = r["body"]
        row = dict(path=urllib.parse.unquote(path), in_sitemap=path in in_sitemap, code=r0["code"],
                   location=urllib.parse.unquote(r0["location"]), final_code=r["code"],
                   noslash=urllib.parse.unquote(noslash), secs=r["secs"], bytes=len(body),
                   sha256=hashlib.sha256(body).hexdigest()[:16])
        if "html" in r["ctype"] and body:
            html = body.decode("utf-8", "replace")
            p = Page()
            p.feed(html)
            name = slug(path)
            (out / "html" / f"{name}.html").write_text(html, encoding="utf-8")
            txt = p.plain()
            (out / "text" / f"{name}.txt").write_text(txt + "\n", encoding="utf-8")
            row.update(
                file=name,
                title=re.sub(r"\s+", " ", p.title).strip(),
                description=p.desc,
                h1=" | ".join(p.h1),
                h2_count=len(p.h2),
                canonical=urllib.parse.unquote(p.canonical),
                robots=p.robots,
                phones=" ".join(sorted(set(re.sub(r"\D", "", t) for t in p.tel))),
                counters=" ".join(sorted(set(re.findall(r"ym\((\d+)", html)))),
                tag_phono="tag_phono" in html,
                words=len(re.findall(r"\w+", txt)),
                images=len(p.imgs),
            )
        rows.append(row)
        print(f"[{i}/{len(paths)}] {row['code']} {row.get('final_code')} {row['path']}", flush=True)

    cols = ["path", "in_sitemap", "code", "location", "final_code", "noslash", "secs", "bytes", "sha256",
            "file", "title", "description", "h1", "h2_count", "canonical", "robots", "phones", "counters",
            "tag_phono", "words", "images"]
    with open(out / "pages.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        for row in rows:
            w.writerow({c: row.get(c, "") for c in cols})
    (out / "pages.json").write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")
    (out / "README.md").write_text(
        f"# Снимок {base}\n\nСнят {time.strftime('%d.%m.%Y %H:%M')} скриптом `notes/migration/snapshot.py`.\n\n"
        f"- `pages.csv` / `pages.json`: паспорт каждого адреса (код, редирект, без слеша, title, description, H1, canonical, телефоны, счётчики).\n"
        f"- `html/`: HTML как отдал сервер.\n- `text/`: текст страницы без меню и скриптов (для сборки новых страниц).\n"
        f"- `sitemap-urls.txt`: адреса из sitemap ({len(in_sitemap)}).\n",
        encoding="utf-8")
    print(f"готово: {len(rows)} адресов, sitemap {len(in_sitemap)}")


if __name__ == "__main__":
    sys.exit(main())
