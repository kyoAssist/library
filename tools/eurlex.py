"""Puts EU laws into the framework format of KyoAssist (titleEN, descriptionEN, identifierId, onlyTitle, level).

Usage: python3 -I tools/eurlex.py [cache folder]      (needs only Python)

The text is the official one of the EU Publications Office (the source of EUR-Lex) and is never changed: it is only cut
into rows at the law's own chapters, articles, paragraphs and points. `check` compares every file with its source,
character by character, and nothing is written when they differ. Only these are left out: the preamble (title, recitals), the
closing formula with the signatures, and EUR-Lex's marks of amendments (such as "▼M1"). A footnote follows the text that refers to it.

instructions.json lists the rows that tell an organisation to do something. They get onlyTitle 0, all others 1.
It was made by reading the laws, not by a rule: read it again when a law changes.
"""
import csv, html, json, re, sys, urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

# CELEX number: 0… is the consolidated version of that date (the law with its amendments), 3… the Official Journal's,
# for laws that have no consolidated version in this format.
LAWS = [
    ('Cybersecurity', 'DORA (EU) 2022-2554', '32022R2554'),
    ('Cybersecurity', 'NIS2 Directive (EU) 2022-2555', '02022L2555-20221227'),
    ('Cybersecurity', 'NIS2 Implementing Regulation (EU) 2024-2690', '32024R2690'),
    ('Cybersecurity', 'Cyber Resilience Act (EU) 2024-2847', '02024R2847-20241120'),
    ('Cybersecurity', 'Cybersecurity Act (EU) 2019-881', '02019R0881-20250204'),
    ('Cybersecurity', 'Cyber Solidarity Act (EU) 2025-38', '02025R0038-20250115'),
    ('Privacy', 'GDPR (EU) 2016-679', '02016R0679-20160504'),
    ('Privacy', 'ePrivacy Directive 2002-58-EC', '02002L0058-20091219'),
    ('Privacy', 'Law Enforcement Directive (EU) 2016-680', '02016L0680-20160504'),
    ('Privacy', 'EU Institutions Data Protection (EU) 2018-1725', '32018R1725'),
    ('Artificial intelligence', 'AI Act (EU) 2024-1689', '02024R1689-20260727'),
]
LONG = 2000  # a longer text is cut into rows at its points, so that it can be read in the outline

LABEL = re.compile(r'^[‘“]?(\(\w{1,5}\)|\d+[a-z]?(\.\d+)*\.?|[a-z]{1,4}[).]|[A-Z]\.|—|–|-|•)$')
MARKS = re.compile(r'►\w+\s?|▼\w+|◄')  # EUR-Lex's marks of amendments
NOTE = re.compile('\ue000(.*?)\ue001')


def clean(text):
    return re.sub(r'\s+', ' ', MARKS.sub('', text)).strip()


class Point:
    """A labelled point, such as (a), with what is in it: lines and further points."""
    def __init__(self, label, parts):
        self.label, self.parts = label, parts

    def text(self):
        inner = joined(self.parts)
        return f'{self.label} {inner}'.strip()


def nested(parts):
    """Inside a point or a table everything is text: a numbered paragraph is a point, a heading a line."""
    return [p if not isinstance(p, tuple) else p[2] if p[0] == 'head' else Point(p[1], nested(p[2])) for p in parts]


def joined(parts):
    return '\n'.join(p.text() if isinstance(p, Point) else p for p in parts)


BLOCK = {'p', 'div', 'table', 'tr', 'td', 'tbody', 'hr', 'br', 'col', 'ul', 'li', 'dl', 'dt', 'dd', 'thead', 'th', 'colgroup', 'figure', 'img'}
HEADS = {
    'title-division-1': 'division', 'oj-ti-section-1': 'division', 'title-division-2': 'subtitle', 'oj-ti-section-2': 'subtitle',
    'title-article-norm': 'article', 'oj-ti-art': 'article', 'stitle-article-norm': 'subtitle', 'oj-sti-art': 'subtitle',
    'title-annex-1': 'annex', 'title-annex-2': 'subtitle', 'title-gr-seq-level-1': 'group', 'oj-ti-grseq-1': 'group',
    'title-gr-seq-level-2': 'group',
}


class Law:
    def __init__(self, source):
        source = re.sub(r'<!DOCTYPE[^>]*>', '', source)
        source = re.sub(r'&(?!(amp|lt|gt|quot|apos|#\w+);)(\w+);', lambda m: html.unescape(m.group(0)), source)
        self.root = ET.fromstring(source)
        for e in self.root.iter():
            e.tag = e.tag.split('}')[-1]
        self.notes = {}
        for e in self.root.iter('p'):
            if (e.get('class') or '') in ('footnote', 'oj-note'):
                for a in e.iter('a'):
                    if a.get('id'):
                        self.notes[a.get('id')] = clean(''.join(e.itertext()))
        self.rows = []

    # -- reading -------------------------------------------------------------------------------------------------
    def inline(self, e):
        """The text of an element without blocks in it. A footnote it refers to leaves a hidden mark."""
        out = [e.text or '']
        for c in e:
            href = c.get('href') or ''
            if href.startswith('#') and href[1:] in self.notes:
                out.append(f'\ue000{href[1:]}\ue001')
            out += [self.inline(c), c.tail or '']
        return ''.join(out)

    def parts(self, e):
        """What is in an element, in order: ('head', kind, text), lines and points."""
        cls = e.get('class') or ''
        if cls in ('modref', 'arrow', 'footnote', 'oj-note') or e.tag in ('hr', 'br', 'col', 'colgroup'):
            return []
        if cls in HEADS:
            kind, text = HEADS[cls], clean(self.inline(e))
            if kind == 'annex' and not text.startswith('ANNEX'):
                kind = 'subtitle'
            return [('head', 'group2' if cls == 'title-gr-seq-level-2' else kind, text)]
        if e.tag == 'p' and cls == 'oj-doc-ti':
            text = clean(self.inline(e))
            return [('head', 'annex' if text.startswith('ANNEX') else 'subtitle', text)]
        if cls.startswith('grid-container') and len(e) == 2:
            return [Point(clean(self.inline(e[0])), nested(self.parts(e[1])))]
        if e.tag == 'div' and len(e) and (e[0].get('class') or '') == 'no-parag':
            label = clean(self.inline(e[0]))
            rest = nested([x for c in e[1:] for x in self.parts(c)])
            return [('paragraph', label, rest)]
        if e.tag == 'table':
            return self.table(e)
        out, run = [], [e.text or '']

        def flush():
            text = clean(''.join(run))
            run.clear()
            if text:
                out.append(text)
        for c in e:
            if c.tag in BLOCK or any(d.tag in BLOCK for d in c.iter()):
                flush()
                out.extend(self.parts(c))
                run.append(c.tail or '')
            else:
                wrap = ET.Element('x')
                wrap.append(c)
                tail, c.tail = c.tail, None
                run.append(self.inline(wrap))
                c.tail = tail
                run.append(tail or '')
        flush()
        return out

    def table(self, e):
        rows = [[c for c in tr if c.tag in ('td', 'th')] for body in ([e] + [b for b in e if b.tag in ('tbody', 'thead')]) for tr in body if tr.tag == 'tr']
        out = []
        for cells in rows:
            first = clean(''.join(cells[0].itertext())) if cells else ''
            if len(cells) == 2 and e.get('border') in (None, '0') and LABEL.match(first):
                out.append(Point(clean(self.inline(cells[0])), nested(self.parts(cells[1]))))
            else:  # a real table: one line per row, cells apart by a tab
                line = '\t'.join(joined(nested(self.parts(c))) for c in cells)
                if line.strip():
                    out.append(line.strip())
        return out

    # -- rows ----------------------------------------------------------------------------------------------------
    def add(self, rank, identifier, title='', text=''):
        while self.stack and self.stack[-1][0] >= rank:
            self.stack.pop()
        parent = self.stack[-1][1] if self.stack else None
        prefix = parent['level'] + '.' if parent else ''
        n = self.count[prefix] = self.count.get(prefix, 0) + 1
        row = dict(title=title, text=text, id=identifier, level=f'{prefix}{n}', kids=0, notes=[])
        if parent:
            parent['kids'] += 1
        self.stack.append((rank, row))
        self.rows.append(row)
        return row

    def fill(self, row, rank, parts):
        """Text of a row; a long one is cut into rows at its points (only when no text follows the points)."""
        points = [i for i, p in enumerate(parts) if isinstance(p, Point)]
        if len(points) > 1 and len(joined(parts)) > LONG and points == list(range(points[0], len(parts))) \
                and all(re.match(r'^\(?\w+[).]?$|^\d+(\.\d+)+\.?$', parts[i].label) for i in points):
            row['text'] = '\n'.join(filter(None, [row['text'], joined(parts[:points[0]])]))
            for i in points:
                label = parts[i].label.strip('().')
                child = self.add(rank + 1, self.sub(row['id'], label))
                child['label'] = parts[i].label
                self.fill(child, rank + 1, parts[i].parts)
        else:
            row['text'] = '\n'.join(filter(None, [row['text'], joined(parts)]))

    @staticmethod
    def sub(parent, label):
        if parent.startswith('Article'):
            return f'{parent}({label})'
        last = parent.split(', ')[-1]
        if label.startswith(last + '.'):  # 1.1.1 under 1.1
            return ', '.join(parent.split(', ')[:-1] + [label])
        return f'{parent}, {label}' if re.match(r'^(ANNEX|Annex)( \w+)?$|.*(Part|Class|Section) \w+$', parent) else f'{parent}({label})'

    def convert(self):
        body = [e for e in self.root.iter('div') if re.match(r'(enc|anx)_\w+$', e.get('id') or '')]
        self.stack, self.count = [], {}
        for section in body:
            if section.get('id').startswith('anx'):
                self.stack = []
            stream, i = self.parts(section), 0
            while i < len(stream):
                item = stream[i]
                i += 1
                if not (isinstance(item, tuple) and item[0] == 'head'):
                    raise ValueError(f'text outside a heading: {item!r:.200}')
                kind, name = item[1], item[2]
                title = []
                if kind == 'group' and re.fullmatch(r'Section \w+', name) and stream[i][:2] == ('head', 'group'):
                    title.append(stream[i][2])  # "Section 1" and its title are two headings
                    i += 1
                while i < len(stream) and isinstance(stream[i], tuple) and stream[i][1] == 'subtitle' and stream[i][0] == 'head':
                    title.append(stream[i][2])
                    i += 1
                title = ' '.join(title)
                content = []
                while i < len(stream) and not (isinstance(stream[i], tuple) and stream[i][0] == 'head'):
                    content.append(stream[i])
                    i += 1
                if kind == 'subtitle':
                    raise ValueError(f'subtitle without a heading: {name}')
                if kind == 'annex':
                    self.annex = name.replace('ANNEX', 'Annex')
                    row, rank = self.add(0, name, title), 0
                elif kind == 'division':
                    word = name.split()[0].upper()
                    rank = {'TITLE': 1, 'CHAPTER': 2, 'SECTION': 3}[word]
                    row = self.add(rank, name, title)
                elif kind == 'article':
                    row, rank = self.add(10, name, title), 10
                elif kind == 'group2':
                    group = next(row['id'] for rank, row in reversed(self.stack) if rank < 6)
                    row, rank = self.add(6, f'{group}({name.split(".")[0]})', name), 6
                else:
                    short = re.match(r'[‘“]?((?:Part|PART|Class|Section|SECTION) \w+|\d+(?:\.\d+)*)', name)
                    number = short and re.match(r'\d', short.group(1))
                    rank = 5 + (name.split()[0].strip('.').count('.') if number else 0)
                    row = self.add(rank, f'{self.annex}, {short.group(1)}' if short else self.annex, ' '.join(filter(None, [name, title])))
                    row['group'] = True
                self.content(row, max(rank, 10), content, kind)
        return self.rows

    def content(self, row, rank, content, kind):
        """Numbered paragraphs become rows; text before the first stays with the heading, text after one belongs to it."""
        groups, last = [(None, [])], 0
        for part in content:
            label = None
            if isinstance(part, tuple):  # consolidated version: the number is marked
                label, inner = part[1], part[2]
            elif kind == 'article' and isinstance(part, str):  # Official Journal: the number starts the text
                m = re.match(r'(\d+)\.\s', part)
                if m and int(m.group(1)) == last + 1:
                    label, inner = m.group(0).strip(), [part[m.end():].strip()]
            elif kind != 'article' and isinstance(part, Point) and re.match(r'^\d+(\.\d+)*\.?$', part.label):
                label, inner = part.label, part.parts
            if label is None:
                groups[-1][1].append(part)
                continue
            number = re.match(r'\d+', label)
            last = int(number.group(0)) if number else last
            groups.append((label, list(inner)))
        self.fill(row, rank, groups[0][1])
        for label, parts in groups[1:]:
            child = self.add(rank + 1, self.sub(self.annex_id(row) if kind != 'article' else row['id'], label.strip('().')))
            child['label'] = label
            self.fill(child, rank + 1, parts)

    @staticmethod
    def annex_id(row):
        return row['id'].replace('ANNEX', 'Annex')

    def table_rows(self, instructions=()):
        out = [['titleEN', 'descriptionEN', 'identifierId', 'onlyTitle', 'level']]
        for r in self.rows:
            text = f"{r.get('label', '')} {r['text']}".strip()
            notes = [self.notes[k] for k in dict.fromkeys(NOTE.findall(r['title'] + r['id'] + text))]
            title, text, identifier = (NOTE.sub('', x) for x in (r['title'], text, r['id']))
            out.append([title, '\n\n'.join([text, *notes]).strip(), identifier, '0' if identifier in instructions else '1', r['level']])
        return out


def bare(text):
    """Text without any white space, to compare it."""
    return re.sub(r'\s', '', text)


def check(law_html, rows):
    """Compares the rows with the source, read a second and simpler way: the same characters in the same order."""
    body = law_html[re.search(r'<div[^>]*id="enc_1"', law_html).start():]
    body = re.sub(r'<p[^>]*class="(?:modref|arrow|footnote|oj-note)".*?</p>', '', body, flags=re.S)
    first = re.search(r'<div[^>]*id="anx_', body)
    body = re.split(r'<hr class="oj-doc-end"|<p[^>]*>\s*ELI:', body)[0]
    closing = re.search(r'<div[^>]*id="fnp_1"', body)
    if closing:
        body = body[:closing.start()] + (body[first.start():] if first else '')
    wanted = bare(MARKS.sub('', html.unescape(re.sub(r'<[^>]+>', '', body))))
    got = []
    for title, text, identifier, _, _ in rows[1:]:
        if re.fullmatch(r'(TITLE|CHAPTER|SECTION|Section|Article|ANNEX)( \w+)?', identifier):
            got.append(identifier)
        got += [title, text.split('\n\n')[0]]
    got = bare(''.join(got))
    if got != wanted:
        at = next((i for i, (a, b) in enumerate(zip(got, wanted)) if a != b), min(len(got), len(wanted)))
        raise ValueError(f'the text differs at {at}: …{got[max(0, at - 60):at + 60]}… / source …{wanted[max(0, at - 60):at + 60]}…')
    return len(got)


def source(celex, cache):
    file = cache / f'{celex}.html' if cache else None
    if file and file.exists():
        return file.read_text('utf8')
    request = urllib.request.Request(f'https://publications.europa.eu/resource/celex/{celex}', headers={'Accept': 'application/xhtml+xml', 'Accept-Language': 'eng'})
    text = urllib.request.urlopen(request, timeout=120).read().decode('utf8')
    if file:
        file.write_text(text, 'utf8')
    return text


if __name__ == '__main__':
    cache = Path(sys.argv[1]) if len(sys.argv) > 1 else None
    root = Path(__file__).resolve().parent.parent / 'EU laws'
    instructions = json.loads(Path(__file__).with_name('instructions.json').read_text('utf8'))
    for folder, name, celex in LAWS:
        text = source(celex, cache)
        law = Law(text)
        law.convert()
        rows = law.table_rows(set(instructions[name]))
        check(text, rows)
        todo = [r[2] for r in rows if r[3] == '0']
        if sorted(todo) != sorted(instructions[name]):
            raise ValueError(f'{name}: instructions.json does not fit the rows: {set(instructions[name]) ^ set(todo)}')
        file = root / folder / f'{name}.csv'
        file.parent.mkdir(parents=True, exist_ok=True)
        with file.open('w', encoding='utf8', newline='') as f:
            csv.writer(f, lineterminator='\n').writerows(rows)
        with file.open(encoding='utf8', newline='') as f:
            size = check(text, list(csv.reader(f)))  # what was written, not what was meant
        print(f'{name}: {len(rows) - 1} rows, {len(todo)} to do, {size} characters as in the source')
