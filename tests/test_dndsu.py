import json
from unittest.mock import patch

import pytest

from aimaster.adapters.sources import dndsu, worker
from aimaster.domain.errors import AIMasterError


ABBREVIATIONS = ('СИЛ', 'ЛОВ', 'ТЕЛ', 'ИНТ', 'МДР', 'ХАР')
STAT_ROWS = ''.join(f'<div class="stat-pair-row"><div class="title">{abbr}</div>'
                    '<div class="value">10</div><div class="save">+0</div></div>' for abbr in ABBREVIATIONS)
INDEX = '<script>window.LIST = ' + json.dumps({'cards': [
    {'title': 'Тестовый скелет', 'title_en': 'Test Skeleton', 'link': '/bestiary/1-test-skeleton'},
    {'title': 'Тестовый скелет', 'title_en': 'Test Skeleton', 'link': 'https://evil.invalid/bestiary/1-test-skeleton'},
]}) + ';</script>'
STAT_BLOCK = f"""
<div class="card">
<h2 class="card-title" itemprop="name">
<span data-copy="Тестовый скелет [Test Skeleton]">Тестовый скелет</span>
<span class="source-plaque" title="Monster Manual 2024"></span>
<a class="source-plaque" title="Monster Manual 2014" href="https://5e14.dnd.su/">other edition</a>
</h2>
<div class="card__body" itemprop="articleBody">
<ul><li class="size-type-alignment">Средняя нежить</li>
<li><span class="subsection-ac"><strong>Класс Защиты</strong> 14</span><span class="subsection-initiative">Инициатива +3</span></li>
<li><strong>Хиты</strong> 13 (2к8 + 4)</li>
<li><strong>Скорость</strong> 30 футов</li>
<li>{STAT_ROWS}</li>
<li><strong>Опасность</strong> 1/4 (50 опыта; БВ +2)</li>
<li><strong>Навыки</strong> Восприятие +2</li>
<li><strong>Снаряжение</strong> <a href="/equipment/30-shortbow">Лук</a></li>
</ul>
<h3>Действия</h3>
<p class="article-body__monster-attack">
<span class="article-body__monster-attack__name">Короткий лук</span>
<span class="article-body__monster-attack__hitBonus">+5</span>
Попадание: 6 (1к6 + 3) колющего урона.
</p><p><span class="article-body__feature-name">Бдительный</span>. Проверочный текст.</p>
<script>bad()</script>
</div></div>
"""
CARD = """
<h2 class="card-title" itemprop="name">Плут [Rogue]
<span class="source-plaque" title="Player's Handbook 2024"></span></h2>
<div class="card__body" itemprop="articleBody">
<h3>Уровень 1</h3><p><span class="article-body__feature-name">Пример</span>. Описание.</p>
</div>
"""


@pytest.fixture(autouse=True)
def clear_index():
    dndsu._index.cache_clear()
    yield
    dndsu._index.cache_clear()


def test_runtime_fetches_public_catalogue_and_stat_block():
    with patch.object(dndsu, '_get', side_effect=[INDEX, STAT_BLOCK]) as get:
        result = worker.fetch('srd-5.2.1', 'Test Skeleton', 'creature')
    assert [entry.args[0] for entry in get.call_args_list] == ['/bestiary/', '/bestiary/1-test-skeleton/']
    assert result['origin'] == 'community' and result['source_version'] == 'dndsu-2024'
    assert result['provider'] == 'DnD.su' and result['license'] == 'not-asserted'
    creature = result['results'][0]
    assert creature['hp'] == 13 and creature['armor_class'] == 14 and creature['xp'] == 50
    assert creature['initiative'] == 3 and creature['speed_ft'] == 30
    assert creature['saving_throw_modifiers']['str'] == 0 and creature['skill_modifiers']['perception'] == 2
    assert len(creature['abilities']) == 6 and creature['proficiency_bonus'] == 2
    assert creature['attacks'][0]['attack_bonus'] == 5 and creature['attacks'][0]['damage_sides'] == 6
    assert creature['features'][0]['description'] == 'Проверочный текст.'
    assert 'bad()' not in creature['content']
    assert creature['publications'] == ['Monster Manual 2024']


@pytest.mark.parametrize('bad_url', [
    'https://evil.invalid/bestiary/1', 'https://5e14.dnd.su/bestiary/1',
    'https://next.dnd.su:443/bestiary/1', 'https://next.dnd.su/bestiary/%2e%2e/profile/1',
    'https://next.dnd.su/bestiary/1?search=test',
])
def test_url_allowlist_rejects_bad_urls_before_network(bad_url):
    with patch.object(dndsu, '_get') as get, pytest.raises(AIMasterError) as err:
        worker.fetch('srd-5.2.1', bad_url, 'creature')
    assert err.value.code == 'invalid_input'
    get.assert_not_called()


@pytest.mark.parametrize('markup', [CARD.replace('2024', '2014'), CARD.replace('2024', 'unknown')])
def test_legacy_or_unknown_publication_rejected_even_through_old_flag(markup):
    with patch.object(dndsu, '_get', return_value=markup), pytest.raises(AIMasterError) as err:
        worker.fetch('srd-5.2.1', 'https://next.dnd.su/class/rogue/', 'class', accept_older=True)
    assert err.value.code == 'reference_version_mismatch'


def test_natural_catalogue_links_and_selected_glossary_panel():
    with patch.object(dndsu, '_get', side_effect=['<a href="/class/rogue">Плут [Rogue]</a>', CARD]):
        assert worker.fetch('srd-5.2.1', 'Плут', 'class')['results'][0]['name_en'] == 'Rogue'
    glossary = '<h2 class="card-title" itemprop="name">Глоссарий</h2>' + ''.join(
        f'<div class="glossary__entry" data-uri="{uri}" data-title="{title}">'
        f'<div itemprop="articleBody" class="card__body">{title} правило</div></div>'
        for uri, title in [('move', 'Перемещение'), ('attack', 'Атака')])
    with patch.object(dndsu, '_get', return_value=glossary):
        record = worker.fetch('srd-5.2.1', 'Атака', 'rule')['results'][0]
    assert record['name'] == 'Атака' and record['content'] == 'Атака правило'
