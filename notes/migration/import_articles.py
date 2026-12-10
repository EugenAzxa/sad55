#!/usr/bin/env python3
"""Разовый перенос 42 статей старого sad56.ru в исходники articles-ru-src/*.md (этап 1).

Берёт текст из снимка этапа 0 (notes/migration/old/html), то есть ровно то, что видел
посетитель, и переводит HTML в тот же markdown, что у blog-src. Даты публикации и правки
из article:published_time / article:modified_time, «Похожие статьи» из блока внизу.

    python3 notes/migration/import_articles.py            создать недостающие .md
    python3 notes/migration/import_articles.py --force    перезаписать все (ручные правки пропадут!)
    python3 notes/migration/import_articles.py --only a,b перезаписать только эти

После импорта исходники правятся руками (цены токенами, оба номера, без обещаний результата),
поэтому без --force существующие файлы не трогаются.
"""
import html
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OLD = os.path.join(ROOT, "notes", "migration", "old")
OUT = os.path.join(ROOT, "articles-ru-src")
UPDATED = "2026-12-10"   # дата переноса: новый автор, H1, приписка, цены из прайса


def text(s):
    s = re.sub(r"<br\s*/?>", " ", s)
    s = re.sub(r"<(strong|b)>(.*?)</\1>", r"**\2**", s, flags=re.S)
    s = re.sub(r"<[^>]+>", "", s)
    s = html.unescape(s).replace("\xa0", " ")
    s = s.replace("—", "-")            # длинных тире на сайте нет
    s = re.sub(r"\*\*\s*\*\*", "", s)
    return re.sub(r"\s+", " ", s).strip()


def table_md(t):
    rows = []
    for tr in re.findall(r"<tr[^>]*>(.*?)</tr>", t, re.S):
        rows.append([text(c) for c in re.findall(r"<t[dh][^>]*>(.*?)</t[dh]>", tr, re.S)])
    return "\n".join("| " + " | ".join(r) + " |" for r in rows)


def body_md(c):
    out = []
    # в части статей абзацы набраны <div> без <p>: самые внутренние такие div считаем абзацами
    c = re.sub(r"<div[^>]*>((?:(?!<div\b|</div>|<p\b|<h\d|<ul|<ol|<table).)*)</div>", r"<p>\1</p>", c, flags=re.S)
    for m in re.finditer(r"<(p|h[2-6]|ul|ol|table)\b[^>]*>(.*?)</\1>", c, re.S):
        tag, inner = m.group(1), m.group(2)
        if tag == "p":
            t = text(inner)
            if t:
                out.append(t)
        elif tag[0] == "h":
            t = text(inner).strip("*")
            # заголовками на старом сайте иногда выделяли целые фразы: длинное оставляем абзацем
            out.append(("### " + t) if len(t) <= 90 else "**%s**" % t)
        elif tag in ("ul", "ol"):
            items = [text(li) for li in re.findall(r"<li[^>]*>(.*?)</li>", inner, re.S)]
            mark = "- " if tag == "ul" else None
            out.append("\n".join((mark or "%d. " % (i + 1)) + it for i, it in enumerate(items) if it))
        else:
            out.append(table_md(m.group(0)))
    # соседние абзацы «1. ...», «2. ...» склеиваем в один список, иначе нумерация начнётся заново
    merged = []
    for b in out:
        if merged and re.match(r"\d+\. ", b) and re.match(r"\d+\. ", merged[-1].splitlines()[-1]):
            merged[-1] += "\n" + b
        else:
            merged.append(b)
    return "\n\n".join(merged) + "\n"


def describe(md):
    """Описание из начала текста: целые предложения, до ~170 знаков."""
    first = next((b for b in md.split("\n\n") if not b.startswith(("#", "|", "- ", "1. "))), "")
    first = first.replace("**", "")
    sents = re.findall(r".+?[.!?](?:\s|$)", first + " ")
    d = ""
    for s in sents:
        if len(d) + len(s) > 170 and d:
            break
        d += s
    d = (d or first).strip()
    if len(d) > 200:
        d = d[:197].rsplit(" ", 1)[0] + "..."
    return d


def main():
    force = "--force" in sys.argv
    only = set()
    if "--only" in sys.argv:       # --only slug1,slug2: перезаписать только эти
        only = set(sys.argv[sys.argv.index("--only") + 1].split(","))
    os.makedirs(OUT, exist_ok=True)
    rows = json.load(open(os.path.join(OLD, "pages.json"), encoding="utf-8"))
    made = kept = 0
    for r in rows:
        p = r["path"]
        if not p.startswith("/articles/") or p == "/articles/" or r.get("code") != 200 or not r.get("file"):
            continue
        slug = p.strip("/").split("/")[-1]
        path = os.path.join(OUT, slug + ".md")
        if only and slug not in only:
            continue
        if os.path.exists(path) and not force and not only:
            kept += 1
            continue
        s = open(os.path.join(OLD, "html", r["file"] + ".html"), encoding="utf-8").read()
        m = re.search(r'<section class="section section_single.*?</section>', s, re.S)
        if not m:
            sys.exit("%s: нет текста статьи" % p)
        md = body_md(m.group(0))
        title = re.sub(r"\s*[—-]\s*Академический Медицинский Центр$", "", r["title"]).strip()
        pub = re.search(r'article:published_time" content="(\d{4}-\d\d-\d\d)', s)
        mod = re.search(r'article:modified_time" content="(\d{4}-\d\d-\d\d)', s)
        rel = re.search(r'<section class="section section_related.*?</section>', s, re.S)
        related = []
        if rel:
            for h in re.findall(r'href="https://sad56\.ru/articles/([^/"]+)/"', rel.group(0)):
                if h != "390" and h != slug:
                    related.append(h)
        meta = [
            ("slug", slug),
            ("title", title.replace("—", "-")),
            ("description", describe(md)),
            ("status", "approved"),
            ("published", pub.group(1) if pub else "2021-03-02"),
            ("old_modified", mod.group(1) if mod else ""),
            ("updated", UPDATED),
            ("related", ", ".join(related)),
        ]
        with open(path, "w", encoding="utf-8") as f:
            f.write("---\n" + "".join("%s: %s\n" % kv for kv in meta) + "---\n" + md)
        made += 1
    print("создано %d, уже были %d (папка %s)" % (made, kept, os.path.relpath(OUT, ROOT)))


if __name__ == "__main__":
    main()
