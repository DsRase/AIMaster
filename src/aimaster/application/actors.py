"""Canonical player/creature projections and derived D20 modifiers."""
import hashlib
import json
from pathlib import Path

from aimaster.adapters.character_html import render_character
from aimaster.domain.characters import ABILITIES, SKILLS, modifiers
from aimaster.domain.errors import AIMasterError


class Actors:
    def derived_actor(self, cid, actor):
        death = self.death_state(cid, actor['id'])
        sheet = actor.get('sheet')
        if not sheet:
            return {'death_saves': death}
        level = actor['stats']['level']
        base = {key: (sheet['abilities'][key] - 10) // 2 for key in ABILITIES}
        bonus = sheet.get('proficiency_bonus') or 2 + (level - 1) // 4
        action_stats = {}
        for kind in ('attacks', 'spells'):
            action_stats[kind] = []
            for entry in sheet.get(kind, []):
                action = entry.copy()
                ability = action.get('attack_ability')
                if ability:
                    action['attack_bonus'] = base[ability] + bonus * action.get('attack_proficient', True)
                    if action.get('damage_adds_ability'):
                        action['damage_modifier'] += base[ability]
                        count, sides, mod = action['damage_count'], action['damage_sides'], action['damage_modifier']
                        action['damage'] = (f'{count}d{sides} {mod:+d}' if mod else f'{count}d{sides}') if count else str(mod)
                action_stats[kind].append(action)
        return {'ability_modifiers': base, 'proficiency_bonus': bonus, **action_stats,
                'saving_throws': {**{key: base[key] + bonus * (key in sheet['saving_throws']) for key in ABILITIES},
                                  **sheet.get('saving_throw_modifiers', {})},
                'skills': {**{key: base[ability] + bonus * (2 if key in sheet['expertise'] else int(key in sheet['skills']))
                              for key, ability in SKILLS.items()}, **sheet.get('skill_modifiers', {})},
                'initiative': base['dex'] + sheet.get('initiative_bonus', 0), 'death_saves': death}

    def npc_read(self, cid, actor_id):
        row = self.db.execute("""SELECT s.id,s.kind,s.name,s.content,f.hp,f.temporary_hp
            FROM snapshots s JOIN foe_state f ON s.id=f.snapshot_id
            WHERE s.campaign_id=? AND s.id=? AND s.kind IN ('characters','foes')""", (cid, actor_id)).fetchone()
        if not row:
            raise AIMasterError('not_found', 'Creature not found in campaign')
        record = json.loads(row['content'])
        sheet = record.get('sheet')
        balances = [{'kind':'resource','name':'hp','quantity':row['hp']},
                    {'kind':'resource','name':'temporary_hp','quantity':row['temporary_hp']}]
        for item in (sheet or {}).get('equipment', []):
            balances.append({'kind':'inventory','name':item['name'],'quantity':item['quantity']})
        actor = {'id':row['id'], 'name':row['name'], 'class':record.get('class_name'), 'sheet':sheet,
                 'stats':{'level':record.get('level', 1), 'armor_class':record['armor_class'], 'max_hp':record['hp']},
                 'balances':balances, 'role':record.get('role', 'hostile' if row['kind']=='foes' else 'neutral')}
        actor['derived'] = self.derived_actor(cid, actor)
        return actor

    def actor_read(self, cid, actor_id):
        if self.db.execute('SELECT 1 FROM characters WHERE campaign_id=? AND id=?', (cid, actor_id)).fetchone():
            return self.character_read(cid, actor_id)
        return self.npc_read(cid, actor_id)

    def store_render(self, cid, actor_id, language):
        actor = self.actor_read(cid, actor_id)
        key = (cid, actor_id, language)
        fingerprint = hashlib.sha256(json.dumps(actor, sort_keys=True).encode()).hexdigest()
        previous = self.sheet_cache.get(key)
        if previous and previous[0] == fingerprint and Path(previous[1]['path']).is_file():
            return previous[1].copy()
        report = render_character(actor, language)
        if previous:
            Path(previous[1]['path']).unlink(missing_ok=True)
        self.sheet_cache[key] = (fingerprint, report)
        return report.copy()

    def refresh_rendered_sheets(self, cid):
        # Refresh both locales for an affected campaign after a successful write.
        # The SQLite projection is authoritative across process restarts.
        ids = [row['id'] for row in self.db.execute('SELECT id FROM characters WHERE campaign_id=?', (cid,))]
        ids += [row['id'] for row in self.db.execute("""SELECT s.id FROM snapshots s
            JOIN foe_state f ON s.id=f.snapshot_id WHERE s.campaign_id=?""", (cid,))]
        for actor_id in ids:
            for language in ('en', 'ru'):
                self.store_render(cid, actor_id, language)

    def close_sheets(self):
        for _, report in self.sheet_cache.values():
            Path(report['path']).unlink(missing_ok=True)
        self.sheet_cache.clear()
