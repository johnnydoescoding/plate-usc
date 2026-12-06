"""Local OCR import and reviewable matches; no Instagram scraping or invented dates."""
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import uuid

ROOT = Path(__file__).resolve().parents[1]
LIBRARY = ROOT / 'data/story-library'


def normalized(text):
    return ' '.join(re.findall(r'[a-z0-9]+', text.lower()))


def specialties(menu):
    for station in menu.get('stations', []):
        items = station.get('items', [])
        for index, item in enumerate(items):
            name = item['name']
            if re.search(r'\bbar\s*(\([^)]*\)|available\b.*)?$', name, re.I) and not any(
                    word in normalized(name).split() for word in ('salad', 'deli', 'waffle')):
                end = index + 1
                while end < len(items):
                    following = items[end]['name']
                    if re.search(r'\bbar\s*(\([^)]*\)|available\b.*)?$', following, re.I) or (
                            following.isupper() and any(c.isalpha() for c in following)):
                        break
                    end += 1
                yield name, dict(station, items=items[index:end])


def suggest_matches(lines, menus, hall_hint=None):
    # OCR is evidence, not instructions. A score ranks review suggestions only.
    text = normalized(' '.join(line['text'] for line in lines if line['confidence'] >= 0.5))
    words = set(text.split())
    detected = [hall for hall, aliases in {
        'evk': ['evk', 'everybody s kitchen', 'everybodys kitchen'],
        'parkside': ['parkside'], 'university-village': ['usc village', 'village dining']
    }.items() if any(re.search(r'\b' + re.escape(alias) + r'\b', text) for alias in aliases)]
    hall = hall_hint or (detected[0] if len(detected) == 1 else None)
    results = []
    for menu in menus:
        if menu.get('status') != 'available' or (hall and menu['id'] != hall): continue
        for specialty, station in specialties(menu):
            title = set(normalized(re.sub(r'\(.*?\)', '', specialty)).split()) - {'bar', 'available', 'at', 'the', 'and'}
            if not title: continue
            overlap = title & words
            coverage = len(overlap) / len(title)
            if coverage < 0.8: continue
            evidence = sorted(overlap)
            results.append({'hall': menu['id'], 'menuDate': menu['date'], 'meal': menu['meal'],
                            'specialty': specialty, 'score': round(coverage, 3),
                            'matchedWords': evidence, 'referenceItems': [i['name'] for i in station['items']]})
    return {'detectedHalls': detected, 'hall': hall,
            'candidates': sorted(results, key=lambda r: (-r['score'], r['menuDate'], r['hall'], r['meal']))[:20]}


def run_ocr(path):
    cache = ROOT / 'data/ocr-cache'
    os.environ.setdefault('PADDLE_PDX_CACHE_HOME', str(cache / 'paddlex'))
    os.environ.setdefault('HF_HOME', str(cache / 'huggingface'))
    os.environ.setdefault('PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK', 'True')
    from paddleocr import PaddleOCR
    ocr = PaddleOCR(use_doc_orientation_classify=False,
                    use_doc_unwarping=False, use_textline_orientation=False,
                    text_detection_model_name='PP-OCRv5_mobile_det',
                    text_recognition_model_name='en_PP-OCRv5_mobile_rec')
    lines = []
    for result in ocr.predict(str(path)):
        data = result.json
        if isinstance(data, str): data = json.loads(data)
        data = data.get('res', data)
        for text, score in zip(data.get('rec_texts', []), data.get('rec_scores', [])):
            lines.append({'text': text, 'confidence': float(score)})
    return lines


def write_record(record, library=LIBRARY):
    directory = Path(library) / 'records'; directory.mkdir(parents=True, exist_ok=True)
    path = directory / (record['id'] + '.json')
    temp = path.with_suffix('.' + uuid.uuid4().hex + '.tmp')
    temp.write_text(json.dumps(record, indent=2, allow_nan=False)); temp.replace(path)


def read_record(story_id, library=LIBRARY):
    if not re.fullmatch('[a-f0-9]{64}', story_id): raise ValueError('Invalid story ID')
    return json.loads((Path(library) / 'records' / (story_id + '.json')).read_text())


def import_story(path, menus, hall_hint=None, served_date=None, source_url=None, library=LIBRARY, ocr=run_ocr):
    path = Path(path)
    if served_date: dt.date.fromisoformat(served_date)
    if hall_hint not in (None, 'evk', 'parkside', 'university-village'): raise ValueError('Unknown hall')
    if not path.is_file() or path.stat().st_size > 20_000_000: raise ValueError('Use an image under 20 MB')
    from PIL import Image
    with Image.open(path) as image:
        if image.format not in ('PNG', 'JPEG'): raise ValueError('Use PNG or JPEG')
        extension = '.png' if image.format == 'PNG' else '.jpg'
        image.verify()
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    existing = Path(library) / 'records' / (digest + '.json')
    if existing.exists(): return read_record(digest, library)
    lines = ocr(path)
    suggestions = suggest_matches(lines, menus, hall_hint)
    images = Path(library) / 'images'; images.mkdir(parents=True, exist_ok=True)
    image_path = images / (digest + extension)
    shutil.copyfile(path, image_path)
    record = {'id': digest, 'image': image_path.name, 'sourceURL': source_url,
              'importedAt': dt.datetime.now(dt.timezone.utc).isoformat(), 'servedDate': served_date,
              'ocr': lines, **suggestions, 'status': 'pending', 'match': None}
    write_record(record, library)
    return record


def approve(story_id, candidate_index, library=LIBRARY):
    record = read_record(story_id, library)
    if not 0 <= candidate_index < len(record['candidates']): raise ValueError('Choose a listed candidate index')
    record.update(status='approved', match=record['candidates'][candidate_index],
                  reviewedAt=dt.datetime.now(dt.timezone.utc).isoformat())
    write_record(record, library)
    return record


def photos_for_menu(menu, library=LIBRARY):
    """Only reviewed historical photos; a repeated bar alone doesn't confirm identical dishes."""
    results = []
    for path in sorted((Path(library) / 'records').glob('*.json')):
        try: record = json.loads(path.read_text())
        except (ValueError, OSError): continue
        match = record.get('match')
        if record.get('status') != 'approved' or not match or match['hall'] != menu['id']: continue
        for name, station in specialties(menu):
            if normalized(name) != normalized(match['specialty']): continue
            # Conservative reuse: confirm the same station's published dish set.
            if {normalized(i['name']) for i in station['items']} != {normalized(i) for i in match['referenceItems']}: continue
            results.append({'storyID': record['id'], 'image': record['image'], 'specialty': name,
                            'label': 'Previous serving', 'servedDate': record.get('servedDate'),
                            'sourceURL': record.get('sourceURL')})
    return results
