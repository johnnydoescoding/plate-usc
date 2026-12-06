"""Classify recurring dishes without dropping anything from the published menu."""
import copy
import datetime as dt
from collections import Counter


def key(name):
    return ' '.join(name.casefold().split())


def classify(menu, snapshots):
    result = copy.deepcopy(menu)
    today = dt.date.fromisoformat(menu['date'])
    days = {}
    for snapshot in snapshots:
        old = snapshot.get('menu', {})
        if (old.get('id') != menu['id'] or old.get('meal') != menu['meal']
                or old.get('status') != 'available'):
            continue
        date = dt.date.fromisoformat(old['date'])
        if not 1 <= (today - date).days <= 14:
            continue
        names = {key(i['name']) for s in old['stations'] for i in s['items']}
        if names:
            days[old['date']] = names
    counts = Counter(name for names in days.values() for name in names)
    result['stapleHistoryDays'] = len(days)
    for station in result['stations']:
        for item in station['items']:
            item['isStaple'] = len(days) >= 7 and counts[key(item['name'])] * 5 >= len(days) * 4
    return result
