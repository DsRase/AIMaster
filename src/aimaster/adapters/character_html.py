"""Portable, escaped D&D character sheet for local printing or attachment."""

from html import escape
from tempfile import NamedTemporaryFile


ABILITIES = {
    'str': ('Сила', 'Strength', 'сил', 'STR'),
    'dex': ('Ловкость', 'Dexterity', 'лов', 'DEX'),
    'con': ('Телосложение', 'Constitution', 'тел', 'CON'),
    'int': ('Интеллект', 'Intelligence', 'инт', 'INT'),
    'wis': ('Мудрость', 'Wisdom', 'мдр', 'WIS'),
    'cha': ('Харизма', 'Charisma', 'хар', 'CHA'),
}
SKILLS = (
    ('acrobatics', 'Акробатика', 'Acrobatics', 'dex'),
    ('investigation', 'Анализ', 'Investigation', 'int'),
    ('athletics', 'Атлетика', 'Athletics', 'str'),
    ('perception', 'Внимательность', 'Perception', 'wis'),
    ('survival', 'Выживание', 'Survival', 'wis'),
    ('performance', 'Выступление', 'Performance', 'cha'),
    ('intimidation', 'Запугивание', 'Intimidation', 'cha'),
    ('history', 'История', 'History', 'int'),
    ('sleight_of_hand', 'Ловкость рук', 'Sleight of Hand', 'dex'),
    ('arcana', 'Магия', 'Arcana', 'int'),
    ('medicine', 'Медицина', 'Medicine', 'wis'),
    ('deception', 'Обман', 'Deception', 'cha'),
    ('nature', 'Природа', 'Nature', 'int'),
    ('insight', 'Проницательность', 'Insight', 'wis'),
    ('religion', 'Религия', 'Religion', 'int'),
    ('stealth', 'Скрытность', 'Stealth', 'dex'),
    ('persuasion', 'Убеждение', 'Persuasion', 'cha'),
    ('animal_handling', 'Уход за животными', 'Animal Handling', 'wis'),
)
CLASSES_RU = dict(barbarian='Варвар', bard='Бард', cleric='Жрец', druid='Друид',
                  fighter='Воин', monk='Монах', paladin='Паладин', ranger='Следопыт',
                  rogue='Плут', sorcerer='Чародей', warlock='Колдун', wizard='Волшебник')

CSS = """
:root{color-scheme:light;--ink:#30231d;--rule:#c9ad8a;--red:#7b2933;--muted:#534538;--paper:#fffaf0}
*{box-sizing:border-box}
body{margin:0;background:#eee3d2;color:var(--ink);font:16px/1.45 system-ui,sans-serif}
main{width:min(980px,100%);margin:2rem auto;padding:clamp(1rem,4vw,2.4rem);background:var(--paper);border:1px solid var(--rule);box-shadow:0 12px 48px #29191226}
header{border-block:3px double var(--red);padding:1rem 0 1.4rem}
.eyebrow,h2,caption{color:var(--red);font-weight:760;text-transform:uppercase;letter-spacing:.065em}
.eyebrow{margin:0;font-size:.8rem}
h1,h2{font-family:Georgia,serif}
h1{font-size:clamp(2rem,7vw,3.8rem);line-height:1.04;margin:.35rem 0;overflow-wrap:anywhere}
h2{font-size:1.13rem;margin:0 0 .65rem}
section{margin-top:1.25rem}
dl{margin:0}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(125px,1fr));gap:.5rem}
.grid>div{border:1px solid var(--rule);padding:.5rem .65rem;border-radius:.32rem;background:#fffdf8}
dt{font-size:.84rem;color:var(--muted);font-weight:650}
dd{margin:0;font-size:1.02rem;font-weight:650;overflow-wrap:anywhere}
.abilities dd{font-size:1.4rem}
small{font-size:.76em;color:var(--muted)}
.rows{columns:2;column-gap:1.1rem}
.rows>div,.line{display:flex;justify-content:space-between;gap:.6rem;padding:.24rem .12rem;border-bottom:1px solid var(--rule);break-inside:avoid}
table{width:100%;border-collapse:collapse;text-align:left}
th,td{border-bottom:1px solid var(--rule);padding:.38rem .45rem;vertical-align:top;overflow-wrap:anywhere}
th[scope=col]{color:var(--red);font-size:.86rem}
ul{list-style:none;padding:0;margin:0}
li{border-bottom:1px solid var(--rule);padding:.42rem 0;break-inside:avoid}
.description{white-space:pre-wrap;overflow-wrap:anywhere;margin:.12rem 0 0}
.note{color:var(--muted);font-size:.88rem;margin:.5rem 0}
.pills{display:flex;gap:.3rem;flex-wrap:wrap}
.pill{display:inline-block;border:1px solid var(--rule);border-radius:1rem;padding:.1rem .5rem}
@media(max-width:540px){main{margin:0}.rows{columns:1}th,td{padding-inline:.25rem}}
@page{size:A4;margin:13mm}
@media print{body{background:white;font-size:10pt}main{width:100%;max-width:none;margin:0;padding:0;border:0;box-shadow:none;background:white}header{padding-top:.4rem}section{margin-top:.8rem}h2{break-after:avoid}.grid>div,tr{break-inside:avoid}thead{display:table-header-group}}
"""


def _mapping(value):
    return value if isinstance(value, dict) else {}


def _sequence(value):
    return value if isinstance(value, (tuple, list)) else ()


class _Sheet:
    def __init__(self, data, language):
        self.data = data
        self.ru = language == 'ru'
        self.stats = _mapping(data.get('stats'))
        self.sheet = _mapping(data.get('sheet'))
        self.derived = _mapping(data.get('derived'))
        self.balances = {}
        for item in _sequence(data.get('balances')):
            item = _mapping(item)
            if isinstance(item.get('name'), str) and isinstance(item.get('kind'), str):
                self.balances.setdefault(item['kind'], {})[item['name']] = item.get('quantity')
        self.missing = self.tr('Не записано', 'Not recorded')
        self.none = self.tr('Нет', 'None')
        self.na = self.tr('Неприменимо', 'Not applicable')

    def tr(self, ru, en):
        return ru if self.ru else en

    def value(self, value):
        if value is None or value == '':
            value = self.missing
        return escape(str(value), quote=True)

    def signed(self, value):
        if isinstance(value, dict):
            value = value.get('total', value.get('modifier', value.get('bonus')))
        return f'{value:+d}' if type(value) is int else self.value(value)

    def section(self, name, inner):
        return f'<section><h2>{name}</h2>{inner}</section>'

    @staticmethod
    def grid(rows, cls='grid'):
        return '<dl class="' + cls + '">' + ''.join(
            f'<div><dt>{label}</dt><dd>{value}</dd></div>' for label, value in rows
        ) + '</dl>'

    def header(self):
        heading = self.tr('Лист персонажа', 'Character sheet')
        name = self.value(self.data.get('name'))
        cls = self.data.get('class')
        if self.ru and isinstance(cls, str):
            cls = CLASSES_RU.get(cls.casefold(), cls)
        level = self.stats.get('level')
        cls_level = self.value(cls)
        if level is not None:
            cls_level += f' · {self.tr("уровень", "level")} {self.value(level)}'
        rows = [
            (self.tr('Класс, уровень', 'Class, level'), cls_level),
            (self.tr('Предыстория', 'Background'), self.value(self.sheet.get('background'))),
            (self.tr('Раса', 'Species'), self.value(self.sheet.get('species', self.sheet.get('race')))),
            (self.tr('Мировоззрение', 'Alignment'), self.value(self.sheet.get('alignment'))),
            (self.tr('Опыт', 'Experience'), self.value(self.sheet.get('xp', self.sheet.get('experience')))),
        ]
        name_label = self.tr('Имя персонажа', 'Character name')
        return (f'<header><p class="eyebrow">{heading} · AIMaster</p><p class="note">{name_label}</p>'
                f'<h1>{name}</h1>{self.grid(rows)}</header>')

    def attributes(self):
        scores = _mapping(self.sheet.get('abilities'))
        mods = _mapping(self.derived.get('ability_modifiers'))
        cards = []
        saves = _mapping(self.derived.get('saving_throws'))
        save_rows = []
        for key, names in ABILITIES.items():
            name = self.tr(*names[:2])
            score = self.value(scores.get(key))
            mod = self.signed(mods.get(key))
            cards.append((name, f'{score} <small>({mod})</small>' if key in mods else score))
            save_rows.append((name, self.signed(saves.get(key))))
        skill_mods = _mapping(self.derived.get('skills'))
        skill_rows = []
        for key, ru, en, ability in SKILLS:
            label = f'{self.tr(ru, en)} <small>({self.tr(*ABILITIES[ability][2:])})</small>'
            skill_rows.append((label, self.signed(skill_mods.get(key))))
        return (
            self.section(self.tr('Основные показатели', 'Ability scores'), self.grid(cards, 'grid abilities'))
            + self.section(self.tr('Бонус мастерства', 'Proficiency bonus'),
                           '<p class="line">' + self.signed(self.derived.get('proficiency_bonus')) + '</p>')
            + self.section(self.tr('Спасброски', 'Saving throws'), self.grid(save_rows, 'rows'))
            + self.section(self.tr('Навыки', 'Skills'), self.grid(skill_rows, 'rows'))
        )

    def combat(self):
        resources = self.balances.get('resource', {})
        hp = resources.get('hp', self.stats.get('hp'))
        maximum = self.stats.get('max_hp')
        hp_text = self.value(hp) if maximum is None else f'{self.value(hp)} / {self.value(maximum)}'
        hit_die = self.sheet.get('hit_die')
        hit_dice_left = resources.get('hit_dice')
        hit_dice_text = self.value(hit_die)
        if type(hit_die) is int:
            hit_dice_text = f'{self.tr("к", "d")}{hit_die}'
            if hit_dice_left is not None:
                hit_dice_text += f' · {self.tr("осталось", "remaining")}: {self.value(hit_dice_left)}'
        speed = self.sheet.get('speed_ft')
        metrics = [
            (self.tr('КД (класс доспеха)', 'AC (armor class)'), self.value(self.stats.get('armor_class'))),
            (self.tr('Инициатива', 'Initiative'), self.signed(self.derived.get('initiative'))),
            (self.tr('Скорость', 'Speed'), self.value(speed) if speed is None else
             f'{self.value(speed)} {self.tr("фт", "ft")}'),
            (self.tr('Хиты', 'Hit points'), hp_text),
            (self.tr('Временные хиты', 'Temporary hit points'), self.value(resources.get(
                'temporary_hp', self.stats.get('temporary_hp')))),
            (self.tr('Кость хитов', 'Hit die'), hit_dice_text),
            (self.tr('Спасброски от смерти', 'Death saving throws'), self.death_saves()),
        ]
        return self.section(self.tr('Боевые показатели', 'Combat statistics'), self.grid(metrics))

    def death_saves(self):
        value = self.derived.get('death_saves', self.data.get('death_saves'))
        if not isinstance(value, dict):
            return self.value(value)
        statuses = {
            'available': self.tr('Доступны', 'Available'), 'alive': self.tr('В сознании', 'Alive'),
            'dying': self.tr('При смерти', 'Dying'), 'dead': self.tr('Мёртв', 'Dead'),
            'stable': self.tr('Стабилен', 'Stable'), 'saved': self.tr('Спасён', 'Saved'),
            'spent': self.tr('Шанс использован', 'Second chance spent'),
        }
        status = value.get('status')
        pieces = [self.value(statuses.get(status, status))] if isinstance(status, str) else []
        entries = (
            (('attempts', 'rolls'), self.tr('Броски', 'Rolls')),
            (('successes',), self.tr('Успехи', 'Successes')),
            (('failures',), self.tr('Провалы', 'Failures')),
        )
        for keys, label in entries:
            count = next((value[k] for k in keys if k in value), None)
            if isinstance(count, list):
                count = len(count)
            if type(count) is int:
                suffix = '/3' if keys[0] == 'attempts' else ''
                pieces.append(f'{label}: {count}{suffix}')
        if value.get('used'):
            pieces.append(self.tr('Повторного шанса нет', 'No second chance'))
        return '<br>'.join(pieces) or self.missing

    def attacks(self):
        rows = []
        for kind in ('attacks', 'spells'):
            items = self.derived.get(kind, self.sheet.get(kind))
            for item in _sequence(items):
                data = _mapping(item)
                name = data.get('name') if data else item
                desc = data.get('description')
                details = f'<p class="description">{self.value(desc)}</p>' if desc else ''
                bonus = data.get('attack_bonus', data.get('to_hit'))
                damage = data.get('damage', data.get('damage_dice'))
                dtype = data.get('damage_type')
                dc = data.get('save_dc')
                non_attack = kind == 'spells' and (data.get('requires_attack') is False
                                                   or (dc is not None and bonus is None))
                bonus_text = self.na if non_attack else self.signed(bonus)
                if dc is not None:
                    bonus_text += f' <small>{self.tr("СЛ спасброска", "Save DC")} {self.value(dc)}</small>'
                damage_text = self.na if damage is None and non_attack else self.value(damage)
                if dtype:
                    damage_text += f' {self.value(dtype)}'
                rows.append(f'<tr><th scope="row">{self.value(name)}{details}</th>'
                            f'<td>{bonus_text}</td><td>{damage_text}</td></tr>')
        if not rows:
            text = self.none if any(k in self.sheet or k in self.derived for k in ('attacks','spells')) else self.missing
            return self.section(self.tr('Атаки и заклинания', 'Attacks and spells'), f'<p class="note">{text}</p>')
        captions = (self.tr('Название', 'Name'), self.tr('Бонус атаки', 'Attack bonus'),
                    self.tr('Кость и тип урона', 'Damage dice and type'))
        columns = ''.join(f'<th scope="col">{label}</th>' for label in captions)
        table = f'<table><thead><tr>{columns}</tr></thead><tbody>{"".join(rows)}</tbody></table>'
        return self.section(self.tr('Атаки и заклинания', 'Attacks and spells'), table)

    def equipment(self):
        equipped = self.sheet.get('equipment')
        if isinstance(equipped, dict):
            descriptions = equipped
        else:
            descriptions = {x['name']: x for x in _sequence(equipped)
                            if isinstance(x, dict) and isinstance(x.get('name'), str)}
        inventory = self.balances.get('inventory')
        if inventory is None:
            inventory = {name: _mapping(info).get('quantity') for name, info in descriptions.items()}
        items = []
        for name, quantity in inventory.items():
            if quantity == 0:
                continue
            info = descriptions.get(name)
            desc = info.get('description', info.get('effect')) if isinstance(info, dict) else info
            suffix = f' <small>× {self.value(quantity)}</small>' if quantity is not None else ''
            display_name = (info.get('display_name') or name) if isinstance(info, dict) else name
            items.append(f'<li><strong>{self.value(display_name)}</strong>{suffix}'
                         f'<p class="description">{self.value(desc)}</p></li>')
        unit = self.sheet.get('wealth_unit', 'gp')
        wealth = self.balances.get('resource', {}).get(unit)
        if wealth is not None:
            items.append(f'<li>{self.tr("Деньги", "Wealth")}: {self.value(wealth)} {self.value(unit)}</li>')
        empty = self.none if equipped is not None or 'inventory' in self.balances else self.missing
        content = '<ul>' + ''.join(items) + '</ul>' if items else f'<p class="note">{empty}</p>'
        return self.section(self.tr('Снаряжение', 'Equipment'), content)

    def features(self):
        features = self.sheet.get('features')
        rows = []
        for item in _sequence(features):
            data = _mapping(item)
            if data:
                desc = self.value(data.get('description', data.get('effect')))
                rows.append(f'<li><strong>{self.value(data.get("name"))}</strong><p class="description">{desc}</p></li>')
            else:
                rows.append(f'<li class="description">{self.value(item)}</li>')
        content = '<ul>' + ''.join(rows) + '</ul>' if rows else f'<p class="note">{self.none if features == [] else self.missing}</p>'
        return self.section(self.tr('Умения и способности', 'Features and abilities'), content)

    def proficiencies(self):
        groups = (
            ('armor_training', self.tr('Доспехи', 'Armor'), self.sheet.get('armor_training')),
            ('weapon_proficiencies', self.tr('Оружие', 'Weapons'), self.sheet.get('weapon_proficiencies')),
            ('tools', self.tr('Инструменты', 'Tools'), self.sheet.get('tools')),
            ('languages', self.tr('Языки', 'Languages'), self.sheet.get('languages')),
        )
        rows = []
        for _, name, value in groups:
            pills = ''.join(f'<span class="pill">{self.value(v)}</span>' for v in _sequence(value))
            rows.append((name, f'<span class="pills">{pills}</span>' if pills else
                         (self.none if value == [] else self.missing)))
        return self.section(self.tr('Владения и языки', 'Proficiencies and languages'), self.grid(rows))

    def document(self, language):
        title = f'{self.tr("Лист персонажа", "Character sheet")} · {self.value(self.data.get("name"))}'
        return ('<!doctype html>\n<html lang="' + language + '"><head><meta charset="utf-8">'
                '<meta name="viewport" content="width=device-width, initial-scale=1">'
                '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; style-src \'unsafe-inline\'">'
                f'<title>{title}</title><style>{CSS}</style></head><body><main>'
                f'{self.header()}{self.attributes()}{self.combat()}{self.attacks()}'
                f'{self.equipment()}{self.features()}{self.proficiencies()}</main></body></html>\n')


def render_character(data: dict, language: str = 'ru') -> dict:
    """Render a trusted projection, never unescaped markup; write only to a random /tmp file."""
    if language not in ('ru', 'en'):
        raise ValueError('language must be ru or en')
    html = _Sheet(data, language).document(language)
    with NamedTemporaryFile(mode='w', encoding='utf-8', dir='/tmp', prefix='aimaster-',
                            suffix='.html', delete=False) as file:
        file.write(html)
        return {'html': html, 'path': file.name}
