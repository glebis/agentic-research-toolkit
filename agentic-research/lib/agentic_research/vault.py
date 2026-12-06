"""Open Knowledge Vault notes: init, audit, and a typed-note projection of a shortlist.

Adapted from the open-knowledge-vault skill's vault.py (glebis/claude-skills, OKF 0.2
basic structure). Standard library only, so frontmatter is limited to what this module
writes and reads: top-level `key: value` lines, values as JSON (or bare scalars).
Nested YAML blocks are accepted but not inspected.
"""
import json
import re
from datetime import datetime
from pathlib import Path
from urllib.parse import unquote, urlsplit

from . import shortlist

PROFILES = {
    'meeting': ['sources', 'concepts', 'ideas', 'events', 'questions', 'actions', 'people', 'organisations', 'maps'],
    'learning': ['sources', 'domains', 'courses', 'lessons', 'concepts', 'scenarios', 'questions', 'maps'],
    'research': ['sources', 'concepts', 'claims', 'decisions', 'procedures', 'questions', 'actions', 'maps'],
    'shortlist': ['decisions', 'criteria', 'candidates', 'claims', 'sources'],
}
STATUSES = ('draft', 'stable', 'deprecated')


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
    if write_new(root / 'index.md', f'---\nokf_version: "0.2"\n---\n\n{body}'):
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
            if meta is not None and (p.parent != root or set(meta) - {'okf_version'}):
                problems.append(f'{rel}: only root index may declare okf_version frontmatter')
            if meta and meta.get('okf_version') != '0.2':
                problems.append(f'{rel}: target version is not 0.2')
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


def note(path, kind, title, body, **meta):
    fields = {'type': kind, 'title': title, 'status': 'draft', **meta}
    Path(path).write_text(f'---\n{frontmatter(fields)}\n---\n\n# {title}\n\n{body}\n', encoding='utf-8')


def write_shortlist(shortlist_path, outdir):
    """Write a typed-note vault for a shortlist into a new directory; audit it and raise on problems."""
    sl = shortlist.load(shortlist_path)
    root = Path(outdir)
    if root.exists():
        raise ValueError(f'{root} already exists; choose a new directory')
    data = sl.data
    init(root, data['title'], 'shortlist')
    cited = list(dict.fromkeys(c for s in sl.standings for c in s.claim_ids))
    used = list(dict.fromkeys(sid for s in sl.standings for sid in sl.source_ids(s)))

    for key, rule in sl.criteria.items():
        bounds = {k: rule[k] for k in ('min', 'max') if k in rule}
        note(root / 'criteria' / f'{key}.md', 'Criterion', rule['title'],
             f"Requirement: {shortlist.limit_text(rule)}. Limits are inclusive; unverified values stay pending.",
             criterion_id=key, unit=rule.get('unit'), **bounds)
    for sid in used:
        src = sl.sources[sid]
        note(root / 'sources' / f'{sid}.md', 'Source', src.get('title', sid),
             f"[Source page]({src['url']})\n\nChecked on {src['checked_on']} via {src['route']}. Status: {src['status']}.",
             source_id=sid, source_url=src['url'], checked_on=src['checked_on'])
    for cid in cited:
        claim = sl.claims[cid]
        sids = list(dict.fromkeys(r['source_id'] for r in claim['evidence']))
        lines = []
        for row in claim['evidence']:
            what = row.get('excerpt') or row.get('value')
            pos = f" ({row['position']})" if row.get('position') else ''
            lines.append(f"- [{row['source_id']}](../sources/{row['source_id']}.md){pos} · {row['locator']}: {what}")
        extra = {'reviewed_by': claim['reviewed_by']} if 'reviewed_by' in claim else {}
        reviewed = f"Reviewed by {claim['reviewed_by']}." if 'reviewed_by' in claim else 'No reviewer recorded.'
        body = (f"**{claim['status'].title()}.** {claim['statement']}\n\n{reviewed}"
                + (f"\n\nNote: {claim['note']}" if claim.get('note') else '')
                + "\n\n## Evidence\n\n" + "\n".join(lines))
        note(root / 'claims' / f'{cid}.md', 'Claim', claim['statement'], body, claim_id=cid, claim_status=claim['status'],
             statement=claim['statement'], sources=[{'id': s, 'resource': f'../sources/{s}.md'} for s in sids], **extra)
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
            cite = f" · claim [{obs['claim']}](../claims/{obs['claim']}.md)" if obs.get('claim') else ''
            rows.append(f"- [{rule['title']}](../criteria/{k}.md): {value}{cite}")
        body = (f"**{s.status.title()}.** {why}\n\n" + '\n'.join(rows)
                + (f"\n\n{cand['note']}" if cand.get('note') else '') + "\n\n[Back to the decision](../decisions/shortlist.md)")
        sids = sl.source_ids(s)
        note(root / 'candidates' / f"{cand['id']}.md", 'Candidate', cand['name'], body, candidate_id=cand['id'],
             standing=s.status, sources=[{'id': x, 'resource': f'../sources/{x}.md'} for x in sids])
        summary.append(f"- [{cand['name']}](../candidates/{cand['id']}.md): **{s.status}**. {why}")
    note(root / 'decisions' / 'shortlist.md', 'Decision', data['title'],
         f"**Research question:** {data['question']}\n\n**Scope:** {data['scope']}\n\n**Proposed next step:** {data['decision']}\n\n"
         + '\n'.join(summary) + "\n\n[Back to the vault index](../index.md)", workflow_status='proposed')

    sections = (
        ('decisions', 'Decisions', [('shortlist.md', data['title'])]),
        ('criteria', 'Criteria', [(f'{k}.md', r['title']) for k, r in sl.criteria.items()]),
        ('candidates', 'Candidates', [(f"{s.candidate['id']}.md", s.candidate['name']) for s in sl.standings]),
        ('claims', 'Claims', [(f'{c}.md', sl.claims[c]['statement']) for c in cited]),
        ('sources', 'Sources', [(f'{x}.md', sl.sources[x].get('title', x)) for x in used]),
    )
    for folder, label, rows in sections:
        links = '\n'.join(f'- [{title}]({name})' for name, title in rows)
        (root / folder / 'index.md').write_text(f'# {label}\n\n{links}\n', encoding='utf-8')
    (root / 'index.md').write_text(
        f"---\nokf_version: \"0.2\"\n---\n\n# {data['title']}\n\n"
        + ''.join(f'- [{label}]({folder}/index.md)\n' for folder, label, _ in sections), encoding='utf-8')
    problems = audit(root)
    if problems:
        raise ValueError('vault audit failed: ' + '; '.join(problems))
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
