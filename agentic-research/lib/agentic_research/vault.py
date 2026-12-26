"""Open Knowledge Vault notes: init, audit, and typed notes from a shortlist or a ledger.

Adapted from the open-knowledge-vault skill's vault.py (glebis/claude-skills). Writes
Open Knowledge Format 0.3 and audits 0.2 and 0.3. Standard library only, so
frontmatter is limited to what this module writes and reads: top-level `key: value` lines, values as JSON (or bare scalars).
Nested YAML blocks are accepted but not inspected.
"""
import json
import re
from datetime import datetime
from pathlib import Path
from urllib.parse import unquote, urlsplit

from . import ledger, shortlist

VERSION = '0.3'
READS = ('0.2', '0.3')

PROFILES = {
    'meeting': ['sources', 'concepts', 'ideas', 'events', 'questions', 'actions', 'people', 'organisations', 'maps'],
    'learning': ['sources', 'domains', 'courses', 'lessons', 'concepts', 'scenarios', 'questions', 'maps'],
    'research': ['sources', 'concepts', 'claims', 'decisions', 'procedures', 'questions', 'actions', 'maps'],
    'evidence': ['claims', 'sources'],
    'shortlist': ['decisions', 'criteria', 'candidates', 'claims', 'sources'],
}
STATUSES = ('draft', 'stable', 'deprecated')


RESERVED_SLUGS = {'index'}


def slug(raw):
    """Filename-safe form of an ID: letters, digits, `_` and `-` only. Safe IDs are unchanged."""
    name = re.sub(r'[^A-Za-z0-9_-]', '-', str(raw))
    if not name.strip('-') or name.lower() in RESERVED_SLUGS:
        raise ValueError(f'ID {raw!r} cannot be used as a note filename (empty or reserved)')
    return name


class Slugs:
    """Per-folder ID -> filename stem map; raises ValueError when two IDs share a stem."""

    def __init__(self, kind):
        self.kind, self.seen, self.by_id = kind, {}, {}

    def __call__(self, raw):
        if raw in self.by_id:
            return self.by_id[raw]
        name = slug(raw)
        other = self.seen.setdefault(name.lower(), raw)
        if other != raw:
            raise ValueError(f'{self.kind} IDs {other!r} and {raw!r} map to the same filename {name!r}')
        self.by_id[raw] = name
        return name


def inside(root, path):
    """Return `path` after checking that it resolves inside `root`."""
    resolved = Path(path).resolve()
    if not resolved.is_relative_to(Path(root).resolve()):
        raise ValueError(f'refusing to write outside the vault: {path}')
    return resolved


def frontmatter(meta):
    return '\n'.join(f'{k}: {json.dumps(v, ensure_ascii=False)}' for k, v in meta.items())


def write_new(path, text):
    """Create `path` unless it exists; return whether it was written."""
    path = Path(path)
    if path.exists():
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('x', encoding='utf-8') as f:
        f.write(text)
    return True


def scalar(raw):
    raw = raw.strip()
    try:
        return json.loads(raw)
    except ValueError:
        return raw[1:-1] if len(raw) > 1 and raw[0] == raw[-1] and raw[0] in '\'"' else raw


def parse(text):
    """Return (meta or None, body). Raises ValueError on a broken frontmatter block."""
    lines = text.splitlines()
    if not lines or lines[0] != '---':
        return None, text
    end = next((i for i in range(1, len(lines)) if lines[i] == '---'), None)
    if end is None:
        raise ValueError('unclosed frontmatter')
    meta = {}
    for line in lines[1:end]:
        if not line.strip() or line[0] in ' \t-#':
            continue
        key, sep, rest = line.partition(':')
        if not sep:
            raise ValueError('frontmatter must be a mapping')
        meta[key.strip()] = scalar(rest) if rest.strip() else None
    return meta, '\n'.join(lines[end + 1:])


def instant(value):
    if not isinstance(value, str):
        raise ValueError('not a datetime')
    if ledger.iso_date(value):  # OKF 0.3: a bare date is the start of that day in UTC
        value += 'T00:00:00+00:00'
    dt = datetime.fromisoformat(value.replace('Z', '+00:00'))
    if dt.utcoffset() is None:
        raise ValueError('UTC offset required')
    return dt


def init(path, title, profile='research'):
    """Create a portable vault skeleton; existing files are never overwritten. Returns created paths."""
    if profile not in PROFILES:
        raise ValueError(f'unknown profile {profile!r}; choose from {sorted(PROFILES)}')
    root, made = Path(path), []
    for folder in PROFILES[profile]:
        if write_new(root / folder / 'index.md', f'# {folder.title()}\n\nAdd links and short descriptions as knowledge arrives.\n'):
            made.append(f'{folder}/index.md')
    body = f'# {title}\n\n' + ''.join(f'- [{f.title()}]({f}/index.md): browse {f}\n' for f in PROFILES[profile])
    if write_new(root / 'index.md', root_head(title) + body):
        made.append('index.md')
    today = datetime.now().astimezone().date().isoformat()
    if write_new(root / 'log.md', f'# Update log\n\n## {today}\n\n- **Initialization**: Created the portable {profile} structure\n'):
        made.append('log.md')
    return made


def audit(path):
    """Structural audit; returns a list of problems (empty when clean)."""
    root = Path(path).expanduser().resolve()
    if not root.is_dir():
        raise ValueError('bundle directory does not exist')
    problems = []
    for p in sorted(root.rglob('*.md')):
        rel = str(p.relative_to(root))
        if p.is_symlink():
            problems.append(f'{rel}: symlink not traversed')
            continue
        try:
            meta, body = parse(p.read_text(encoding='utf-8'))
        except (ValueError, UnicodeError) as exc:
            problems.append(f'{rel}: {exc}')
            continue
        if p.name == 'index.md':
            version = (meta or {}).get('okf_version')
            if meta is not None and p.parent != root:
                problems.append(f'{rel}: only the root index may have frontmatter')
            elif version == '0.2' and set(meta) - {'okf_version'}:
                problems.append(f'{rel}: version 0.2 allows only okf_version here')
            elif meta and version not in READS:
                problems.append(f'{rel}: okf_version should be one of {", ".join(READS)}, in quotes')
        elif p.name == 'log.md':
            if meta is not None:
                problems.append(f'{rel}: log must not have frontmatter')
            for heading in re.findall(r'^##\s+(.+)$', body, re.M):
                try:
                    datetime.strptime(heading, '%Y-%m-%d')
                except ValueError:
                    problems.append(f'{rel}: log date heading must be YYYY-MM-DD')
        elif meta is None or not isinstance(meta.get('type'), str) or not meta['type'].strip():
            problems.append(f'{rel}: non-empty string type required')
        if meta and p.name not in ('index.md', 'log.md'):
            if 'status' in meta and meta['status'] not in STATUSES:
                problems.append(f'{rel}: put workflow status in workflow_status; lifecycle is draft/stable/deprecated')
            if isinstance(meta.get('sources'), list):
                ids = []
                for source in meta['sources']:
                    if not isinstance(source, dict) or not isinstance(source.get('resource'), str) or not source['resource'].strip():
                        problems.append(f'{rel}: each source needs resource')
                    elif source.get('id'):
                        ids.append(source['id'])
                if len(ids) != len(set(ids)):
                    problems.append(f'{rel}: duplicate source IDs')
            elif 'sources' in meta and meta['sources'] is not None:
                problems.append(f'{rel}: sources should be a list')
            for event in events(meta.get('verified')):
                try:
                    if not isinstance(event, dict) or not event.get('by'):
                        raise ValueError
                    instant(event.get('at'))
                except ValueError:
                    problems.append(f'{rel}: each verified entry needs by, and at with a date')
            if 'stale_after' in meta:
                try:
                    instant(meta['stale_after'])
                except ValueError:
                    problems.append(f'{rel}: stale_after needs an offset-aware datetime')
        visible = re.sub(r'```.*?```|~~~.*?~~~', '', body, flags=re.S)
        visible = re.sub(r'`[^`]*`', '', visible)
        if '[[' in visible:
            problems.append(f'{rel}: wikilinks are an Obsidian extension; use Markdown links')
        for target in re.findall(r'(?<!!)\[[^\]\n]+\]\(([^\s)]+)\)', visible):
            target = unquote(target.strip('<>'))
            parts = urlsplit(target)
            if parts.scheme or parts.netloc or not parts.path:
                continue
            dest = (root / parts.path.lstrip('/') if parts.path.startswith('/') else p.parent / parts.path).resolve()
            if not dest.is_relative_to(root):
                problems.append(f'{rel}: link leaves bundle: {target}')
            elif not dest.exists():
                problems.append(f'{rel}: unresolved link: {target}')
    return problems


def events(value):
    """OKF accepts one mapping in place of a list of them; empty means absent."""
    return value if isinstance(value, list) else [value] if value else []


def root_head(title, **meta):
    return f"---\n{frontmatter({'okf_version': VERSION, 'title': title, **meta})}\n---\n\n"


def note(path, kind, title, body, **meta):
    fields = {'type': kind, 'title': title, 'status': 'draft', **meta}
    Path(path).write_text(f'---\n{frontmatter(fields)}\n---\n\n# {title}\n\n{body}\n', encoding='utf-8')


def write_sources(target, srcn, sources):
    for src in sources:
        sid = src['id']
        note(target('sources', srcn(sid)), 'Source', src.get('title', sid),
             f"[Source page]({src['url']})\n\nChecked on {src['checked_on']} via {src['route']}. Status: {src['status']}.",
             resource=src['url'], source_id=sid, checked_on=src['checked_on'])


def write_claims(target, clmn, srcn, claims, sources):
    for claim in claims:
        cid = claim['id']
        sids = list(dict.fromkeys(r['source_id'] for r in claim['evidence']))
        lines = []
        for row in claim['evidence']:
            what = row.get('excerpt') or row.get('value')
            pos = f" ({row['position']})" if row.get('position') else ''
            lines.append(f"- [{row['source_id']}](../sources/{srcn(row['source_id'])}.md){pos} · {row['locator']}: {what}")
            if row.get('reviewed_by'):
                lines.append(f"  - Reviewed by {row['reviewed_by']}")
            if row.get('note'):
                lines.append("  - " + "\n    ".join(row['note'].splitlines()))
        extra = {'reviewed_by': claim['reviewed_by']} if 'reviewed_by' in claim else {}
        # `verified` needs a time. A review without one stays in reviewed_by, and a review of
        # single evidence rows is not a review of the claim. `generated` is left out because
        # the ledger does not record when a claim was last changed.
        if 'reviewed_at' in claim:
            extra['verified'] = [{'by': claim['reviewed_by'], 'at': claim['reviewed_at']}]
        reviewed = f"Reviewed by {claim['reviewed_by']}." if 'reviewed_by' in claim else 'No reviewer recorded.'
        if 'reviewed_by' not in claim and any(r.get('reviewed_by') for r in claim['evidence']):
            reviewed = 'See individual evidence reviews below.'
        body = (f"**{claim['status'].title()}.** {claim['statement']}\n\n{reviewed}"
                + (f"\n\nNote: {claim['note']}" if claim.get('note') else '')
                + ("\n\n## Evidence\n\n" + "\n".join(lines) if lines else ''))
        note(target('claims', clmn(cid)), 'Claim', claim['statement'], body, claim_id=cid, claim_status=claim['status'],
             statement=claim['statement'],
             sources=[{'id': s, 'resource': f'../sources/{srcn(s)}.md', 'title': sources[s].get('title', s)} for s in sids],
             **extra)


def write_indexes(root, head, sections):
    for folder, label, rows in sections:
        links = '\n'.join(f'- [{title}]({name})' for name, title in rows)
        inside(root, root / folder / 'index.md').write_text(f'# {label}\n\n{links}\n', encoding='utf-8')
    (root / 'index.md').write_text(
        head + ''.join(f'- [{label}]({folder}/index.md)\n' for folder, label, _ in sections), encoding='utf-8')
    problems = audit(root)
    if problems:
        raise ValueError('vault audit failed: ' + '; '.join(problems))


def write_ledger(ledger_path, outdir):
    """Write a typed-note vault for a ledger into a new directory; audit it and raise on problems."""
    book = shortlist.read_json(ledger_path)
    ledger.validate(book)
    sources, claims = ledger.index(book)
    root = Path(outdir)
    if root.exists():
        raise ValueError(f'{root} already exists; choose a new directory')
    srcn, clmn = Slugs('source'), Slugs('claim')
    # Resolve every filename before writing anything, so a bad ID leaves no partial vault.
    for sid in sources:
        srcn(sid)
    for cid in claims:
        clmn(cid)

    def target(folder, name):
        return inside(root, root / folder / f'{name}.md')

    question = book['question']
    init(root, question, 'evidence')
    write_sources(target, srcn, sources.values())
    write_claims(target, clmn, srcn, claims.values(), sources)
    basis = ''.join(f"- [{claims[c]['statement']}](claims/{clmn(c)}.md)\n" for c in book['decision_claim_ids'])
    head = root_head(question) + f'# {question}\n\n' + (f'## The answer rests on\n\n{basis}\n' if basis else '') + '## Contents\n\n'
    write_indexes(root, head, (
        ('claims', 'Claims', [(f'{clmn(c)}.md', claims[c]['statement']) for c in claims]),
        ('sources', 'Sources', [(f'{srcn(x)}.md', sources[x].get('title', x)) for x in sources]),
    ))
    return {'vault': str(root), 'notes': sum(1 for _ in root.rglob('*.md')), 'claims': len(claims), 'sources': len(sources)}


def write_shortlist(shortlist_path, outdir):
    """Write a typed-note vault for a shortlist into a new directory; audit it and raise on problems."""
    sl = shortlist.load(shortlist_path)
    root = Path(outdir)
    if root.exists():
        raise ValueError(f'{root} already exists; choose a new directory')
    data = sl.data
    names = {kind: Slugs(kind) for kind in ('criterion', 'source', 'claim', 'candidate')}

    def target(folder, name):
        return inside(root, root / folder / f'{name}.md')

    # Resolve every filename before writing anything, so a bad ID leaves no partial vault.
    for k in sl.criteria:
        names['criterion'](k)
    cited = list(dict.fromkeys(c for s in sl.standings for c in s.claim_ids))
    used = list(dict.fromkeys(sid for s in sl.standings for sid in sl.source_ids(s)))
    for sid in used:
        names['source'](sid)
    for cid in cited:
        names['claim'](cid)
    for s in sl.standings:
        names['candidate'](s.candidate['id'])
        for sid in sl.source_ids(s):
            names['source'](sid)
        for cid in s.claim_ids:
            names['claim'](cid)
    for claim in (sl.claims[c] for c in cited):
        for row in claim['evidence']:
            names['source'](row['source_id'])
    crit, srcn, clmn, cann = (names[k] for k in ('criterion', 'source', 'claim', 'candidate'))
    init(root, data['title'], 'shortlist')

    for key, rule in sl.criteria.items():
        bounds = {k: rule[k] for k in ('min', 'max') if k in rule}
        note(target('criteria', crit(key)), 'Criterion', rule['title'],
             f"Requirement: {shortlist.limit_text(rule)}. Limits are inclusive; unverified values stay pending.",
             criterion_id=key, unit=rule.get('unit'), **bounds)
    write_sources(target, srcn, [sl.sources[sid] for sid in used])
    write_claims(target, clmn, srcn, [sl.claims[cid] for cid in cited], sl.sources)
    summary = []
    for s in sl.standings:
        cand = s.candidate
        reasons = [f"fails {sl.criteria[k]['title']} ({shortlist.limit_text(sl.criteria[k])})" for k in s.failed]
        reasons += [f"not verified: {sl.criteria[k]['title']}" for k in s.unknown]
        why = '; '.join(reasons) or 'All documented thresholds met.'
        rows = []
        for k, rule in sl.criteria.items():
            value = shortlist.show(None if k in s.unknown else s.values.get(k), rule)
            obs = cand.get('observations', {}).get(k, {})
            cite = f" · claim [{obs['claim']}](../claims/{clmn(obs['claim'])}.md)" if obs.get('claim') else ''
            rows.append(f"- [{rule['title']}](../criteria/{crit(k)}.md): {value}{cite}")
        body = (f"**{s.status.title()}.** {why}\n\n" + '\n'.join(rows)
                + (f"\n\n{cand['note']}" if cand.get('note') else '') + "\n\n[Back to the decision](../decisions/shortlist.md)")
        sids = sl.source_ids(s)
        note(target('candidates', cann(cand['id'])), 'Candidate', cand['name'], body, candidate_id=cand['id'],
             standing=s.status, sources=[{'id': x, 'resource': f'../sources/{srcn(x)}.md'} for x in sids])
        summary.append(f"- [{cand['name']}](../candidates/{cann(cand['id'])}.md): **{s.status}**. {why}")
    note(target('decisions', 'shortlist'), 'Decision', data['title'],
         f"**Research question:** {data['question']}\n\n**Scope:** {data['scope']}\n\n**Proposed next step:** {data['decision']}\n\n"
         + '\n'.join(summary) + "\n\n[Back to the vault index](../index.md)", workflow_status='proposed')

    sections = (
        ('decisions', 'Decisions', [('shortlist.md', data['title'])]),
        ('criteria', 'Criteria', [(f'{crit(k)}.md', r['title']) for k, r in sl.criteria.items()]),
        ('candidates', 'Candidates', [(f"{cann(s.candidate['id'])}.md", s.candidate['name']) for s in sl.standings]),
        ('claims', 'Claims', [(f'{clmn(c)}.md', sl.claims[c]['statement']) for c in cited]),
        ('sources', 'Sources', [(f'{srcn(x)}.md', sl.sources[x].get('title', x)) for x in used]),
    )
    write_indexes(root, root_head(data['title'], description=data['question']) + f"# {data['title']}\n\n", sections)
    return {'vault': str(root), 'notes': sum(1 for _ in root.rglob('*.md')), 'candidates': len(sl.standings), 'claims': len(cited)}


def register(sub):
    vault = sub.add_parser('vault', help='Open Knowledge Vault notes')
    cmds = vault.add_subparsers(dest='vault_cmd', required=True)

    def run_init(a):
        made = init(a.path, a.title, a.profile)
        print(json.dumps({'created': made}))

    def run_audit(a):
        problems = audit(a.path)
        print(json.dumps({'documents': sum(1 for _ in Path(a.path).rglob('*.md')), 'problems': problems}, indent=2))
        if problems:
            raise ValueError(f'{len(problems)} problem(s) found')

    i = cmds.add_parser('init', help='create an empty vault')
    i.add_argument('path', type=Path)
    i.add_argument('--title', required=True)
    i.add_argument('--profile', choices=sorted(PROFILES), default='research')
    i.set_defaults(fn=run_init)
    a = cmds.add_parser('audit', help='check structure and links')
    a.add_argument('path', type=Path)
    a.set_defaults(fn=run_audit)
    s = cmds.add_parser('shortlist', help='write a typed-note vault from a shortlist (new directory only)')
    s.add_argument('shortlist', type=Path)
    s.add_argument('outdir', type=Path)
    s.set_defaults(fn=lambda a: print(json.dumps(write_shortlist(a.shortlist, a.outdir))))
    e = cmds.add_parser('ledger', help='write a typed-note vault from an evidence ledger (new directory only)')
    e.add_argument('ledger', type=Path)
    e.add_argument('outdir', type=Path)
    e.set_defaults(fn=lambda a: print(json.dumps(write_ledger(a.ledger, a.outdir))))
