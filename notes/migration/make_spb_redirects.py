# -*- coding: utf-8 -*-
"""Переадресации 301 со страниц клиники на sad56.spb.ru на такие же страницы sad56.ru.

Решение владельца 11.12.2026: sad56.spb.ru становится журналом (тесты по психиатрии), страницы клиники
и статьи про алкоголь, курение и лечение ведут на sad56.ru. Статьи не про клинику (SPB_BLOG_KEEP)
остаются журналу. Главная, политика, вакансии, приложение остаются на spb, их решает журнал.

Пишет:
  notes/migration/spb-redirects.htaccess  блок для .htaccess spb (вставить В НАЧАЛО, до правил журнала)
  notes/migration/spb-redirects.tsv       старый адрес spb -> новый адрес sad56.ru (для проверки)

Запуск: python3 notes/migration/make_spb_redirects.py
Проверка после заливки на spb: python3 notes/migration/make_spb_redirects.py --check
"""
import importlib.util, os, re, subprocess, sys, urllib.parse

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, ROOT)
spec = importlib.util.spec_from_file_location("build_ru", os.path.join(ROOT, "build-ru.py"))
B = importlib.util.module_from_spec(spec)
spec.loader.exec_module(B)

SITE = "https://sad56.ru"


def mapping():
    articles, services = B.load_sources()
    rows = []
    for slug, a in sorted(articles.items()):
        if a["status"] != "approved" or slug in B.SPB_BLOG_KEEP:
            continue
        rows.append(("/blog/%s.html" % slug, B.spb_blog_href(slug)))
    rows.append(("/blog.html", "/articles/"))
    for slug, a in sorted(services.items()):
        if a["status"] == "approved":
            rows.append(("/uslugi/%s.html" % slug, "/uslugi/%s/" % slug))
    for src, url in sorted(B.STATIC.items()):
        if src != "privacy.html":           # своя политика у журнала
            rows.append(("/" + src, url))
    return rows


def write_files(rows):
    lines = ["# --- sad56.ru: страницы клиники переехали на sad56.ru (301), решение владельца 11.12.2026 ---",
             "# Сгенерировано notes/migration/make_spb_redirects.py. Ставить в начало .htaccess, до правил журнала.",
             "RewriteEngine On"]
    for old, new in rows:
        pat = "^" + re.escape(old.lstrip("/")).replace("\\-", "-").replace("\\/", "/") + "$"
        flags = "R=301,L,NE" if "%" in new else "R=301,L"
        # в подстановке RewriteRule %N означает ссылку на RewriteCond: знак % экранируем
        lines.append("RewriteRule %s %s%s [%s]" % (pat, SITE, new.replace("%", "\\%"), flags))
    lines.append("# --- /sad56.ru ---")
    open(os.path.join(HERE, "spb-redirects.htaccess"), "w", encoding="utf-8").write("\n".join(lines) + "\n")
    open(os.path.join(HERE, "spb-redirects.tsv"), "w", encoding="utf-8").write(
        "".join("https://sad56.spb.ru%s\t%s%s\n" % (o, SITE, n) for o, n in rows))
    print("правил: %d" % len(rows))


def check(rows):
    """Каждый старый адрес spb отдаёт один 301 на нужный адрес sad56.ru, а тот отдаёт 200."""
    bad = 0
    for old, new in rows:
        def curl(u):
            r = subprocess.run(["curl", "-s", "-o", "/dev/null", "--max-time", "30", "--retry", "2",
                                "-w", "%{http_code} %{redirect_url}", u], capture_output=True, text=True)
            return r.stdout.split(" ", 1) + [""]
        code, loc = curl("https://sad56.spb.ru" + old)[:2]
        want = SITE + new
        ok = code == "301" and urllib.parse.unquote(loc).lower() == urllib.parse.unquote(want).lower()
        code2 = curl(want)[0]
        if not ok or code2 != "200":
            bad += 1
            print("ОШИБКА %s: %s %s (ждали 301 -> %s, там %s)" % (old, code, loc, want, code2))
    print("проверено: %d, ошибок: %d" % (len(rows), bad))
    return bad


if __name__ == "__main__":
    rows = mapping()
    if "--check" in sys.argv:
        sys.exit(1 if check(rows) else 0)
    write_files(rows)
