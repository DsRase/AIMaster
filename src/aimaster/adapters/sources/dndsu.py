"""Bounded public DnD.su catalogue adapter for the revised edition."""
import json
import re
from dataclasses import dataclass, field
from functools import lru_cache
from html.parser import HTMLParser
from urllib.error import URLError
from urllib.parse import quote, unquote, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

from aimaster.domain.characters import ABILITIES
from aimaster.domain.errors import AIMasterError

HOST = 'next.dnd.su'
BASE = f'https://{HOST}'
PROVIDER = 'DnD.su'
SOURCE_VERSION = 'dndsu-2024'
LICENSE = 'not-asserted'
_LIMIT = 2 * 1024 * 1024
_CATEGORIES = {
    'creature': ('bestiary',), 'monster': ('bestiary',),
    'item': ('equipment', 'items'), 'equipment': ('equipment',), 'magic_item': ('items',),
    'spell': ('spells',), 'class': ('class',), 'species': ('species',), 'race': ('species',),
    'background': ('backgrounds',), 'feat': ('feats',), 'rule': ('glossary',),
}
_PATH = r'[\w.-]+(?:/[\w.-]+)*'
_VOID = {'area', 'base', 'br', 'col', 'embed', 'hr', 'img', 'input', 'link',
         'meta', 'param', 'source', 'track', 'wbr'}
_OMIT = {'script', 'style', 'svg', 'iframe', 'sup', 'noscript'}
_LABELS = {
    'Акробатика': 'acrobatics', 'Анализ': 'investigation', 'Расследование': 'investigation',
    'Атлетика': 'athletics', 'Внимательность': 'perception', 'Восприятие': 'perception',
    'Выживание': 'survival', 'Выступление': 'performance', 'Запугивание': 'intimidation',
    'История': 'history', 'Ловкость рук': 'sleight_of_hand', 'Магия': 'arcana',
    'Медицина': 'medicine', 'Обман': 'deception', 'Природа': 'nature',
    'Проницательность': 'insight', 'Религия': 'religion', 'Скрытность': 'stealth',
    'Убеждение': 'persuasion', 'Уход за животными': 'animal_handling',
}
_ABILITIES = dict(zip(('СИЛ', 'ЛОВ', 'ТЕЛ', 'ИНТ', 'МДР', 'ХАР'), ABILITIES))


def normalized(value):
    return ' '.join(value.casefold().replace('ё', 'е').split())


def safe_record(value, section):
    try:
        page = urlsplit(value)
        if page.scheme or page.netloc:
            if page.scheme != 'https' or page.netloc != HOST:
                return None
        if page.query or page.fragment:
            return None
        path = unquote(page.path).rstrip('/')
    except ValueError:
        return None
    if not re.fullmatch(rf'/{section}/{_PATH}', path, re.UNICODE):
        return None
    if any(part in ('.', '..') or 'search' in part.casefold() for part in path.split('/')):
        return None
    return path + '/'


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise AIMasterError('reference_unavailable', 'DnD.su redirects are not followed')


def _get(path):
    try:
        request = Request(BASE + quote(path, safe='/-._'), headers={
            'Accept': 'text/html', 'User-Agent': 'AIMaster/0.1 (D&D reference client)'})
        with build_opener(_NoRedirect()).open(request, timeout=4) as response:
            if response.headers.get_content_type() != 'text/html':
                raise ValueError('not HTML')
            data = response.read(_LIMIT + 1)
            if len(data) > _LIMIT:
                raise ValueError('response too large')
            return data.decode('utf-8')
    except (URLError, TimeoutError, OSError, ValueError) as exc:
        raise AIMasterError('reference_unavailable', 'DnD.su unavailable or emitted an invalid page') from exc


@dataclass
class _Node:
    tag: str
    attrs: dict = field(default_factory=dict)
    children: list = field(default_factory=list)

    def has(self, name):
        return name in self.attrs.get('class', '').split()

    def find(self, predicate):
        return next((node for node in self.walk() if predicate(node)), None)

    def walk(self):
        for x in self.children:
            if isinstance(x, _Node):
                yield x
                yield from x.walk()

    def text(self):
        if self.tag in _OMIT:
            return ''
        parts = (x if isinstance(x, str) else x.text() for x in self.children)
        return ' '.join(' '.join(parts).split())


class _Tree(HTMLParser):
    def __init__(self, html):
        super().__init__(convert_charrefs=True)
        self.root = _Node('root')
        self.stack = [self.root]
        self.feed(html)
        self.close()

    def handle_starttag(self, tag, attrs):
        node = _Node(tag, {key: value or '' for key, value in attrs})
        self.stack[-1].children.append(node)
        if tag not in _VOID:
            if len(self.stack) > 160:
                raise AIMasterError('reference_unavailable', 'DnD.su markup exceeds parse nesting limit')
            self.stack.append(node)

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag not in _VOID:
            self.stack.pop()

    def handle_endtag(self, tag):
        for index in range(len(self.stack) - 1, 0, -1):
            if self.stack[index].tag == tag:
                del self.stack[index:]
                break

    def handle_data(self, text):
        if self.stack[-1].tag not in _OMIT:
            self.stack[-1].children.append(text)


def _looks_like_link(word, title, english, path):
    candidates = (title, english, re.sub(r'^\d+-', '', path.rstrip('/').split('/')[-1]).replace('-', ' '))
    return any(normalized(s) == word for s in candidates if isinstance(s, str))


@lru_cache(maxsize=12)
def _index(section):
    html = _get(f'/{section}/')
    records = []
    indexed = re.search(r'window\.LIST\s*=\s*(\{)', html)
    if indexed:
        try:
            cards = json.JSONDecoder().raw_decode(html, indexed.start(1))[0]['cards']
            for row in cards:
                path = safe_record(row.get('link', ''), section)
                if path:
                    records.append((row.get('title', ''), row.get('title_en', ''), path))
        except (ValueError, KeyError, TypeError, AttributeError) as exc:
            raise AIMasterError('reference_unavailable', 'DnD.su category index format changed') from exc
    if not records:
        for node in _Tree(html).root.walk():
            if section == 'glossary' and node.has('glossary__entry'):
                uri = node.attrs.get('data-uri', '')
                path = safe_record('/glossary/' + uri, section)
                if path:
                    records.append((node.attrs.get('data-title', ''), uri.replace('-', ' '), path))
            elif node.tag == 'a' and section != 'glossary':
                path = safe_record(node.attrs.get('href', ''), section)
                if path:
                    title, _, en = node.text().partition(' [')
                    title = _by_class(node, 'article_title') or title
                    en = _by_class(node, 'article_title_en') or en.removesuffix(']') or node.attrs.get('title', '')
                    records.append((title, en, path))
    if not records:
        raise AIMasterError('reference_unavailable', 'DnD.su catalogue index is empty')
    return tuple(records)


def _by_class(node, cls):
    result = node.find(lambda n: n.has(cls))
    return result.text() if result else ''


def _integer(value):
    match = re.search(r'[+−-]?\d+', value)
    return int(match.group().replace('−', '-')) if match else None


def _snapshot_creature(body, result):
    abilities, saves, skills = {}, {}, {}
    for stat in (node for node in body.walk() if node.has('stat-pair-row')):
        key = _ABILITIES.get(_by_class(stat, 'title'))
        score, saving_throw = (_integer(_by_class(stat, cls)) for cls in ('value', 'save'))
        if key and score is not None and saving_throw is not None:
            abilities[key], saves[key] = score, saving_throw
    stats = {}
    gear = []
    for line in (node for node in body.walk() if node.tag == 'li'):
        if 'Снаряжение' == line.text().split(' ', 1)[0]:
            gear = [{'name': link.text(), 'source_url': BASE + path}
                    for link in line.walk() if link.tag == 'a' and link.text()
                    and (path := safe_record(link.attrs.get('href', ''), 'equipment'))]
        strong = line.find(lambda node: node.tag == 'strong')
        if strong:
            text = line.text()
            label = strong.text()
            if label in {'Хиты', 'Класс Защиты', 'Скорость', 'Опасность', 'Навыки',
                         'Языки', 'Иммунитеты', 'Сопротивления к урону', 'Чувства', 'Уязвимость к урону'}:
                stats[label] = text.removeprefix(label).strip(' :')
    for label, skill in _LABELS.items():
        match = re.search(re.escape(label) + r'\s*([+−-]\s*\d+)', stats.get('Навыки', ''), re.I)
        if match:
            skills[skill] = _integer(match.group(1).replace(' ', ''))
    attacks = []
    for paragraph in (node for node in body.walk() if node.has('article-body__monster-attack')):
        name = _by_class(paragraph, 'article-body__monster-attack__name')
        bonus = _integer(_by_class(paragraph, 'article-body__monster-attack__hitBonus'))
        text = paragraph.text()
        attack = {'name': name, 'description': text[:600], 'attack_bonus': bonus}
        damage = re.search(r'Попадание\s*:\s*(\d+)\s*\(\s*(\d+)\s*[кd]\s*(\d+)\s*([+−-]\s*\d+)?\s*\)\s*([\w-]+)\s*урона', text, re.I)
        if damage:
            attack.update(average_damage=int(damage[1]), damage=f'{damage[2]}d{damage[3]} {damage[4] or ""} {damage[5]}'.strip(),
                          damage_type=damage[5], damage_count=int(damage[2]), damage_sides=int(damage[3]),
                          damage_modifier=_integer(damage[4] or '0'))
        elif plain := re.search(r'Попадание\s*:\s*(\d+)\s*([\w-]+)\s*урона', text, re.I):
            attack.update(average_damage=int(plain[1]), damage=f'{plain[1]} {plain[2]}', damage_type=plain[2],
                          damage_count=0, damage_modifier=int(plain[1]))
        if name:
            attacks.append(attack)
    ac = _integer(_by_class(body, 'subsection-ac'))
    hp = _integer(stats.get('Хиты', ''))
    xp = re.search(r'(\d[\d\s]*)\s*опыта', stats.get('Опасность', ''), re.I)
    pb = re.search(r'БВ\s*([+−-]\s*\d+)', stats.get('Опасность', ''), re.I)
    if set(abilities) != set(ABILITIES) or not ac or not hp:
        raise AIMasterError('reference_unavailable', 'DnD.su creature has an incomplete stat block')
    hit_dice = re.search(r'\(\s*(\d+)\s*[кd]\s*(\d+)', stats.get('Хиты', ''), re.I)
    result.update(abilities=abilities, saving_throw_modifiers=saves, skill_modifiers=skills, attacks=attacks,
                  armor_class=ac, hp=hp, hit_dice=stats.get('Хиты', ''),
                  hit_die=int(hit_dice[2]) if hit_dice else None, hit_die_count=int(hit_dice[1]) if hit_dice else None,
                  xp=int(''.join(xp[1].split())) if xp else None,
                  proficiency_bonus=_integer(pb[1].replace(' ', '')) if pb else None,
                  initiative=_integer(_by_class(body, 'subsection-initiative')),
                  speed_ft=_integer(stats.get('Скорость', '')), languages=stats.get('Языки', ''),
                  equipment=gear, creature_type=_by_class(body, 'size-type-alignment'), statistics=stats)


def _extract(html, path, title, english, kind, version):
    root = _Tree(html).root
    if kind == 'rule':
        slug = path.rstrip('/').split('/')[-1]
        root = root.find(lambda node: node.has('glossary__entry') and node.attrs.get('data-uri') == slug)
        if not root:
            raise AIMasterError('reference_unavailable', 'DnD.su glossary entry was not found')
    body = root.find(lambda node: node.attrs.get('itemprop') == 'articleBody' and node.has('card__body'))
    card_title = root.find(lambda node: node.has('card-title') and node.attrs.get('itemprop') == 'name')
    if not body:
        body = root.find(lambda node: node.attrs.get('itemprop') == 'articleBody')
    if not body:
        raise AIMasterError('reference_unavailable', 'DnD.su detail layout was not recognized')
    publishers = sorted({node.attrs.get('title', '') for node in (card_title or root).walk()
                         if node.tag != 'a' and node.has('source-plaque') and node.attrs.get('title')})
    marked_old = any(re.search(r'\b(2014|2015)\b', name) for name in publishers)
    marked_new = any(re.search(r'\b20(?:24|25|26)\b', name) for name in publishers)
    if kind != 'rule' and (not marked_new or marked_old):
        raise AIMasterError('reference_version_mismatch', 'A revised DnD.su publication marker is required')
    copied_title = card_title.find(lambda node: 'data-copy' in node.attrs) if card_title else None
    heading = copied_title.attrs['data-copy'] if copied_title else card_title.text() if card_title else title
    if kind == 'rule':
        heading = root.attrs.get('data-title', title)
    if heading:
        name, _, suffix = heading.partition(' [')
        title = name
        if suffix.endswith(']') and not english:
            english = suffix[:-1]
    result = {'kind': kind, 'name': title or english, 'name_en': english, 'edition': version,
              'publication_edition': '2024', 'origin': 'community', 'source': PROVIDER,
              'source_url': BASE + path, 'license': LICENSE, 'publications': publishers}
    if not result['name']:
        raise AIMasterError('reference_unavailable', 'DnD.su detail has no title')
    # Preserve the site’s structured headings and limited text for a local
    # campaign; no HTML, comments, scripts, artwork or bulk page archives.
    headings = [node.text() for node in body.walk() if node.tag in ('h2', 'h3', 'h4')]
    result.update(headings=list(dict.fromkeys(headings))[:50], content=body.text()[:2200])
    features = []
    for node in body.walk():
        if node.tag not in ('p', 'li'):
            continue
        label = node.find(lambda n: n.has('article-body__feature-name'))
        if label:
            name = label.text()
            features.append({'name': name, 'description': node.text().removeprefix(name).lstrip('. ')[:600]})
    result['features'] = features[:50]
    fields = {}
    core_traits = {}
    for node in body.walk():
        if node.tag == 'li' and (key := node.find(lambda n: n.tag == 'strong')):
            label = key.text()
            if label.endswith(':'):
                fields.setdefault(label.rstrip(':'), node.text().removeprefix(label).strip()[:700])
        if node.has('class__core_traits__trait'):
            label = _by_class(node, 'class__core_traits__caption')
            if label:
                core_traits[label] = _by_class(node, 'class__core_traits__text')[:700]
    result.update(fields=fields, core_traits=core_traits)
    if kind in ('creature', 'monster'):
        _snapshot_creature(body, result)
    return result


def fetch(version, query, kind, accept_older=False):
    if version != 'srd-5.2.1':
        raise AIMasterError('rules_version_unavailable', 'Unsupported DnD.su reference version')
    if kind not in _CATEGORIES or not isinstance(query, str) or not query.strip() or len(query) > 200:
        raise AIMasterError('invalid_input', 'Invalid DnD.su reference kind or name')
    sections = _CATEGORIES[kind]
    if '://' in query:
        candidates = [(section, safe_record(query, section)) for section in sections]
        direct = [path for _, path in candidates if path]
        if len(direct) != 1 or not query.startswith(BASE + '/'):
            raise AIMasterError('invalid_input', 'Pass a public URL from the revised DnD.su category')
        path, title, english = direct[0], '', ''
    else:
        matches = {}
        for section in sections:
            try:
                for ru, en, candidate in _index(section):
                    if _looks_like_link(normalized(query), ru, en, candidate):
                        matches[candidate] = (ru, en)
            except AIMasterError as exc:
                if len(sections) == 1 or exc.code != 'reference_unavailable':
                    raise
        if not matches:
            raise AIMasterError('reference_unavailable', 'No exact DnD.su match in the revised catalogue')
        if len(matches) != 1:
            roots = {candidate: label for candidate, label in matches.items()
                     if candidate.count('/') == 3}
            if kind in ('class', 'species', 'race') and len(roots) == 1:
                matches = roots  # An exact base-page match takes precedence over setting variants.
            else:
                raise AIMasterError('invalid_input', 'Multiple DnD.su matches; pass the exact revised public record URL')
        path, (title, english) = next(iter(matches.items()))
    result = _extract(_get(path), path, title, english, kind, version)
    return {'version': version, 'source_version': SOURCE_VERSION, 'edition': '2024',
            'origin': 'community', 'source': PROVIDER, 'source_url': result['source_url'],
            'license': LICENSE, 'provider': PROVIDER, 'requires_edition_review': False, 'results': [result]}
