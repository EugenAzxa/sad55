#!/usr/bin/env python3
"""Сообщить поисковикам о новых и изменённых страницах (протокол IndexNow).

IndexNow принимают Яндекс, Bing (а через него Copilot и ChatGPT-поиск), Seznam, Naver.
Google IndexNow не поддерживает: он сам читает sitemap.xml с честными датами lastmod.

    python3 indexnow.py                  оба сайта (sad56.spb.ru и sad56.ru): адреса из живых sitemap.xml за 3 дня
    python3 indexnow.py --days 7         то же за 7 дней
    python3 indexnow.py --all            все адреса из sitemap.xml
    python3 indexnow.py URL [URL ...]    только эти адреса

GitHub Actions запускает его раз в день (.github/workflows/indexnow.yml), поэтому
новая статья попадает в поисковики сама, как бы её ни залили на сервер.
"""
import datetime, json, re, sys, urllib.request

# Сайты и их ключи: файл <ключ>.txt лежит в корне каждого сайта, не удалять.
SITES = (
    ('https://sad56.spb.ru/', '5aba21da6648ee7d9161d52d6ba2bde3'),
    ('https://sad56.ru/', '6c9ecee19dd2b999bf5256510e2b0dbe'),   # с 11.12.2026
)
# api.indexnow.org сам передаёт адреса всем участникам (Bing, Яндекс и др.).
ENDPOINTS = ('https://yandex.com/indexnow', 'https://api.indexnow.org/indexnow')


def live_sitemap(site):
    req = urllib.request.Request(site + 'sitemap.xml', headers={'User-Agent': 'sad56-indexnow'})
    with urllib.request.urlopen(req, timeout=30) as r:
        xml = r.read().decode('utf-8')
    return re.findall(r'<loc>([^<]+)</loc>\s*<lastmod>([^<]+)</lastmod>', xml)


def send(urls, site, key):
    """Ошибка здесь ничего не ломает: печатаем код ответа и всё. 200/202 = принято."""
    host = site.split('/')[2]
    if not urls:
        print('IndexNow %s: новых адресов нет' % host)
        return
    body = json.dumps({'host': host, 'key': key, 'keyLocation': site + key + '.txt',
                       'urlList': urls}).encode('utf-8')
    for ep in ENDPOINTS:
        req = urllib.request.Request(ep, data=body, method='POST',
                                     headers={'Content-Type': 'application/json; charset=utf-8'})
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                code = r.status
        except Exception as e:
            code = getattr(e, 'code', None) or str(e)
        print('IndexNow %s -> %s: адресов %d, ответ %s' % (host, ep.split('/')[2], len(urls), code))


def main(argv):
    if argv and not argv[0].startswith('--'):
        for site, key in SITES:
            mine = [u for u in argv if u.startswith(site)]
            if mine:
                send(mine, site, key)
        return
    days = int(argv[argv.index('--days') + 1]) if '--days' in argv else 3
    since = (datetime.date.today() - datetime.timedelta(days=days)).isoformat()
    for site, key in SITES:
        try:
            pairs = live_sitemap(site)
        except Exception as e:
            print('IndexNow %s: sitemap не прочитан (%s)' % (site, e))
            continue
        if '--all' in argv:
            send([u for u, _ in pairs], site, key)
            continue
        fresh = [u for u, d in pairs if d >= since]
        for u in fresh:
            print('  ' + u)
        send(fresh, site, key)


if __name__ == '__main__':
    main(sys.argv[1:])
