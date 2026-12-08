from pathlib import Path

import pytest

from aimaster.adapters.character_html import render_character


def test_reproducible_escaped_sheet_with_unique_files():
    hero = {
        'name': '<script>alert(1)</script>', 'class': 'rogue',
        'stats': {'level': 1, 'max_hp': 9, 'armor_class': 14},
        'sheet': {
            'background': 'Criminal', 'species': 'Human', 'alignment': 'Neutral', 'xp': 0,
            'abilities': {'dex': 17}, 'hit_die': 8, 'speed_ft': 30,
            'attacks': [{'name': 'Кинжал', 'attack_bonus': 5, 'damage': '1к4 + 3', 'damage_type': 'колющий'}],
            'spells': [{'name': 'Свет', 'description': 'Разгоняет тьму', 'requires_attack': False}],
            'equipment': {'rope': {'display_name': 'Верёвка', 'description': 'Помогает при подъёме'}},
            'features': [{'name': 'Ловкость', 'description': 'Полное описание\nВторая строка'}],
            'languages': ['Common'], 'tools': ['thieves_tools'],
        },
        'balances': [{'kind': 'resource', 'name': 'hp', 'quantity': 7},
                     {'kind': 'inventory', 'name': 'rope', 'quantity': 1}],
        'derived': {'ability_modifiers': {'dex': 3}, 'proficiency_bonus': 2, 'saving_throws': {'dex': 5},
                    'skills': {'stealth': 7}, 'initiative': 3,
                    'death_saves': {'status': 'dying', 'attempts': 1, 'successes': 0, 'failures': 1}},
    }
    ru = render_character(hero)
    en = render_character(hero, 'en')
    try:
        assert ru['path'] != en['path']
        for result in (ru, en):
            path = Path(result['path'])
            assert path.parent == Path('/tmp') and path.suffix == '.html'
            assert path.read_text(encoding='utf-8') == result['html']
            assert 'alert(1)' in result['html'] and '<script>' not in result['html']
            assert '@media print' in result['html']
        fields = ('Класс, уровень', 'Предыстория', 'Раса', 'Мировоззрение', 'Опыт',
                  'Основные показатели', 'Бонус мастерства', 'Спасброски', 'Навыки',
                  'КД (класс доспеха)', 'Инициатива', 'Скорость', 'Хиты', 'Временные хиты',
                  'Кость хитов', 'Спасброски от смерти', 'Атаки и заклинания', 'Снаряжение',
                  'Умения и способности', 'Владения и языки')
        offsets = [ru['html'].index(field) for field in fields]
        assert offsets == sorted(offsets)
        for expected in ('Внимательность', 'Уход за животными', '7 / 9', '+7', '1к4 + 3 колющий',
                         'Неприменимо', 'Помогает при подъёме', 'Вторая строка', 'Броски: 1/3'):
            assert expected in ru['html']
        assert 'Animal Handling' in en['html']
    finally:
        Path(ru['path']).unlink(missing_ok=True)
        Path(en['path']).unlink(missing_ok=True)


def test_partial_sheet_and_invalid_language():
    with pytest.raises(ValueError, match='language'):
        render_character({}, 'untrusted')
    result = render_character({'name': 'Черновик', 'sheet': None, 'stats': None})
    try:
        assert 'Не записано' in result['html']
        assert 'Спасброски от смерти' in result['html']
    finally:
        Path(result['path']).unlink(missing_ok=True)
