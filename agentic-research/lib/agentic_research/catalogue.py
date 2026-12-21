"""Standalone catalogue pages: build() renders a project folder to one HTML file.

Vendored and adapted from the research-catalogue skill's build.py (glebis/claude-skills);
standard library only. Differences: callable function, errors are ValueErrors, `dek`
may hold several blank-line separated paragraphs, the template ships in templates/.

Project folder: catalogue.json, items.json, snapshot.json, optional profile.json,
items-meta.json, assets/manifest.json, template.html (override).
"""
import base64
import html
import json
import re
from datetime import date
from pathlib import Path

from . import ledger, shortlist
from .urls import check_url

TEMPLATE = Path(__file__).resolve().parents[2] / "templates" / "catalogue.html"
RESERVED = {'sort', 'direction', 'view', 'q', 'favorites', 'item', 'call', 'date', 'name'}
DATE_KINDS = {'deadline', 'event', 'published', 'other'}
ISO = re.compile(r'\d{4}-\d{2}-\d{2}')


def need(condition, message):
    if not condition:
        raise ValueError(message)


# Interface copy. A project overrides any of these under "strings" in catalogue.json.
DEFAULT_STRINGS = {
    'skip': 'Skip to results',
    'timeline': 'Date timeline',
    'filtersLabel': 'Catalogue filters',
    'filters': 'Filters & sorting',
    'search': 'Search',
    'searchPlaceholder': 'Name, place or keyword',
    'favourites': 'Favourites',
    'all': 'All',
    'order': 'Order',
    'byDate': 'By date',
    'byCost': 'By price',
    'byName': 'By name',
    'criteria': 'Selection criteria',
    'viewLabel': 'Catalogue view',
    'cards': 'Cards',
    'table': 'Table',
    'list': 'List',
    'thisWeek': 'This week',
    'lastWeek': 'Last week',
    'confirmedSummary': '{n} of {total} confirmed at the original source.',
    'stillOpen': 'Still open:',
    'reset': 'Reset filters',
    'download': 'Download HTML',
    'print': 'Print',
    'tableRegion': 'Comparison table; scroll right if needed',
    'nameColumn': 'Name',
    'close': 'Close',
    'researched': 'Full details as researched on {date}',
    'count': '{n} of {total} {noun}',
    'active': '{n} active',
    'noMatches': 'No matching {noun}',
    'emptyEdition': 'No {noun} in this edition yet',
    'emptyMessage': 'Entries will appear after the research is updated.',
    'details': 'Full details & sources',
    'detailsShort': 'Details',
    'source': 'Official page →',
    'addFavourite': 'Add to favourites',
    'removeFavourite': 'Remove from favourites',
    'imageAndDetails': 'Image and details',
    'noImage': 'No image confirmed',
    'noImageLong': 'No official image has been confirmed.',
    'imageFailed': 'Image could not load · source in details',
    'credit': 'Credit',
    'creatorCredit': 'Creator / credit',
    'imageSource': 'Official image source',
    'free': 'Free',
    'byMeasure': 'By {label}',
    'today': 'Today',
    'and': 'and',
    'more': '{n} more',
    'status': 'Status',
    'verification': 'Verification',
    'checked': 'checked {date}',
    'confidence': '{level} confidence',
    'notChecked': 'not yet checked',
    'sortAsc': 'sort ascending',
    'sortedAsc': 'ascending; switch to descending',
    'sortedDesc': 'descending; switch to ascending',
    'ascending': 'ascending',
    'descending': 'descending',
    'themeDark': 'Switch to dark theme',
    'themeLight': 'Switch to light theme',
    'snapshot': 'Snapshot: {date}.',
}
DEFAULT_FIELDS = {'name': 'name', 'short': 'short', 'subtitle': 'place', 'url': 'url', 'sources': 'extra'}

# Date wording depends on what the date means. Project "strings" still win.
DATE_STRINGS = {
    'deadline': {
        'dateLabel': 'Deadline', 'timeline': 'Deadline timeline', 'byDate': 'By deadline',
        'next': 'Next to close', 'closed': 'Closed', 'leftToday': 'Closes today', 'leftOne': '1 day left', 'leftMany': '{n} days left',
        'allPast': 'Every deadline in this edition has passed.', 'rangeOne': 'Deadline {date}', 'rangeMany': 'Deadlines {from} – {to}',
    },
    'event': {
        'dateLabel': 'Date', 'timeline': 'Event timeline', 'byDate': 'By date',
        'next': 'Next up', 'closed': 'Past', 'leftToday': 'Today', 'leftOne': 'Tomorrow', 'leftMany': 'In {n} days',
        'allPast': 'Every event in this edition has passed.', 'rangeOne': 'Date {date}', 'rangeMany': 'Dates {from} – {to}',
    },
    'published': {
        'dateLabel': 'Published', 'timeline': 'Publication timeline', 'byDate': 'Newest first',
        'latest': 'Most recent', 'ageFuture': 'Forthcoming', 'ageToday': 'Today', 'ageOne': 'Yesterday', 'ageDays': '{n} days ago',
        'ageMonth': '1 month ago', 'ageMonths': '{n} months ago', 'ageYear': '1 year ago', 'ageYears': '{n} years ago',
        'rangeOne': 'Published {date}', 'rangeMany': 'Published {from} – {to}',
    },
    'other': {
        'dateLabel': 'Date', 'timeline': 'Timeline', 'byDate': 'By date',
        'rangeOne': 'Date {date}', 'rangeMany': 'Dates {from} – {to}',
    },
}

DEFAULT_STATUSES = [
    ['verified', 'Verified', 'ok'],
    ['unverified', 'Unverified', 'warn'],
    ['conflicting', 'Conflicting sources', 'alert'],
    ['outdated', 'Needs re-check', 'warn'],
]


def lower_first(text):
    return text[:1].lower() + text[1:]


def normalise_measures(schema, strings):
    """Turn the legacy single "cost" block into the first measure and fill measure defaults."""
    measures = [dict(m) for m in schema.get('measures', [])]
    if 'cost' in schema:
        c = schema['cost']
        measures.insert(0, {
            'key': 'cost', 'field': c['field'], 'label': c.get('label', 'Price'), 'sortLabel': c.get('sortLabel'),
            'sortChip': strings.get('byCost'), 'format': 'currency', 'currency': c.get('currency', 'EUR'),
            'note': c.get('note'), 'tableNote': c.get('tableNote'), 'approxIf': c.get('approxIf', []),
            'zeroLabel': strings['free'], 'zeroFilter': c.get('freeFilter'), 'zeroKey': 'free', 'detail': c.get('detail'),
        })
    for m in measures:
        m.setdefault('key', m['field'])
        m.setdefault('format', 'number')
        m.setdefault('better', 'low')
        m['sortLabel'] = m.get('sortLabel') or m['label']
        m['sortChip'] = m.get('sortChip') or fill(strings['byMeasure'], {'label': lower_first(m['label'])})
        if m.get('zeroFilter'):
            m.setdefault('zeroKey', m['key'] + '-zero')
        if m['format'] == 'currency' and m.get('zeroLabel') is None:
            m['zeroLabel'] = strings['free']
    keys = [m['key'] for m in measures] + [m['zeroKey'] for m in measures if m.get('zeroFilter')]
    need(len(set(keys)) == len(keys), 'Measure keys must be unique')
    return measures


def normalise_verification(schema, strings):
    v = schema.get('verification')
    if not v:
        return None
    v = {'field': 'status', 'checked': 'checked', 'confidence': 'confidence', 'note': 'verificationNote', 'filter': True, **v}
    values = v.get('values') or DEFAULT_STATUSES
    v['values'] = [list(x) + [''] * (3 - len(x)) for x in values]
    if v['filter']:
        schema.setdefault('facets', []).append({
            'key': 'status', 'field': v['field'], 'label': strings['status'], 'counts': True,
            'options': [[value, label] for value, label, _ in v['values']],
        })
    return v


def read_json(path, default=None):
    if path.exists():
        return json.loads(path.read_text())
    if default is None:
        raise ValueError(f'Missing {path}')
    return default


def first_existing(root, *names):
    for name in names:
        if (root / name).exists():
            return root / name
    return root / names[0]


def inline_md(text):
    """Escape text, then turn **bold** into <b>bold</b>."""
    return re.sub(r'\*\*(.+?)\*\*', r'<b>\1</b>', html.escape(text, quote=False))


def fill(text, values):
    return re.sub(r'\{(\w+)\}', lambda m: str(values.get(m.group(1), m.group(0))), text)


def long_date(iso, locale):
    d = date.fromisoformat(iso)
    return f'{d.day} {d:%B %Y}' if locale.startswith('en') else iso


def as_list(value):
    if isinstance(value, list):
        return value
    return [] if value in (None, '') else [value]


def resolve_facets(schema, items):
    """Give every item a list under each facet key and every facet a full option list."""
    for facet in schema.get('facets', []):
        key = facet['key']
        need(key not in RESERVED, f'Facet key "{key}" is reserved for page state')
        field = facet.get('field', key)
        allowed, other = facet.get('values'), facet.get('other')
        for item in items:
            values = as_list(item.get(field))
            if allowed is not None:
                values = [v if v in allowed else other for v in values] or ([other] if other else [])
                values = [v for v in dict.fromkeys(values) if v]
            item[key] = values
        if 'options' in facet:
            facet['options'] = [o if isinstance(o, list) else [o, o] for o in facet['options']]
        elif allowed is not None:
            facet['options'] = [[v, v] for v in allowed + ([other] if other and other not in allowed else [])]
        else:
            seen = dict.fromkeys(v for item in items for v in item[key])
            facet['options'] = [[v, v] for v in seen]


IMAGE_MAGIC = (
    (b'\x89PNG\r\n\x1a\n', 'image/png'),
    (b'\xff\xd8\xff', 'image/jpeg'),
    (b'GIF87a', 'image/gif'),
    (b'GIF89a', 'image/gif'),
)


def sniff_image(data):
    """MIME type from magic bytes for png, jpeg, gif, webp and avif; None for anything else."""
    for magic, mime in IMAGE_MAGIC:
        if data.startswith(magic):
            return mime
    if data[:4] == b'RIFF' and data[8:12] == b'WEBP':
        return 'image/webp'
    if data[4:8] == b'ftyp' and data[8:12] in (b'avif', b'avis'):
        return 'image/avif'
    return None


def safe_image(root, rel):
    """Return (bytes, mime) for an image file inside root/assets, else None.

    Paths are resolved (symlinks followed) and must stay inside the project's assets folder;
    the content must be an image by magic bytes, whatever the extension says.
    """
    if not isinstance(rel, str) or not rel:
        return None
    assets = (root / 'assets').resolve()
    try:
        path = (root / rel).resolve()
        if not path.is_relative_to(assets) or not path.is_file():
            return None
        data = path.read_bytes()
    except (OSError, ValueError):
        return None
    mime = sniff_image(data)
    return (data, mime) if mime else None


def attach_images(root, items, manifest):
    by_id = {a['id']: a for a in manifest}
    for item in items:
        a = dict(by_id.get(item['id'], {}))
        found = safe_image(root, f"assets/previews/{item['id']}.webp") or safe_image(root, a.get('local_path'))
        src = 'data:' + found[1] + ';base64,' + base64.b64encode(found[0]).decode() if found else None
        a['src'] = src or a.get('image_url')
        item['image'] = {k: a.get(k) for k in ['src', 'source_url', 'type', 'caption', 'credit']}
        item['image']['shortCredit'] = a.get('short_credit')


def dek_html(text, tokens):
    """Blank-line separated paragraphs become separate <p> elements."""
    paragraphs = [p.strip() for p in re.split(r'\n\s*\n', text) if p.strip()]
    return ''.join(f'<p>{inline_md(fill(p, tokens))}</p>' for p in paragraphs)


def build(project_dir, output_html, template=None):
    """Render PROJECT_DIR (catalogue.json, items.json, snapshot.json, ...) to one HTML file."""
    root = Path(project_dir).expanduser().resolve()
    output = Path(output_html).expanduser().resolve()
    need(output.suffix.lower() in {'.html', '.htm'}, 'output must name an .html or .htm file')
    template_path = Path(template) if template else (root / 'template.html' if (root / 'template.html').exists() else TEMPLATE)

    schema = read_json(root / 'catalogue.json')
    items = read_json(first_existing(root, 'items.json', 'calls.json'))
    meta = read_json(first_existing(root, 'items-meta.json', 'catalog-meta.json'), {})
    snapshot = read_json(root / 'snapshot.json')
    need(isinstance(snapshot, dict) and ledger.iso_date(snapshot.get('date')),
         'snapshot date must be a valid YYYY-MM-DD')
    profile = read_json(root / 'profile.json', {})
    manifest_path = root / 'assets' / 'manifest.json'
    manifest = read_json(manifest_path, [])

    ids = [i['id'] for i in items]
    need(len(set(ids)) == len(ids), 'Duplicate item id')
    if meta:
        need(set(meta) == set(ids), 'items-meta.json ids must match items.json ids')
    language = schema.get('language', 'en')
    locale = schema.get('locale') or ('en-GB' if language == 'en' else language)
    date_block = dict(schema['date']) if 'date' in schema else None
    if date_block:
        date_block.setdefault('kind', 'deadline')
        need(date_block['kind'] in DATE_KINDS, f'date.kind must be one of {sorted(DATE_KINDS)}')
    strings = {**DEFAULT_STRINGS, **DATE_STRINGS[date_block['kind'] if date_block else 'other'], **schema.get('strings', {})}
    if date_block:
        date_block.setdefault('label', strings['dateLabel'])
    measures = normalise_measures(schema, strings)
    verification = normalise_verification(schema, strings)

    for item in items:
        item.update(meta.get(item['id'], {}))
        if date_block:
            value = item.get(date_block['field'])
            need(value in (None, '') or ledger.iso_date(value), f'{item["id"]}: date must be YYYY-MM-DD, got {value!r}')
        for m in measures:
            value = item.get(m['field'])
            need(value is None or (isinstance(value, (int, float)) and not isinstance(value, bool)),
                 f'{item["id"]}: {m["field"]} must be a number or null, got {value!r}')
        if verification:
            checked = item.get(verification['checked'])
            need(checked in (None, '') or ledger.iso_date(checked),
                 f'{item["id"]}: checked date must be YYYY-MM-DD')

    taken = {m['key'] for m in measures} | {m['zeroKey'] for m in measures if m.get('zeroFilter')} | {s['key'] for s in schema.get('sorts', [])}
    for facet in schema.get('facets', []):
        need(facet['key'] not in taken, f'Facet key "{facet["key"]}" clashes with a measure or sort key')
    resolve_facets(schema, items)
    images = schema.get('images', manifest_path.exists())
    if images:
        attach_images(root, items, manifest)

    snapshot_long = long_date(snapshot['date'], locale)
    tokens = {'snapshot': snapshot.get('label', snapshot_long)}
    for key, value in snapshot.items():
        if isinstance(value, str) and ISO.fullmatch(value):
            tokens[key] = long_date(value, locale)
    if 'minimumDeadline' in tokens:
        tokens.setdefault('minDeadline', tokens['minimumDeadline'])

    criteria = profile.get('criteria', [])
    criteria_block = ''
    if criteria:
        label = html.escape(strings['criteria'])
        spans = ''.join('<span>' + inline_md(fill(line, tokens)) + '</span>' for line in criteria)
        criteria_block = f'<details class="selection-criteria"><summary>{label}</summary><section class="criteria" aria-label="{label}">{spans}</section></details>'

    title = schema.get('title', {})
    title_html = html.escape(title.get('lead', '')) + (f' <em>{html.escape(title["accent"])}</em>' if title.get('accent') else '')
    description = ' '.join(filter(None, [schema.get('description', ''), fill(strings['snapshot'], {'date': tokens['snapshot']})]))
    page_title = schema.get('pageTitle') or ' '.join(filter(None, [title.get('lead'), title.get('accent')])) or 'Research catalogue'

    page_schema = {
        **{k: v for k, v in schema.items() if k not in {'strings', 'dek', 'description', 'title', 'pageTitle', 'cost', 'date', 'measures', 'verification'}},
        'date': date_block,
        'measures': measures,
        'verification': verification,
        'fields': {**DEFAULT_FIELDS, **schema.get('fields', {})},
        'noun': schema.get('noun', {'one': 'entry', 'many': 'entries'}),
        'storageKey': schema.get('storageKey', 'research-catalogue'),
        'locale': locale,
        'images': images,
        'strings': strings,
        'snapshot': {'date': snapshot['date'], 'label': tokens['snapshot']},
    }

    def script_json(value):
        return json.dumps(value, ensure_ascii=False, separators=(',', ':')).replace('</', '<\\/')

    replacements = {
        '__LANG__': html.escape(language),
        '__PAGE_TITLE__': html.escape(page_title),
        '__DESCRIPTION__': html.escape(description),
        '__TITLE_HTML__': title_html,
        '__DEK__': dek_html(schema.get('dek', ''), tokens),
        '__CRITERIA_BLOCK__': criteria_block,
        '__RESEARCHED_NOTE__': html.escape(fill(strings['researched'], {'date': snapshot_long})),
        '__SCHEMA__': script_json(page_schema),
        '__ITEM_DATA__': script_json(items),
    }
    unresolved = set()

    def substitute(m):  # one pass: substituted text is never scanned again, so user copy cannot inject placeholders
        token = m.group(0)
        if m.group(1):
            if m.group(1) in strings:
                return html.escape(strings[m.group(1)])
        elif token in replacements:
            return replacements[token]
        unresolved.add(token)
        return token

    page = re.sub(r'\{\{s:(\w+)\}\}|__[A-Z]+(?:_[A-Z]+)*__', substitute, template_path.read_text(encoding='utf-8'))
    need(not unresolved, f'Unresolved placeholders: {sorted(unresolved)}')

    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(page, encoding='utf-8')
    return {'output': str(output), 'items': len(items), 'html_bytes': len(page.encode())}


def write_json(path, value):
    Path(path).write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


def slug(text):
    return re.sub(r'[^a-z0-9]+', '-', text.lower()).strip('-')[:60] or 'shortlist'


def shortlist_project(sl):
    """Project a Shortlist into (catalogue, items, snapshot) dicts. Nothing here knows the domain."""
    data = sl.data
    noun = data.get('noun') or {'one': 'item', 'many': 'items'}
    measures = []
    for key, rule in sl.criteria.items():
        if rule.get('unit') == 'boolean':
            continue
        unit = rule.get('unit')
        measures.append({'key': f'm_{key}', 'field': f'm_{key}', 'label': rule['title'] + (f' ({unit})' if unit else ''),
                         'better': 'high' if 'min' in rule and 'max' not in rule else 'low', 'format': 'number',
                         'display': f'd_{key}'})
    items = []
    for s in sl.standings:
        reasons = [f"{sl.criteria[k]['title']}: {shortlist.show(s.values[k], sl.criteria[k])}, needs {shortlist.limit_text(sl.criteria[k])}" for k in s.failed]
        reasons += [f"Not verified: {sl.criteria[k]['title']}" for k in s.unknown]
        observed = ' · '.join(f"{rule['title']}: {shortlist.show(None if k in s.unknown else s.values.get(k), rule)}" for k, rule in sl.criteria.items())
        links, first = [], None
        for sid in sl.source_ids(s):
            url = sl.sources[sid]['url']
            problem = check_url(url, https_only=True)
            need(problem is None, f'{sid}: {problem}')
            first = first or url
            links.append(f'[{sid}]({url})')
        item = {'id': s.candidate['id'], 'name': s.candidate['name'], 'status': s.status, 'checked': data['date'],
                'url': first, 'sourceLinks': ' · '.join(links), 'reason': '; '.join(reasons) or 'All documented thresholds met.',
                'observed': observed, 'note': s.candidate.get('note', '')}
        for key, rule in sl.criteria.items():
            if rule.get('unit') != 'boolean':
                value = None if key in s.unknown else s.values.get(key)
                item[f'm_{key}'] = value  # numeric, for sorting
                item[f'd_{key}'] = None if value is None else shortlist.fmt(value)  # exact text, never re-rounded
        items.append(item)
    rows = [{'label': 'Eligibility', 'field': 'reason'}, {'label': 'Observed', 'field': 'observed'}, {'label': 'Note', 'field': 'note'}]
    catalogue = {
        'language': 'en', 'pageTitle': data['title'], 'title': {'lead': data['title']},
        'dek': f"**The question:** {data['question']}\n\n**Scope:** {data['scope']}\n\n**Next step:** {data['decision']}",
        'noun': noun, 'storageKey': f"{slug(data['title'])}-{data['date'].replace('-', '')}",
        'fields': {'sources': 'sourceLinks'}, 'images': False,
        'verification': {'values': [['eligible', 'Eligible', 'ok'], ['excluded', 'Excluded', 'alert'], ['pending', 'Pending', 'warn']]},
        'measures': measures, 'card': rows[:1] + rows[2:],
        'table': [{'label': 'Eligibility', 'show': [{'field': 'reason'}]}],
        'detail': {'fields': rows},
    }
    return catalogue, items, {'date': data['date'], 'label': data['date']}


def build_shortlist(shortlist_path, outdir):
    sl = shortlist.load(shortlist_path)
    out = Path(outdir)
    project = out / 'catalogue'
    project.mkdir(parents=True, exist_ok=True)
    catalogue, items, snap = shortlist_project(sl)
    write_json(project / 'catalogue.json', catalogue)
    write_json(project / 'items.json', items)
    write_json(project / 'snapshot.json', snap)
    return build(project, out / 'catalogue.html')


def project_ledger(book, editorial):
    """Ledger claims as catalogue items, in editorial order. Validates the ledger first."""
    ledger.validate(book)
    sources, claims = ledger.index(book)
    need(isinstance(editorial, dict), 'editorial must be an object')
    order = editorial.get('order', list(claims))
    copy = editorial.get('copy', {})
    need(isinstance(order, list) and isinstance(copy, dict) and len(order) == len(claims) and set(order) == claims.keys()
         and not copy.keys() - claims.keys(),
         'Editorial order must include each claim once; copy must reference existing IDs.')
    ids = {key: re.sub(r'[^a-z0-9_]+', '_', key.lower()) for key in claims}
    need(len(set(ids.values())) == len(ids), 'Catalogue ID collision.')
    rows = []
    for rank, key in enumerate(order):
        claim = claims[key]
        evidence = claim['evidence']
        refs = {row['source_id']: sources[row['source_id']] for row in evidence}
        # Only links with retained, reviewed evidence appear as citations.
        linked = {sid: s['url'] for sid, s in refs.items() if check_url(s['url'], https_only=True) is None}
        locators = ' · '.join(
            f"{e['source_id']} ({refs[e['source_id']]['checked_on']}; {refs[e['source_id']]['route']})"
            f"{' ' + e['position'] if e.get('position') else ''}: {e['locator']} → {e.get('excerpt') or e['value']}"
            for e in evidence)
        text = copy.get(key, {})
        rows.append({
            'id': ids[key], 'claimId': key, 'order': rank,
            'name': claim['statement'], 'short': text.get('short', claim['statement']),
            'status': claim['status'], 'checked': max((s['checked_on'] for s in refs.values()), default=None),
            'note': text.get('note') or claim.get('note') or 'See the evidence in the detail view.',
            'url': next(iter(linked.values()), None),
            'sources': ' · '.join(f'[{sid}]({url})' for sid, url in linked.items()),
            'locators': locators or 'No supporting evidence was verified for this claim.',
        })
    return rows


def build_ledger(ledger_path, editorial_path, project_dir, output_html):
    items = project_ledger(shortlist.read_json(ledger_path), shortlist.read_json(editorial_path))
    project = Path(project_dir)
    project.mkdir(parents=True, exist_ok=True)
    write_json(project / 'items.json', items)
    return build(project, output_html)


def register(sub):
    cat = sub.add_parser('catalogue', help='build standalone catalogue pages')
    kinds = cat.add_subparsers(dest='catalogue_cmd', required=True)
    s = kinds.add_parser('shortlist', help='catalogue project and HTML from a shortlist')
    s.add_argument('shortlist', type=Path)
    s.add_argument('outdir', type=Path)
    s.set_defaults(fn=lambda a: print(json.dumps(build_shortlist(a.shortlist, a.outdir))))
    l = kinds.add_parser('ledger', help='evidence-review catalogue from a ledger and editorial order')
    l.add_argument('ledger', type=Path)
    l.add_argument('editorial', type=Path)
    l.add_argument('project_dir', type=Path)
    l.add_argument('output_html', type=Path)
    l.set_defaults(fn=lambda a: print(json.dumps(build_ledger(a.ledger, a.editorial, a.project_dir, a.output_html))))


# --- research-run review page ------------------------------------------------------

RUN_STATUSES = [  # value, label, tone; listed worst first, which is also the severity order
    ['quote-elsewhere', 'Quote in another section', 'alert'],
    ['quote-missing', 'Quote not found', 'alert'],
    ['unreachable', 'Page not retrieved', 'alert'],
    ['quote-weak', 'Quote too short to tell', 'warn'],
    ['not-checked', 'Not fetched yet', 'warn'],
    ['no-quote', 'No quote to check', ''],
    ['quote-located', 'Quote found', 'ok'],
]
SEVERITY = {value: rank for rank, (value, _, _) in enumerate(RUN_STATUSES)}
STATUS_MEANING = {
    'quote-elsewhere': 'The excerpt occurs outside the cited section in this snapshot. Review the section and edition.',
    'quote-missing': 'The quoted words were not found on the fetched page. Recheck against the full page before calling it invented.',
    'unreachable': 'The cited page could not be retrieved, so nothing about it was checked.',
    'quote-weak': 'The quotation was found but is too short to tell pages apart.',
    'not-checked': 'The cited page has not been fetched yet. Run ar run fetch, then ar run locate.',
    'no-quote': 'The report cites this page without quoting it. Only a judgment against the page can check the claim.',
    'quote-located': 'The quoted words are on the cited page. That proves the words exist, not that the page supports the claim.',
}


def run_project(run):
    """A research run's citation occurrences as catalogue items, failures first. Nothing is fetched or judged here."""
    from . import runs  # runs imports nothing from catalogue; keep the dependency one way at import time
    run = Path(run)
    cpath, opath = runs.run_files(str(run))
    cits = {c['ID']: c for c in runs.parse_table(runs.read(cpath), 'citations', runs.CIT_COLS)}
    occs = runs.parse_table(runs.read(opath), 'claims', runs.CLM_COLS)
    warnings = runs.source_warnings(run.resolve(), cits, occs)
    meta = runs.read(str(run / 'run.md'))
    title = runs.front(meta, 'title') or run.name
    items = []
    for o in occs:
        cit = cits.get(o['Cites'], {})
        check = o['Quote check'] or 'no-quote'
        if check in ('not-checked', 'no-quote') and cit.get('Status') == 'retrieval-failed':
            check = 'unreachable'
        url = cit.get('URL', '')
        safe = url if url and check_url(url, https_only=True) is None else None
        advisory = ("Catalogue page. Check the full text for this passage."
                    if o['ID'] in warnings else "")
        if warnings.get(o['ID'], {}).get("source_type") == "chapter-index":
            advisory = "Chapter index. Check the linked chapter for this passage."
        number = int(re.sub(r'\D', '', o['ID']) or 0)
        items.append({
            'id': o['ID'].lower(), 'name': o['Claim'], 'status': check, 'severity': -1 if advisory else SEVERITY.get(check, len(SEVERITY)),
            'position': number, 'checked': (cit.get('Retrieved') or '')[:10] or None, 'url': safe,
            'sourceLinks': f"[{o['Cites']}]({safe})" if safe else f"{o['Cites']} {url}".strip(),
            'domain': cit.get('Domain') or 'unknown', 'quote': o['Quote'] or '—',
            'evidence': (f"“{o['Quote']}” · {cit.get('Domain') or 'unknown source'}" if o['Quote']
                         else cit.get('Domain') or 'unknown source'),
            'meaning': STATUS_MEANING.get(check, ''), 'adequacy': advisory, 'verdict': o['Verdict'] or 'unjudged',
            'judgedBy': o['Judged by'] or '—', 'note': o['Note'] or '', 'line': o['Line'],
        })
    count = {value: sum(1 for i in items if i['status'] == value) for value, _, _ in RUN_STATUSES}
    plural = lambda n, one, many: f"{n} {one if n == 1 else many}"
    tally = ' · '.join(filter(None, [
        warnings and plural(len(warnings), 'catalogue citation', 'catalogue citations'),
        plural(count['quote-elsewhere'], 'quote in another section', 'quotes in other sections'),
        plural(count['quote-missing'], 'quote not found', 'quotes not found'),
        count['unreachable'] and plural(count['unreachable'], 'page not retrieved', 'pages not retrieved'),
        count['quote-weak'] and plural(count['quote-weak'], 'weak quote', 'weak quotes'),
        plural(count['quote-located'], 'quote found', 'quotes found'),
        count['not-checked'] and plural(count['not-checked'], 'quote waiting for its page', 'quotes waiting for their pages'),
        plural(count['no-quote'], 'citation with no quote', 'citations with no quote'),
    ]))
    rows = [{'label': 'Source review', 'field': 'adequacy'}, {'label': 'Quote', 'field': 'quote'}, {'label': 'What this means', 'field': 'meaning'},
            {'label': 'Verdict', 'field': 'verdict'}, {'label': 'Judged by', 'field': 'judgedBy'},
            {'label': 'Report line', 'field': 'line'}, {'label': 'Note', 'field': 'note'}]
    catalogue = {
        'language': 'en', 'pageTitle': f'Run review: {title}', 'title': {'lead': 'Run review', 'accent': run.name},
        'dek': (f"**Checked so far:** {tally}.\n\n"
                "**What a check proves:** a found quote means the words are on the cited page, not that the page "
                "supports the claim. Agent verdicts stay unverified until a person confirms them.\n\n"
                f"**Run:** {title}. {len(items)} citation occurrences across {len(cits)} sources."),
        'noun': {'one': 'citation', 'many': 'citations'}, 'storageKey': f"run-review-{slug(run.name)}",
        'fields': {'sources': 'sourceLinks', 'url': 'titleUrl'}, 'images': False,  # titles stay text; links live in sources
        'verification': {'values': RUN_STATUSES},
        'facets': [{'key': 'verdictFacet', 'field': 'verdict', 'label': 'Verdict', 'counts': True},
                   {'key': 'domainFacet', 'field': 'domain', 'label': 'Source', 'counts': True}],
        'sorts': [{'key': 'severity', 'label': 'Failures first', 'field': 'severity', 'better': 'low'},
                  {'key': 'position', 'label': 'Report order', 'field': 'position', 'better': 'low'}],
        'defaultSort': 'severity',
        'card': [{'label': 'Evidence', 'field': 'evidence'}], 'table': [{'label': 'Quote', 'show': [{'field': 'quote'}]}, {'label': 'Source', 'show': [{'field': 'domain'}]},
                  {'label': 'Verdict', 'show': [{'field': 'verdict'}, {'field': 'judgedBy'}]}],
        'detail': {'fields': rows},
    }
    return catalogue, items, {'date': date.today().isoformat()}


def build_run(run, output_html, project_dir=None):
    out = Path(output_html)
    project = Path(project_dir) if project_dir else out.parent / (out.stem + '-project')
    project.mkdir(parents=True, exist_ok=True)
    catalogue, items, snap = run_project(run)
    write_json(project / 'catalogue.json', catalogue)
    write_json(project / 'items.json', items)
    write_json(project / 'snapshot.json', snap)
    return build(project, out)
