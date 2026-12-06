"""USC's date-specific hall hours, intersected with standard meal periods."""
import datetime as dt
import html
import os
import re
import ssl
import urllib.request
from zoneinfo import ZoneInfo

SOURCE = 'https://hospitality.usc.edu/hours-of-operation/'
ZONE = ZoneInfo('America/Los_Angeles')
HALL_IDS = {'405': 'evk', '406': 'parkside', '407': 'university-village'}
# USC FAQ meal boundaries; brunch spans breakfast/lunch on weekend menus.
PERIODS = {'breakfast': (0, 11), 'brunch': (0, 16), 'lunch': (11, 16), 'dinner': (16, 24)}


def fetch_page():
    context = ssl.create_default_context(cafile=os.environ.get('SSL_CERT_FILE') or '/etc/ssl/cert.pem')
    with urllib.request.urlopen(SOURCE, context=context, timeout=8) as response:
        return response.read(2_000_000).decode('utf-8')


def parse_hours(page, date):
    day = dt.date.fromisoformat(date)
    def text(value): return html.unescape(re.sub('<[^>]*>', ' ', value)).strip()
    categories = set()
    for attrs, content in re.findall(r'<div\b([^>]*class="hours-description[^"]*"[^>]*)>(.*?)</div>', page, re.S):
        dates = re.findall(r'[A-Z][a-z]+ \d{1,2}, \d{4}', text(content))
        category = re.search(r'data-category="([^"]+)"', attrs)
        if len(dates) == 2 and category:
            start, end = [dt.datetime.strptime(d, '%B %d, %Y').date() for d in dates]
            if start <= day <= end: categories.add(category[1])
    result = {}
    for attrs, content in re.findall(r'<table\b([^>]*)>(.*?)</table>', page, re.S):
        location = re.search(r'data-location="([^"]+)"', attrs)
        category = re.search(r'data-category="([^"]+)"', attrs)
        if not location or location[1] not in HALL_IDS or not category or category[1] not in categories: continue
        for row in re.findall(r'<tr\b[^>]*>(.*?)</tr>', content, re.S):
            label = re.search(r'<th\b[^>]*>(.*?)</th>', row, re.S)
            value = re.search(r'<td\b[^>]*>(.*?)</td>', row, re.S)
            if not label or not value or text(label[1]) not in (day.strftime('%m/%d'), day.strftime('%a')): continue
            value = text(value[1])
            intervals = []
            for start, end in re.findall(r'(\d{1,2}:\d{2}\s*[AP]M)\s*[–-]\s*(\d{1,2}:\d{2}\s*[AP]M)', value, re.I):
                a, b = [dt.datetime.combine(day, dt.datetime.strptime(t.replace(' ', '').upper(), '%I:%M%p').time(), ZONE) for t in (start, end)]
                if b <= a: b += dt.timedelta(days=1)
                intervals.append((a, b))
            if intervals or value.lower() == 'closed': result[HALL_IDS[location[1]]] = intervals
    return result


def meal_deadlines(menus, hours, date):
    midnight = dt.datetime.combine(dt.date.fromisoformat(date), dt.time(), ZONE)
    deadlines = {}
    for meal, halls in menus.items():
        candidates = [m for m in halls if m['status'] == 'available']
        if not candidates or any(m.get('fetchFailed') or m['status'] == 'stale' for m in halls): continue
        if any(m['id'] not in hours for m in candidates): continue
        start, end = [midnight + dt.timedelta(hours=h) for h in PERIODS[meal]]
        ends = [min(b, end) for m in candidates for a, b in hours[m['id']] if max(a, start) < min(b, end)]
        # A menu can be published even on an officially closed day.
        deadlines[meal] = max(ends, default=midnight).timestamp()
    return deadlines
