"""Import, review, and approve story/menu photo matches. Run --help for usage."""
import argparse
import json
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'backend'))
from core import Engine, HALLS, MEALS, normalize_menu
from stories import ROOT, LIBRARY, import_story, read_record, write_record, suggest_matches, approve


def menus(date=None):
    if date:
        return [menu for group in Engine(mode='live').menus_for_meals(date, MEALS).values() for menu in group]
    result = []
    for path in sorted((ROOT / 'data/menu-history').glob('*.json')):
        try:
            raw = json.loads(path.read_text())
            date = raw['date']; date = f'{date[:4]}-{date[4:6]}-{date[6:8]}'
            hall = next(h for h, (_, slug) in HALLS.items() if raw['location'] == slug)
            result.extend(normalize_menu(raw, hall, date, meal) for meal in MEALS)
        except (ValueError, KeyError, StopIteration): continue
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    new = commands.add_parser('import', help='OCR an image; save pending suggestions for review')
    new.add_argument('image', type=Path)
    new.add_argument('--source-url')
    new.add_argument('--served-date', help='Original serving date, YYYY-MM-DD, only if independently known')
    new.add_argument('--menu-date', help='Date of official menu to compare; otherwise use local menu archive')
    new.add_argument('--hall', choices=list(HALLS), help='Override only when the source hall is known')
    review = commands.add_parser('review'); review.add_argument('id')
    match = commands.add_parser('match', help='Recompute suggestions against another official menu date')
    match.add_argument('id'); match.add_argument('--menu-date', required=True); match.add_argument('--hall', choices=list(HALLS))
    accept = commands.add_parser('approve', help='Approve a human-verified candidate for future photo reuse')
    accept.add_argument('id'); accept.add_argument('--candidate', type=int, required=True, help='Zero-based index in candidates')
    args = parser.parse_args()
    if args.command == 'import':
        record = import_story(args.image, menus(args.menu_date), args.hall, args.served_date, args.source_url)
    elif args.command == 'approve': record = approve(args.id, args.candidate)
    elif args.command == 'match':
        record = read_record(args.id)
        record.update(suggest_matches(record['ocr'], menus(args.menu_date), args.hall))
        record.update(status='pending', match=None)
        write_record(record)
    else: record = read_record(args.id)
    print(json.dumps(record, indent=2))
    print(f"\nSaved locally: {LIBRARY / 'records' / (record['id'] + '.json')}", file=sys.stderr)


if __name__ == '__main__': main()
