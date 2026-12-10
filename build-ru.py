#!/usr/bin/env python3
"""Собирает комплект сайта sad56.ru в папку dist-ru/ (переезд, notes/MIGRATION-sad56ru.md).

    python3 build-ru.py          собрать dist-ru/ и проверить ссылки
    python3 build-ru.py --check  только проверить готовый dist-ru/

Исходники те же, что у sad56.spb.ru: страницы в корне репозитория, uslugi-src/,
blog-src/, функции blog.py. blog.py этот скрипт не меняет и в корень репозитория
ничего не пишет, поэтому сборка spb от него не зависит. То, что есть только у
sad56.ru, лежит в ru/.

Чем комплект sad56.ru отличается от spb:
- адреса старого сайта: папка/index.html (/price-and-services/, /uslugi/kodirovanie/ ...);
- домен https://sad56.ru/ в canonical, og:url, разметке, sitemap;
- счётчики 114892093 (наш) и 88937387 (старый, код не менять), без 113325506;
- оба номера в шапке, окне «Позвонить», меню и подвале, закреплённая кнопка звонка
  на телефоне (ru/assets/css/ru.css);
- блога spb здесь нет: ссылки на статьи spb становятся обычным текстом.
"""
import os
import re
import shutil
import sys
import urllib.parse

import blog

ROOT = blog.ROOT
OUT = os.path.join(ROOT, "dist-ru")
RU_SRC = os.path.join(ROOT, "ru")
SITE = "https://sad56.ru/"
SPB = "https://sad56.spb.ru/"
ORDER_956N = "/o-nas-v-sootvetstvii-s-prikazom-%e2%84%96956n/"
CSS_RU_V = "20261210"

PHONE1, PHONE1_TEL = "(812) 314-44-82", "+78123144482"
PHONE2, PHONE2_TEL = "(812) 310-70-24", "+78123107024"

# Страницы spb, которые на sad56.ru встают по старым адресам.
STATIC = {
    "price-and-services.html": "/price-and-services/",
    "smoke.html": "/smoke/",
    "history.html": "/history/",
    "privacy.html": "/privacy-policy/",
    "order-956n.html": ORDER_956N,
}
# Адреса, которые собираются следующими шагами этапа 1 (пока их нет в dist-ru,
# проверка ссылок не считает их ошибкой, но пишет в отчёт).
PENDING = {"/", "/contacts/", "/doctors/", "/reviews/", "/articles/", "/doctors/ganzha-oleg-vladimirovich/"}

# Ссылки spb -> sad56.ru. Всё, чего тут нет и что ведёт на страницу spb,
# на sad56.ru превращается в текст без ссылки.
PAGE_MAP = dict(STATIC)
PAGE_MAP.update({
    "": "/", "index.html": "/",
    "blog.html": "/articles/",
    "blog/ganzha-osnovatel.html": "/doctors/ganzha-oleg-vladimirovich/",
})
HASH_MAP = {"/#contacts": "/contacts/", "/#doctors": "/doctors/", "/#reviews": "/reviews/"}
# страницы spb, которых на sad56.ru нет: ссылки на них снимаются
DROP_PAGES = {"app.html", "screen-time.html", "vakansii.html", "vse-temy.html", "rss.xml"}

COUNTERS_HEAD = """  <!-- Yandex.Metrika counter 114892093 -->
  <script type="text/javascript">
    (function(m,e,t,r,i,k,a){
        m[i]=m[i]||function(){(m[i].a=m[i].a||[]).push(arguments)};
        m[i].l=1*new Date();
        for (var j = 0; j < document.scripts.length; j++) {if (document.scripts[j].src === r) { return; }}
        k=e.createElement(t),a=e.getElementsByTagName(t)[0],k.async=1,k.src=r,a.parentNode.insertBefore(k,a)
    })(window, document,'script','https://mc.yandex.ru/metrika/tag.js?id=114892093', 'ym');

    ym(114892093, 'init', {ssr:true, clickmap:true, ecommerce:"dataLayer", referrer: document.referrer, url: location.href, accurateTrackBounce:true, trackLinks:true});
  </script>
  <!-- /Yandex.Metrika counter 114892093 -->
  <!-- Yandex.Metrika counter -->
  <script type="text/javascript" >
   (function(m,e,t,r,i,k,a){m[i]=m[i]||function(){(m[i].a=m[i].a||[]).push(arguments)};
   m[i].l=1*new Date();k=e.createElement(t),a=e.getElementsByTagName(t)[0],k.async=1,k.src=r,a.parentNode.insertBefore(k,a)})
   (window, document, "script", "https://mc.yandex.ru/metrika/tag.js", "ym");

   ym(88937387, "init", {
        clickmap:true,
        trackLinks:true,
        accurateTrackBounce:true,
        webvisor:true
   });
  </script>
  <!-- /Yandex.Metrika counter -->"""
COUNTERS_BODY = ('<noscript><div><img src="https://mc.yandex.ru/watch/114892093" style="position:absolute; left:-9999px;" alt="" /></div>'
                 '<div><img src="https://mc.yandex.ru/watch/88937387" style="position:absolute; left:-9999px;" alt="" /></div></noscript>')

ICON_PHONE = blog.ICON_PHONE


def die(msg):
    sys.exit("build-ru.py: " + msg)


def read(rel):
    return open(os.path.join(ROOT, rel), encoding="utf-8").read()


def write(rel, text):
    path = os.path.join(OUT, rel)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)


def out_rel(url_path):
    """/price-and-services/ -> price-and-services/index.html"""
    p = urllib.parse.unquote(url_path).lstrip("/")
    return (p + "index.html") if (p == "" or p.endswith("/")) else p


# ---------- ссылки ----------

def map_url(u):
    """Адрес из страницы spb -> адрес на sad56.ru. None = ссылку снять."""
    if not u or re.match(r"^(tel:|mailto:|#|data:|javascript:)", u):
        return u
    absolute = bool(re.match(r"^https?://sad56\.(spb\.)?ru(/|$)", u))
    if re.match(r"^https?://", u) and not absolute:
        return u                                    # чужой сайт: Яндекс Карты, YouTube ...
    path = re.sub(r"^https?://sad56\.(spb\.)?ru", "", u) or "/"
    if path in HASH_MAP:
        return HASH_MAP[path]
    # уже адрес sad56.ru (/history/, /uslugi/kodirovanie/, /#uslugi)
    if path.startswith("/") and path.split("#")[0].split("?")[0].endswith("/"):
        return path
    frag = ""
    if "#" in path:
        path, frag = path.split("#", 1)
        frag = "#" + frag
    query = ""
    if "?" in path:
        path, query = path.split("?", 1)
        query = "?" + query
    path = path.lstrip("/")
    while path.startswith("../"):
        path = path[3:]
    if path.startswith("assets/") or path in ("favicon.svg", "favicon.ico", "manifest.json"):
        return "/" + path + query + frag
    if path in PAGE_MAP:
        return PAGE_MAP[path] + frag
    m = re.match(r"uslugi/([a-z0-9-]+)\.html$", path)
    if m:
        return "/uslugi/%s/" % m.group(1) + frag
    if path.startswith("blog/") or path in DROP_PAGES or path.startswith("drafts/"):
        return None
    if path.startswith("admin/"):
        return "/" + path + query + frag
    die("не знаю, куда на sad56.ru ведёт ссылка %s" % u)


def unwrap_links(s, report):
    """<a href="на страницу spb, которой нет на sad56.ru">текст</a> -> текст."""
    def fix(m):
        attrs, inner = m.group(1), m.group(2)
        h = re.search(r'href="([^"]*)"', attrs)
        if not h or map_url(h.group(1)) is not None:
            return m.group(0)
        if "<h3" in inner or "post-card" in attrs:
            report.append("карточка со ссылкой на %s" % h.group(1))
        return inner
    return re.sub(r"<a\b([^>]*)>(.*?)</a>", fix, s, flags=re.S)


def relink(s):
    def fix_attr(m):
        new = map_url(m.group(2))
        if new is None:
            return m.group(0)
        if new.startswith("/") and m.group(2).startswith("http"):
            new = SITE.rstrip("/") + new            # canonical, og:url остаются полными адресами
        return '%s="%s"' % (m.group(1), new)
    s = re.sub(r'\b(href|src|poster|content)="([^"]*)"', lambda m: fix_attr(m) if m.group(1) != "content" or
               re.match(r"https?://sad56\.", m.group(2)) else m.group(0), s)
    s = re.sub(r'srcset="([^"]*)"', lambda m: 'srcset="%s"' % re.sub(
        r"(^|,\s*)([^\s,]+)", lambda k: k.group(1) + (map_url(k.group(2)) or k.group(2)), m.group(1)), s)
    # адреса внутри JSON-LD и текста
    s = re.sub(r"https://sad56\.(?:spb\.)?ru/[^\"'\s<>)]*",
               lambda m: SITE.rstrip("/") + (map_url(m.group(0)) or "/"), s)
    s = s.replace("https://sad56.spb.ru", SITE.rstrip("/"))
    return s


# ---------- шапка, окно, подвал ----------

NAV = [("/history/", "О центре"), ("/doctors/", "Врачи"), ("/reviews/", "Отзывы"),
       ("/price-and-services/", "Цены"), ("/#uslugi", "Услуги"), ("/smoke/", "Бросить курить"),
       ("/articles/", "Статьи"), ("/contacts/", "Контакты")]
FOOT_NAV = [("/history/", "История центра"), ("/doctors/", "Врачи"), ("/reviews/", "Отзывы"),
            ("/price-and-services/", "Услуги и цены"), ("/smoke/", "Бросить курить"),
            ("/articles/", "Статьи"), ("/contacts/", "Контакты"),
            ("/privacy-policy/", "Политика конфиденциальности"), (ORDER_956N, "Приказ №956н")]


def ru_chrome():
    top, bottom = blog.load_chrome()
    # меню
    nav = "\n".join('      <a href="%s">%s</a>' % (h, t) for h, t in NAV)
    top = re.sub(r'(<nav class="nav"[^>]*>\n).*?(\n    </nav>)', lambda m: m.group(1) + nav + m.group(2), top, flags=re.S)
    mm = "\n".join('  <a href="%s">%s</a>' % (h, t) for h, t in NAV)
    top = re.sub(r'(<div class="mobile-menu" id="mobile-menu">\n).*?(\n  <button type="button" class="mm-a11y")',
                 lambda m: m.group(1) + mm + m.group(2), top, flags=re.S)
    # два номера в шапке
    new_phone = ('<div class="header-phone ru-phones">\n        <a href="tel:%s">%s</a>\n        <a href="tel:%s">%s</a>\n'
                 '        <span>запись круглосуточно, анонимно</span>\n      </div>' % (PHONE1_TEL, PHONE1, PHONE2_TEL, PHONE2))
    top, n = re.subn(r'<div class="header-phone">.*?</div>', new_phone, top, count=1, flags=re.S)
    if n != 1 or "mm-phones" not in top:
        die("не нашёл телефон в шапке history.html")
    # окно: вторая кнопка
    second = ('\n      <a class="btn btn-ghost btn-lg call-big" href="tel:%s">\n        %s\n        %s\n      </a>'
              % (PHONE2_TEL, ICON_PHONE, PHONE2))
    bottom, n = re.subn(r'(<a class="btn btn-primary btn-lg call-big" href="tel:\+78123144482">.*?</a>)',
                        lambda m: m.group(1) + second, bottom, count=1, flags=re.S)
    if n != 1:
        die("не нашёл кнопку звонка в окне history.html")
    # подвал: меню sad56.ru
    fnav = "\n".join('          <li><a href="%s">%s</a></li>' % (h, t) for h, t in FOOT_NAV)
    bottom, n = re.subn(r'(<h4>Навигация</h4>\n        <ul>\n).*?(\n        </ul>)',
                        lambda m: m.group(1) + fnav + m.group(2), bottom, count=1, flags=re.S)
    if n != 1:
        die("не нашёл меню в подвале history.html")
    # закреплённая кнопка звонка на телефоне
    bottom = bottom.replace('<footer class="footer">',
                            '<button type="button" class="ru-callbar" data-open-modal>%sПозвонить</button>\n\n'
                            '<footer class="footer">' % ICON_PHONE, 1)
    top = top.replace(' class="active"', "")
    return top, bottom


def mark_active(fragment, href):
    return fragment.replace('<a href="%s">' % href, '<a href="%s" class="active">' % href)


def fix_head(s):
    """Счётчики sad56.ru, свой ru.css, без RSS блога spb."""
    s, n = re.subn(r"  <!-- Yandex\.Metrika counter -->.*?<!-- /Yandex\.Metrika counter -->", lambda m: COUNTERS_HEAD,
                   s, count=1, flags=re.S)
    if n != 1:
        die("не нашёл счётчик в <head>")
    s, n = re.subn(r'<noscript><div><img src="https://mc\.yandex\.ru/watch/113325506"[^>]*></div></noscript>',
                   COUNTERS_BODY, s, count=1)
    if n != 1:
        die("не нашёл <noscript> счётчика")
    s = re.sub(r'\n  <link rel="alternate" type="application/rss\+xml"[^>]*>', "", s)
    s = re.sub(r'(<link rel="stylesheet" href="[^"]*assets/css/style\.css[^"]*">)',
               r'\1\n  <link rel="stylesheet" href="/assets/css/ru.css?v=%s">' % CSS_RU_V, s, count=1)
    if "ru.css" not in s:
        die("не нашёл style.css в <head>")
    return s


def swap_chrome(s, chrome, active):
    """Шапку и подвал страницы spb заменяет на шапку и подвал sad56.ru."""
    top, bottom = chrome
    a, b = s.find('<header class="header"'), s.find("<main>")
    c, d = s.find("</main>"), s.find('<script src="')
    d = s.find('<script src="', c)
    if min(a, b, c, d) < 0 or not a < b < c < d:
        die("не разобрал шапку и подвал страницы")
    return s[:a] + mark_active(top, active) + s[b:c + len("</main>")] + bottom + s[d:]


# ---------- страницы ----------

def clear_block(s, name):
    return re.sub(r"<!-- %s:start -->.*?<!-- %s:end -->" % (name, name), "", s, flags=re.S)


def build_static(chrome, report):
    for src, url in STATIC.items():
        s = read(src)
        for block in ("home-blog", "price-blog", "smoke-blog"):
            s = clear_block(s, block)
        s = swap_chrome(s, chrome, url)
        s = fix_head(s)
        s = unwrap_links(s, report)
        s = relink(s)
        write(out_rel(url), s)


class RuCtx(blog.Ctx):
    """Ссылки для страниц, собранных функциями blog.py: статей блога spb на sad56.ru нет."""
    def article_href(self, slug):
        if slug == "ganzha-osnovatel":
            return "/doctors/ganzha-oleg-vladimirovich/"
        return None

    def service_href(self, slug):
        a = self.services.get(slug)
        if not a:
            die("ссылка на несуществующую услугу usluga:%s" % slug)
        return "/uslugi/%s/" % slug if a["status"] == "approved" else None


def load_sources():
    import datetime
    today = datetime.date.today().isoformat()
    articles = {}
    for f in sorted(os.listdir(blog.SRC)):
        if f.endswith(".md"):
            a = blog.parse_source(os.path.join(blog.SRC, f))
            articles[a["slug"]] = a
    services = {}
    for f in sorted(os.listdir(blog.SVC_SRC)):
        if f.endswith(".md"):
            a = blog.parse_source(os.path.join(blog.SVC_SRC, f), ("slug", "title", "description", "status"))
            a["services"] = [x.strip() for x in a.get("services", "").split(",") if x.strip()]
            if a["status"] == "approved" and a["published"] > today:
                a["status"] = "draft"
            services[a["slug"]] = a
    return articles, services


def second_phone_buttons(s):
    """Кнопка со вторым номером рядом с каждой большой кнопкой первого номера (полоса услуги,
    «Если нужна помощь сейчас»)."""
    btn = re.compile(r'(<a class="btn btn-primary btn-lg" href="tel:\+78123144482">.*?\(812\) 314-44-82</a>)', re.S)

    def add(m):
        return ('<div class="ru-call2">' + m.group(1) +
                '<a class="btn btn-ghost btn-lg" href="tel:%s">%s%s</a></div>' % (PHONE2_TEL, ICON_PHONE, PHONE2))
    return btn.sub(add, s)


def build_services(chrome, report):
    prices = blog.load_prices()
    articles, services = load_sources()
    ctx = RuCtx("/", "live", articles, prices, services)
    live = [a for a in services.values() if a["status"] == "approved"]
    for a in live:
        page, _ = blog.service_page(a, ctx, chrome)
        page = fix_head(page)
        page = second_phone_buttons(page)
        page = unwrap_links(page, report)
        page = relink(page)
        write("uslugi/%s/index.html" % a["slug"], page)
    return live


# ---------- файлы ----------

def copy_assets(report):
    """Копирует в dist-ru только то, на что ссылаются страницы."""
    used = set()
    for dirpath, _, files in os.walk(OUT):
        for f in files:
            if f.endswith((".html", ".css")):
                s = open(os.path.join(dirpath, f), encoding="utf-8").read()
                for u in re.findall(r'(?:href|src|poster)="(/[^"#?]+)', s) + \
                        re.findall(r'srcset="([^"]+)"', s) + re.findall(r"url\(['\"]?(/?[^)'\"]+)", s):
                    for part in re.split(r",\s*", u):
                        p = part.split()[0] if part.split() else ""
                        if p.startswith("/assets/") or p in ("/favicon.svg", "/favicon.ico"):
                            used.add(p.lstrip("/"))
    # шрифты и картинки, которые подтягивает сам style.css
    css = read("assets/css/style.css")
    for u in re.findall(r"url\(['\"]?([^)'\"]+)", css):
        if not u.startswith(("data:", "http")):
            used.add(os.path.normpath(os.path.join("assets/css", u)))
    for rel in sorted(used):
        src = os.path.join(RU_SRC, rel) if os.path.exists(os.path.join(RU_SRC, rel)) else os.path.join(ROOT, rel)
        if not os.path.exists(src):
            report.append("нет файла %s" % rel)
            continue
        dst = os.path.join(OUT, rel)
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        shutil.copy2(src, dst)
    # main.js: цель «окно Позвонить» в наш счётчик; счётчик кликов /admin/ включим,
    # когда админка переедет на sad56.ru (этап 3, шаг 5)
    js = read("assets/js/main.js")
    js, n1 = re.subn(r'window\.ym\(113325506, "reachGoal", "call_modal"\)',
                     'window.ym(114892093, "reachGoal", "call_modal")', js)
    js, n2 = re.subn(r'if \(navigator\.sendBeacon && location\.pathname', 'if (false && navigator.sendBeacon && location.pathname', js)
    if n1 != 1 or n2 != 1:
        die("main.js изменился: не нашёл цель Метрики или счётчик кликов")
    write("assets/js/main.js", js)
    return used


# ---------- проверка ----------

def check(report):
    errors, pending = [], set()
    files = set()
    for dirpath, _, fs in os.walk(OUT):
        for f in fs:
            files.add(os.path.relpath(os.path.join(dirpath, f), OUT))
    for rel in sorted(files):
        if not rel.endswith(".html"):
            continue
        s = open(os.path.join(OUT, rel), encoding="utf-8").read()
        if "spb.ru" in s:
            errors.append("%s: упоминание spb.ru" % rel)
        for u in re.findall(r"https?://sad56\.ru/[^\"'\s<>)]*", s):
            if re.search(r"\.html(#|$)", u) or u.startswith("http://"):
                errors.append("%s: адрес не по схеме sad56.ru: %s" % (rel, u))
        if "113325506" in s:
            errors.append("%s: счётчик spb 113325506" % rel)
        for cnt in ("114892093", "88937387"):
            if "ym(%s" % cnt not in s:
                errors.append("%s: нет счётчика %s" % (rel, cnt))
        if PHONE1 not in s or PHONE2 not in s:
            errors.append("%s: нет обоих номеров" % rel)
        if "Имеются противопоказания. Необходима консультация специалиста." not in s:
            errors.append("%s: нет приписки о противопоказаниях" % rel)
        if "—" in s:
            errors.append("%s: длинное тире" % rel)
        for u in re.findall(r'(?:href|src|poster)="([^"]+)"', s):
            if re.match(r"^(https?:|tel:|mailto:|#|data:)", u):
                continue
            if not u.startswith("/"):
                errors.append("%s: относительная ссылка %s" % (rel, u))
                continue
            path = urllib.parse.unquote(u.split("#")[0].split("?")[0])
            if path in PENDING or path == "":
                pending.add(path)
                continue
            target = out_rel(path)
            if target not in files and not os.path.isdir(os.path.join(OUT, path.lstrip("/"))):
                errors.append("%s: битая ссылка %s" % (rel, u))
    return errors, sorted(pending)


def main():
    if "--check" not in sys.argv:
        if os.path.isdir(OUT):
            shutil.rmtree(OUT)
        os.makedirs(OUT)
        blog.SITE = SITE
        report = []
        chrome = ru_chrome()
        build_static(chrome, report)
        live = build_services(chrome, report)
        copy_assets(report)
        for r in report:
            print("  ! " + r)
        print("собрано: %d страниц услуг, %d страниц spb по старым адресам" % (len(live), len(STATIC)))
    errors, pending = check([])
    for e in errors:
        print("ОШИБКА " + e)
    print("ссылки на страницы, которые ещё будут собраны: %s" % ", ".join(pending))
    print("ошибок: %d" % len(errors))
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
