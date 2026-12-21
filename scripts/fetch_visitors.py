"""Save visitor counts by country from GoatCounter to data/visitors.json.

Run by .github/workflows/visitors.yml once a day. The API key stays in the
GOATCOUNTER_TOKEN repository secret: the page only reads the JSON file, so the
key is never exposed to visitors.

Run it yourself with:  GOATCOUNTER_TOKEN=... python3 scripts/fetch_visitors.py
"""
import datetime as dt
import json
import os
import pathlib
import sys
import time
import urllib.error
import urllib.request

SITE = 'https://hanikim127.goatcounter.com'
SINCE = '2026-12-17'          # the day counting started
OUT = pathlib.Path(__file__).resolve().parent.parent / 'data' / 'visitors.json'


def get(path, **params):
    query = '&'.join(f'{k}={v}' for k, v in params.items())
    req = urllib.request.Request(
        f'{SITE}/api/v0/{path}?{query}',
        headers={'Authorization': 'Bearer ' + os.environ['GOATCOUNTER_TOKEN'],
                 'Content-Type': 'application/json'})
    # GoatCounter sometimes answers 404 to the first request of the day, when it records the key's
    # "last used" time; the same request then succeeds. Retry a few times before giving up.
    for attempt in range(4):
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            body = e.read().decode('utf-8', 'replace')[:300]
            print(f'{path}: HTTP {e.code} {body} (attempt {attempt + 1})', file=sys.stderr)
            if e.code != 404 or attempt == 3:
                raise
            time.sleep(5)


def main():
    now = dt.datetime.now(dt.timezone.utc).replace(minute=0, second=0, microsecond=0)
    end = (now + dt.timedelta(hours=1)).strftime('%Y-%m-%dT%H:%M:%SZ')
    start = SINCE + 'T00:00:00Z'

    countries, offset = [], 0
    while True:
        page = get('stats/locations', start=start, end=end, limit=100, offset=offset)
        countries += [{'code': s.get('id', ''), 'name': s['name'], 'count': s['count']}
                      for s in page.get('stats', []) if s.get('count')]
        if not page.get('more'):
            break
        offset += 100

    countries.sort(key=lambda c: -c['count'])
    data = {
        'since': SINCE,
        'updated': now.strftime('%Y-%m-%d'),
        'total': sum(c['count'] for c in countries),
        'countries': countries,
    }
    # Counts are cumulative since SINCE, so a drop means a bad response: keep the saved counts.
    if OUT.exists():
        saved = json.loads(OUT.read_text())
        if data['total'] < saved.get('total', 0):
            print(f"Got {data['total']} visitors, fewer than the saved {saved['total']}; keeping the saved counts.")
            return
    OUT.parent.mkdir(exist_ok=True)
    OUT.write_text(json.dumps(data, indent=2, ensure_ascii=False) + '\n')
    print(f"{data['total']} visitors from {len(countries)} countries")


if __name__ == '__main__':
    main()
