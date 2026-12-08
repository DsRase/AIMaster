import hashlib
import json
import os
import secrets
import sqlite3
import uuid
from urllib.parse import urlsplit

from aimaster.application.actors import Actors
from aimaster.application.survival import Survival
from aimaster.domain.errors import AIMasterError
from aimaster.domain.characters import SKILLS, modifiers
from aimaster.domain.rules import RulesCatalog
from aimaster.adapters.sources import Sources
from aimaster.adapters.sqlite.database import SQLiteDatabase


def encoded(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=False)


def uid():
    return str(uuid.uuid4())



class Store(Actors, Survival):
    def __init__(self, path=None, random_below=None):
        self.path = path or os.environ.get('AIMASTER_DB', '/data/aimaster.sqlite3')
        self.random_below = random_below or secrets.randbelow
        self.rules = RulesCatalog()
        self.sources = Sources(self.rules)
        self.sqlite = SQLiteDatabase(self.path)
        self.db = self.sqlite.connection
        self.sheet_cache = {}

    def close(self):
        try:
            self.close_sheets()
        finally:
            self.sqlite.close()

    def campaign(self, campaign_id):
        row = self.db.execute('SELECT * FROM campaigns WHERE id=?', (campaign_id,)).fetchone()
        if row is None:
            raise AIMasterError('not_found', 'Campaign not found')
        return row

    def write(self, name, args, handler, create=False):
        campaign_id = args.get('campaign_id')
        scope = 'create' if create else campaign_id
        fingerprint = hashlib.sha256(encoded([name, args]).encode()).hexdigest()
        self.db.execute('BEGIN IMMEDIATE')
        try:
            previous = self.db.execute('SELECT * FROM writes WHERE scope=? AND write_id=?', (scope, args['write_id'])).fetchone()
            if previous:
                if previous['fingerprint'] != fingerprint:
                    raise AIMasterError('idempotency_conflict', 'Write ID was already used for a different request')
                result = json.loads(previous['result'])
            else:
                if not create:
                    campaign = self.campaign(campaign_id)
                    if campaign['revision'] != args['expected_revision']:
                        raise AIMasterError('revision_conflict', 'Campaign revision is stale')
                result = handler(args)
                if not create:
                    self.db.execute('UPDATE campaigns SET revision=revision+1 WHERE id=?', (campaign_id,))
                    result['revision'] = args['expected_revision'] + 1
                self.db.execute('INSERT INTO writes VALUES(?,?,?,?)', (scope, args['write_id'], fingerprint, encoded(result)))
            self.db.execute('COMMIT')
            return result
        except BaseException:
            self.db.execute('ROLLBACK')
            raise

    def event(self, campaign_id, kind, content, protected=True):
        event_id = uid()
        self.db.execute('INSERT INTO events VALUES(?,?,?,?,?)', (event_id, campaign_id, kind, encoded(content), int(protected)))
        return event_id

    def create(self, a):
        campaign_id, participant_id = uid(), uid()
        self.db.execute('INSERT INTO campaigns VALUES(?,?,?,?,?,?,?)', (campaign_id, a['title'], encoded(a['preferences']), self.rules.version, 'draft', 0, None))
        self.db.execute('INSERT INTO participants VALUES(?,?)', (participant_id, campaign_id))
        return {'campaign_id': campaign_id, 'participant_id': participant_id, 'rules_version': self.rules.version, 'phase': 'draft', 'revision': 0}

    def list(self):
        return {'campaigns': [dict(row) for row in self.db.execute('SELECT id,title,phase,revision,rules_version FROM campaigns ORDER BY rowid DESC LIMIT 100')]}

    def load(self, campaign_id):
        if self.db.in_transaction:
            return self._load(campaign_id)
        self.db.execute('BEGIN')
        try:
            result = self._load(campaign_id)
            self.db.execute('COMMIT')
            return result
        except BaseException:
            self.db.execute('ROLLBACK')
            raise

    def _load(self, campaign_id):
        c = self.campaign(campaign_id)
        chars = [dict(r) for r in self.db.execute('SELECT id,participant_id,name,class FROM characters WHERE campaign_id=?', (campaign_id,))]
        for char in chars:
            stats = self.db.execute('SELECT level,max_hp,armor_class,sheet FROM character_stats WHERE character_id=?', (char['id'],)).fetchone()
            char['stats'] = dict(stats) if stats else None
            if stats:
                raw_sheet = char['stats'].pop('sheet')
                char['sheet'] = json.loads(raw_sheet) if raw_sheet else None
            char['derived'] = self.derived_actor(c['id'], char)
            char['balances'] = [dict(r) for r in self.db.execute('SELECT kind,name,quantity FROM balances WHERE campaign_id=? AND character_id=?', (campaign_id, char['id']))]
        scene = self.db.execute('SELECT id,content FROM scenes WHERE campaign_id=? AND current=1', (campaign_id,)).fetchone()
        events = [dict(r) for r in self.db.execute("SELECT id,kind,content FROM events WHERE campaign_id=? AND kind IN ('dice','inventory','resource','mechanics','turn','attack','checkpoint','recap','flavor','combat_end') ORDER BY rowid DESC LIMIT 50", (campaign_id,))]
        for event in events:
            event['content'] = json.loads(event['content'])
        combat = self.db.execute('SELECT content FROM combat_turns WHERE campaign_id=?', (campaign_id,)).fetchone()
        return {'campaign_id': c['id'], 'title': c['title'], 'preferences': json.loads(c['preferences']), 'phase': c['phase'], 'rules_version': c['rules_version'], 'revision': c['revision'], 'characters': chars, 'scene': {'id': scene['id'], 'content': json.loads(scene['content'])} if scene else None, 'events': list(reversed(events)), 'unresolved': self.unresolved(campaign_id), 'combat': json.loads(combat['content']) if combat else None}

    def recap(self, campaign_id, after=0, limit=50):
        rows = self.db.execute(
            "SELECT rowid AS cursor,id,kind,content FROM events WHERE campaign_id=? AND rowid>? "
            "AND kind IN ('checkpoint','recap','flavor','combat_end') ORDER BY rowid LIMIT ?",
            (campaign_id, after, limit + 1),
        ).fetchall()
        events = [{**dict(row), 'content': json.loads(row['content'])} for row in rows[:limit]]
        return {'events': events, 'next_cursor': events[-1]['cursor'] if len(rows) > limit else None}

    def flavor(self, a):
        if self.campaign(a['campaign_id'])['phase'] != 'active':
            raise AIMasterError('invalid_phase', 'Scene flavor requires an active campaign')
        if not self.db.execute("SELECT 1 FROM scenes WHERE campaign_id=? AND current=1", (a['campaign_id'],)).fetchone():
            raise AIMasterError('invalid_state', 'No active scene')
        return {'event_id': self.event(a['campaign_id'], 'flavor', {'summary': a['summary']}, protected=False)}

    def unresolved(self, campaign_id):
        row = self.db.execute("SELECT content FROM events WHERE campaign_id=? AND kind IN ('checkpoint','recap') ORDER BY rowid DESC LIMIT 1", (campaign_id,)).fetchone()
        return json.loads(row['content']).get('unresolved', []) if row else []

    def save_preparation(self, a):
        c = self.campaign(a['campaign_id'])
        if c['phase'] not in ('draft', 'preparing'):
            raise AIMasterError('invalid_phase', 'Preparation can only be changed before ready')
        self.db.execute('UPDATE campaigns SET plan=?,phase=? WHERE id=?', (encoded(a['plan']), 'preparing', a['campaign_id']))
        return {'phase': 'preparing'}

    def mark_ready(self, a):
        c = self.campaign(a['campaign_id'])
        if c['phase'] != 'preparing' or not c['plan']:
            raise AIMasterError('invalid_phase', 'Campaign must be preparing')
        plan = json.loads(c['plan'])
        required = ('goal', 'start', 'development', 'twists', 'climax', 'endings', 'scenes', 'characters', 'foes', 'items', 'opening_scene')
        if any(not plan.get(k) for k in required if k not in ('foes', 'items')) or any(k not in plan for k in ('foes', 'items')):
            raise AIMasterError('incomplete_preparation', 'Plan requires goal, start, development, twists, climax, endings, scenes, characters, foes, items and opening_scene')
        preferences = json.loads(c['preferences'])
        if any(not preferences.get(k) for k in ('length', 'difficulty', 'genre', 'setting', 'character_name', 'class', 'humor')):
            raise AIMasterError('incomplete_preferences', 'Seven player preferences are required')
        valid_classes = {'barbarian', 'bard', 'cleric', 'druid', 'fighter', 'monk', 'paladin', 'ranger', 'rogue', 'sorcerer', 'warlock', 'wizard'}
        if preferences['class'].casefold() not in valid_classes:
            raise AIMasterError('invalid_class', 'Choose a supported 2024 class')
        if not all(isinstance(plan[k], list) and all(isinstance(item, dict) and isinstance(item.get('id'), str) and item['id'] for item in plan[k]) and len({item['id'] for item in plan[k]}) == len(plan[k]) for k in ('scenes', 'characters', 'foes', 'items')):
            raise AIMasterError('invalid_plan', 'Scenes, characters, foes and items need stable IDs')
        ids = {scene['id'] for scene in plan['scenes']}
        if len(ids) != len(plan['scenes']) or not isinstance(plan['opening_scene'], dict) or plan['opening_scene'].get('id') not in ids:
            raise AIMasterError('invalid_plan', 'Opening scene must refer to a unique prepared scene')
        if not isinstance(plan.get('party_levels'), list):
            raise AIMasterError('invalid_plan', 'Plan needs party_levels for encounter assessment')
        for foe in plan['foes']:
            if not isinstance(foe.get('abilities'), dict) or set(foe['abilities']) != {'str', 'dex', 'con', 'int', 'wis', 'cha'} or any(type(score) is not int or not 1 <= score <= 30 for score in foe['abilities'].values()) or not (foe.get('attacks') or foe.get('actions')):
                raise AIMasterError('invalid_asset', 'Each foe needs abilities and attacks')
            if type(foe.get('hp')) is not int or not 1 <= foe['hp'] <= 10000 or type(foe.get('armor_class')) is not int or not 1 <= foe['armor_class'] <= 30:
                raise AIMasterError('invalid_asset', 'Each foe needs hit points and armor class')
        foes = {item['id']: item for item in plan['foes']}
        encounters = plan.get('encounters', [{'scene_id': plan['opening_scene']['id'], 'foe_ids': list(foes)}] if foes else [])
        if not isinstance(encounters, list) or len(encounters) > 200:
            raise AIMasterError('invalid_plan', 'Encounters must be a bounded list')
        assessments = []
        covered = set()
        for encounter in encounters:
            if not isinstance(encounter, dict) or not isinstance(encounter.get('scene_id'), str) or encounter['scene_id'] not in ids:
                raise AIMasterError('invalid_plan', 'Each encounter needs a prepared scene')
            members = encounter.get('foe_ids')
            if not isinstance(members, list) or not members or any(not isinstance(member, str) or member not in foes for member in members) or len(members) != len(set(members)):
                raise AIMasterError('invalid_plan', 'Encounter foes must be distinct prepared IDs')
            covered.update(members)
            assessments.append({'scene_id': encounter['scene_id'],
                                **self.rules.assess(c['rules_version'], plan['party_levels'], [foes[i] for i in members])})
        if covered != foes.keys():
            raise AIMasterError('invalid_plan', 'Every planned foe needs an encounter')
        assessment = assessments[0] if assessments else None
        character = self.db.execute('SELECT cs.level,cs.sheet FROM character_stats cs JOIN characters ch ON ch.id=cs.character_id WHERE ch.campaign_id=?', (a['campaign_id'],)).fetchone()
        if not character:
            raise AIMasterError('missing_character', 'Create the player character first')
        if not character['sheet'] or not self.complete_sheet(json.loads(character['sheet'])):
            raise AIMasterError('missing_character_sheet', 'Save the full player sheet before marking ready')
        if plan['party_levels'] != [character['level']]:
            raise AIMasterError('invalid_plan', 'Party levels must match the playable character')
        self.db.execute('INSERT INTO scenes VALUES(?,?,?,1)', (uid(), a['campaign_id'], encoded(plan['opening_scene'])))
        for kind in ('characters', 'foes', 'items'):
            for item in plan[kind]:
                if not isinstance(item, dict) or not item.get('name') or item.get('origin') not in ('official', 'community', 'homebrew') or item.get('edition') != c['rules_version'] or not item.get('source') or (item['origin'] != 'homebrew' and not item.get('license')):
                    raise AIMasterError('invalid_asset', 'Each prepared asset requires name, origin and matching edition')
                self.validate_actor_source(item)
                if kind != 'items':
                    sheet = item.get('sheet')
                    if not self.complete_sheet(sheet) or type(item.get('hp')) is not int or not 1 <= item['hp'] <= 10000 or type(item.get('armor_class')) is not int or not 1 <= item['armor_class'] <= 30:
                        raise AIMasterError('missing_creature_sheet', 'Every ally, neutral and foe needs a full sheet, HP and armor class')
                    if kind == 'foes' and item.get('abilities') != sheet['abilities']:
                        raise AIMasterError('invalid_asset', 'Foe abilities must match its sheet')
                snapshot_id = uid()
                self.db.execute('INSERT INTO snapshots VALUES(?,?,?,?,?)', (snapshot_id, a['campaign_id'], kind, item['name'], encoded(item)))
                if kind != 'items':
                    if type(item.get('hp')) is not int or item['hp'] < 1:
                        raise AIMasterError('invalid_asset', 'Each foe needs positive hit points')
                    self.db.execute('INSERT INTO foe_state VALUES(?,?,0)', (snapshot_id, item['hp']))
        self.db.execute('UPDATE campaigns SET phase=? WHERE id=?', ('ready', a['campaign_id']))
        return {'phase': 'ready', 'encounter_assessment': assessment, 'encounter_assessments': assessments}

    def transition(self, a):
        current = self.campaign(a['campaign_id'])['phase']
        allowed = {'ready': ('active',), 'active': ('paused', 'finished'), 'paused': ('active', 'finished')}
        if a['phase'] not in allowed.get(current, ()):
            raise AIMasterError('invalid_phase', 'Phase transition is not allowed')
        self.db.execute('UPDATE campaigns SET phase=? WHERE id=?', (a['phase'], a['campaign_id']))
        return {'phase': a['phase']}

    @staticmethod
    def validate_actor_source(record):
        if record['origin'] == 'homebrew':
            return
        try:
            url = urlsplit(record['source'])
        except ValueError as exc:
            raise AIMasterError('reference_version_mismatch', 'Invalid 2024 reference URL') from exc
        if url.scheme != 'https' or url.netloc != 'next.dnd.su' or not url.path.strip('/'):
            raise AIMasterError('reference_version_mismatch', 'Use a 2024 DnD.su source or mark the creature homebrew')

    @staticmethod
    def complete_sheet(sheet):
        return isinstance(sheet, dict) and bool(sheet.get('alignment')) and sheet.get('xp') is not None

    def character_create(self, a):
        campaign_id = a['campaign_id']
        if self.db.execute('SELECT 1 FROM characters WHERE campaign_id=?', (campaign_id,)).fetchone():
            raise AIMasterError('player_limit', 'MVP supports one playable character')
        preferences = json.loads(self.campaign(campaign_id)['preferences'])
        if a['name'] != preferences['character_name'] or a['class_name'].casefold() != preferences['class'].casefold():
            raise AIMasterError('invalid_character', 'Character must match the chosen name and class')
        participant = self.db.execute('SELECT id FROM participants WHERE campaign_id=?', (campaign_id,)).fetchone()
        character_id = uid()
        self.db.execute('INSERT INTO characters VALUES(?,?,?,?,?)', (character_id, campaign_id, participant['id'], a['name'], a['class_name']))
        self.db.execute('INSERT INTO character_stats(character_id,level,max_hp,armor_class,sheet) VALUES(?,?,?,?,?)', (character_id, a['level'], a['max_hp'], a['armor_class'], encoded(a['sheet']) if a.get('sheet') else None))
        self.db.execute('INSERT INTO balances VALUES(?,?,?,?,?)', (campaign_id, character_id, 'resource', 'hp', a['max_hp']))
        if a.get('sheet'):
            self.db.execute('INSERT INTO balances VALUES(?,?,?,?,?)', (campaign_id, character_id, 'resource', 'hit_dice', a['level']))
            for item in a['sheet'].get('equipment', []):
                self.db.execute('INSERT INTO balances VALUES(?,?,?,?,?)', (campaign_id, character_id, 'inventory', item['name'], item['quantity']))
        return {'character_id': character_id, 'participant_id': participant['id'], 'level': a['level'], 'max_hp': a['max_hp'], 'armor_class': a['armor_class']}

    def character_read(self, campaign_id, character_id):
        result = self.load(campaign_id)
        for char in result['characters']:
            if char['id'] == character_id:
                return char
        raise AIMasterError('not_found', 'Character not found in campaign')

    def character_set_sheet(self, a):
        character = self.character_read(a['campaign_id'], a['character_id'])
        if not character['stats']:
            raise AIMasterError('invalid_character', 'Character statistics missing')
        self.db.execute('UPDATE character_stats SET sheet=? WHERE character_id=?',
                        (encoded(a['sheet']), a['character_id']))
        return {'character_id': a['character_id'], 'sheet': a['sheet']}

    def character_check(self, a):
        cid = a['campaign_id']
        if self.campaign(cid)['phase'] != 'active':
            raise AIMasterError('invalid_phase', 'Character checks require active play')
        char = self.actor_read(cid, a['character_id'])
        self.require_living(cid, a['character_id'])
        if any(entry['kind']=='resource' and entry['name']=='hp' and entry['quantity']==0 for entry in char['balances']):
            raise AIMasterError('invalid_state', 'An unconscious creature cannot make ordinary checks')
        if not char.get('sheet'):
            raise AIMasterError('missing_character_sheet', 'Save the character sheet before rolling checks')
        if a['kind'] == 'save' and (a['skill'] or a['tool']):
            raise AIMasterError('invalid_input', 'Saving throws cannot use skills or tools')
        if a['tool'] and not any(entry['kind'] == 'inventory' and entry['name'] == a['tool']
                                 and entry['quantity'] > 0 for entry in char['balances']):
            raise AIMasterError('missing_tool', 'Character does not possess the required tool')
        parts = modifiers(char['sheet'], char['stats']['level'], a['kind'],
                          a['ability'], a['skill'], a['tool'])
        tool_skill_advantage = parts.pop('tool_skill_advantage')
        advantage = a['advantage'] or tool_skill_advantage
        disadvantage = a['disadvantage']
        base = parts['ability_modifier'] + parts['proficiency_bonus']
        if a['kind'] == 'save':
            base = char['sheet'].get('saving_throw_modifiers', {}).get(parts['ability'], base)
        elif a['skill'] and not a['tool'] and SKILLS[a['skill']] == parts['ability']:
            base = char['sheet'].get('skill_modifiers', {}).get(a['skill'], base)
        modifier = base + a['situational_modifier']
        roll = self.dice_roll({'campaign_id': cid, 'count': 1 if advantage == disadvantage else 2, 'sides': 20, 'modifier': 0, 'hidden': a.get('hidden', False)})
        face = max(roll['faces']) if advantage and not disadvantage else min(roll['faces'])
        result = {**parts, 'action': a['kind'], 'character_id': a['character_id'],
                  'skill': a['skill'], 'tool': a['tool'], 'faces': roll['faces'],
                  'face': face, 'modifier': modifier, 'total': face + modifier, 'dc': a['dc'],
                  'success': face + modifier >= a['dc'], 'roll_event_id': roll['event_id']}
        result['event_id'] = self.event(cid, 'private_check' if a.get('hidden') else 'mechanics', result)
        return result

    def creature_save(self, a):
        cid = a['campaign_id']
        campaign = self.campaign(cid)
        if campaign['phase'] not in ('ready','active','paused') or not self.complete_sheet(a['sheet']):
            raise AIMasterError('invalid_creature', 'A full creature profile is required in a playable campaign')
        fields = ('name','class_name','level','hp','armor_class','sheet','source','origin','role')
        record = {key:a[key] for key in fields}
        record['edition'] = campaign['rules_version']
        self.validate_actor_source(record)
        actor_id = a['actor_id'] or uid()
        kind = 'foes' if a['role'] == 'hostile' else 'characters'
        if a['actor_id']:
            prev = self.npc_read(cid,actor_id)
            if prev['stats']['max_hp'] != a['hp']:
                raise AIMasterError('invalid_creature', 'Cannot change maximum HP after the creature has been introduced')
            self.db.execute('UPDATE snapshots SET kind=?,name=?,content=? WHERE campaign_id=? AND id=?',
                            (kind,a['name'],encoded(record),cid,actor_id))
        else:
            self.db.execute('INSERT INTO snapshots VALUES(?,?,?,?,?)', (actor_id,cid,kind,a['name'],encoded(record)))
            self.db.execute('INSERT INTO foe_state VALUES(?,?,0)', (actor_id,a['hp']))
        return {'character_id':actor_id,'role':a['role']}

    def balance(self, a, kind):
        char = self.character_read(a['campaign_id'], a['character_id'])
        sheet = char.get('sheet')
        if kind == 'inventory' and self.complete_sheet(sheet) and a['delta'] > 0:
            existing = next((item for item in sheet.get('equipment', []) if item['name'] == a['name']), None)
            if not existing and not a.get('description'):
                raise AIMasterError('missing_item_description', 'Save the equipment description along with the item')
            if a.get('description'):
                if existing:
                    existing['description'] = a['description']
                else:
                    sheet.setdefault('equipment', []).append({'name':a['name'],'description':a['description'],'quantity':1})
                self.db.execute('UPDATE character_stats SET sheet=? WHERE character_id=?',(encoded(sheet),a['character_id']))
        row = self.db.execute('SELECT quantity FROM balances WHERE campaign_id=? AND character_id=? AND kind=? AND name=?', (a['campaign_id'], a['character_id'], kind, a['name'])).fetchone()
        if kind == 'resource' and a['name'] in ('hp', 'temporary_hp'):
            raise AIMasterError('invalid_input', 'Use mechanics.apply for hit point changes')
        quantity = (row['quantity'] if row else 0) + a['delta']
        if quantity < 0:
            raise AIMasterError('insufficient_balance', 'The balance cannot become negative')
        self.db.execute('INSERT INTO balances VALUES(?,?,?,?,?) ON CONFLICT(campaign_id,character_id,kind,name) DO UPDATE SET quantity=excluded.quantity', (a['campaign_id'], a['character_id'], kind, a['name'], quantity))
        event = {'character_id': a['character_id'], 'name': a['name'], 'delta': a['delta'], 'quantity': quantity}
        self.event(a['campaign_id'], kind, event)
        return event

    def dice_roll(self, a):
        faces = [self.random_below(a['sides']) + 1 for _ in range(a['count'])]
        result = {'faces': faces, 'sides': a['sides'], 'modifier': a['modifier'], 'total': sum(faces) + a['modifier']}
        result['event_id'] = self.event(a['campaign_id'], 'private_dice' if a.get('hidden') else 'dice', result)
        return result

    def checkpoint(self, a):
        self.db.execute('UPDATE scenes SET current=0 WHERE campaign_id=?', (a['campaign_id'],))
        scene_id = uid()
        self.db.execute('INSERT INTO scenes VALUES(?,?,?,1)', (scene_id, a['campaign_id'], encoded(a['scene'])))
        self.event(a['campaign_id'], 'checkpoint', {'scene_id': scene_id, 'summary': a['summary'], 'unresolved': a['unresolved']})
        return {'scene_id': scene_id}

    def compact(self, a):
        # Only explicitly expendable summaries may be removed; all other events remain authoritative.
        self.db.execute("DELETE FROM events WHERE campaign_id=? AND kind='flavor' AND protected=0", (a['campaign_id'],))
        unresolved = list(dict.fromkeys(self.unresolved(a['campaign_id']) + a['unresolved']))
        self.event(a['campaign_id'], 'recap', {'summary': a['summary'], 'unresolved': unresolved})
        return {'summary': a['summary'], 'unresolved': unresolved}

    def apply_mechanics(self, a):
        campaign = self.campaign(a['campaign_id'])
        combatant = self.combatant(a['campaign_id'], a['character_id'])
        self.require_living(a['campaign_id'], a['character_id'])
        roll = self.unused_roll(a['campaign_id'], a['roll_event_id'])
        if a['action'] == 'initiative':
            if roll['sides'] != 20 or len(roll['faces']) != 1:
                raise AIMasterError('invalid_roll', 'Initiative requires a single d20')
            actor = self.actor_read(a['campaign_id'], a['character_id'])
            modifier = actor['derived'].get('initiative', roll['modifier'])
            result = self.rules.resolve(campaign['rules_version'], 'initiative', roll=roll['faces'][0], modifier=modifier)
        elif a['action'] in ('damage', 'heal'):
            if roll['total'] < 0:
                raise AIMasterError('invalid_roll', 'Damage or healing cannot be negative')
            if a['action'] == 'damage':
                result = self.rules.resolve(campaign['rules_version'], 'damage', hp=combatant['hp'], temporary_hp=combatant['temporary_hp'], amount=roll['total'])
            else:
                result = self.rules.resolve(campaign['rules_version'], 'heal', hp=combatant['hp'], max_hp=combatant['max_hp'], amount=roll['total'])
                result['temporary_hp'] = combatant['temporary_hp']
            cid, actor_id = a['campaign_id'], a['character_id']
            damage = max(0, roll['total'] - combatant['temporary_hp']) if a['action'] == 'damage' else 0
            self.save_hit_points(cid, actor_id, combatant['kind'], result)
            self.after_hp_change(cid, actor_id, combatant['hp'], result['hp'], damage=damage, max_hp=combatant['max_hp'])
        else:
            raise AIMasterError('unsupported_rule', 'Unsupported persistent mechanic')
        result.update(action=a['action'], character_id=a['character_id'], roll_event_id=a['roll_event_id'])
        result['event_id'] = self.event(a['campaign_id'], 'mechanics', result)
        return result

    def combatant(self, campaign_id, combatant_id):
        character = self.db.execute('SELECT cs.max_hp,cs.armor_class FROM characters c JOIN character_stats cs ON cs.character_id=c.id WHERE c.campaign_id=? AND c.id=?', (campaign_id, combatant_id)).fetchone()
        if character:
            balances = {row['name']: row['quantity'] for row in self.db.execute("SELECT name,quantity FROM balances WHERE campaign_id=? AND character_id=? AND kind='resource'", (campaign_id, combatant_id))}
            if 'hp' not in balances:
                raise AIMasterError('invalid_state', 'Character hit points are unavailable')
            return {**dict(character), 'hp': balances['hp'], 'temporary_hp': balances.get('temporary_hp', 0), 'kind': 'character'}
        foe = self.db.execute("SELECT s.content,f.hp,f.temporary_hp FROM snapshots s JOIN foe_state f ON s.id=f.snapshot_id WHERE s.campaign_id=? AND s.id=? AND s.kind IN ('characters','foes')", (campaign_id, combatant_id)).fetchone()
        if foe:
            content = json.loads(foe['content'])
            return {'max_hp': content['hp'], 'armor_class': content['armor_class'], 'hp': foe['hp'], 'temporary_hp': foe['temporary_hp'], 'kind': 'foe'}
        raise AIMasterError('not_found', 'Combatant not found in campaign')

    def save_hit_points(self, campaign_id, combatant_id, kind, result):
        if kind == 'foe':
            self.db.execute('UPDATE foe_state SET hp=?,temporary_hp=? WHERE snapshot_id=?', (result['hp'], result['temporary_hp'], combatant_id))
        else:
            for name in ('hp', 'temporary_hp'):
                self.db.execute("INSERT INTO balances VALUES(?,?,'resource',?,?) ON CONFLICT(campaign_id,character_id,kind,name) DO UPDATE SET quantity=excluded.quantity", (campaign_id, combatant_id, name, result[name]))

    def unused_roll(self, campaign_id, event_id):
        event = self.db.execute("SELECT content FROM events WHERE campaign_id=? AND id=? AND kind='dice'", (campaign_id, event_id)).fetchone()
        if not event:
            raise AIMasterError('not_found', 'Roll event not found in campaign')
        for used in self.db.execute("SELECT content FROM events WHERE campaign_id=? AND kind IN ('mechanics','attack')", (campaign_id,)):
            content = json.loads(used['content'])
            if event_id in (content.get('roll_event_id'), content.get('attack_roll_event_id'), content.get('damage_roll_event_id')):
                raise AIMasterError('roll_already_used', 'Roll was already applied; retry with the original write ID')
        return json.loads(event['content'])

    def advance_turn(self, a):
        campaign = self.campaign(a['campaign_id'])
        if campaign['phase'] != 'active':
            raise AIMasterError('invalid_phase', 'Combat requires an active campaign')
        row = self.db.execute('SELECT content FROM combat_turns WHERE campaign_id=?', (a['campaign_id'],)).fetchone()
        if not row:
            if not a['order'] or len(a['order']) != len(set(a['order'])):
                raise AIMasterError('invalid_input', 'A unique nonempty turn order is required')
            for combatant_id in a['order']:
                self.combatant(a['campaign_id'], combatant_id)
            initiatives = {}
            for row in self.db.execute("SELECT content FROM events WHERE campaign_id=? AND kind='mechanics' AND rowid > COALESCE((SELECT MAX(rowid) FROM events WHERE campaign_id=? AND kind='combat_end'),0) ORDER BY rowid", (a['campaign_id'], a['campaign_id'])):
                item = json.loads(row['content'])
                if item.get('action') == 'initiative':
                    initiatives[item['character_id']] = item['total']
            if any(combatant not in initiatives for combatant in a['order']):
                raise AIMasterError('invalid_input', 'Each combatant needs an audited initiative')
            if any(initiatives[left] < initiatives[right] for left, right in zip(a['order'], a['order'][1:])):
                raise AIMasterError('invalid_input', 'Turn order must follow initiative totals')
            result = {'order': a['order'], 'current_index': 0, 'round': 1, 'combatant': a['order'][0]}
        else:
            previous = json.loads(row['content'])
            if a['order'] != previous['order']:
                raise AIMasterError('invalid_input', 'Turn order is already established')
            result = self.rules.resolve(campaign['rules_version'], 'next_turn', order=previous['order'], current_index=previous['current_index'], round=previous['round'])
        result['action_used'] = False
        self.db.execute('INSERT INTO combat_turns VALUES(?,?) ON CONFLICT(campaign_id) DO UPDATE SET content=excluded.content', (a['campaign_id'], encoded(result)))
        result['event_id'] = self.event(a['campaign_id'], 'turn', result.copy())
        return result

    def attack(self, a):
        campaign = self.campaign(a['campaign_id'])
        if campaign['phase'] != 'active':
            raise AIMasterError('invalid_phase', 'Combat requires an active campaign')
        turn = self.db.execute('SELECT content FROM combat_turns WHERE campaign_id=?', (a['campaign_id'],)).fetchone()
        if not turn:
            raise AIMasterError('invalid_state', 'Establish initiative with combat.advance first')
        turn = json.loads(turn['content'])
        if turn['combatant'] != a['attacker_id'] or turn.get('action_used'):
            raise AIMasterError('invalid_turn', 'Only the current combatant with an unused action can attack')
        if a['target_id'] not in turn['order'] or a['attacker_id'] == a['target_id']:
            raise AIMasterError('invalid_input', 'Choose another combatant in this encounter')
        attacker = self.combatant(a['campaign_id'], a['attacker_id'])
        target = self.combatant(a['campaign_id'], a['target_id'])
        for actor_id in (a['attacker_id'], a['target_id']):
            self.require_living(a['campaign_id'], actor_id)
        if attacker['hp'] == 0:
            raise AIMasterError('invalid_state', 'An unconscious attacker cannot attack')
        if target['hp'] == 0:
            raise AIMasterError('unsupported_rule', 'Resolve attacks on unconscious targets with their distance and condition first; the existing attack tool has no spatial state')
        roll = self.unused_roll(a['campaign_id'], a['attack_roll_event_id'])
        if roll['sides'] != 20 or len(roll['faces']) != 1:
            raise AIMasterError('invalid_roll', 'An attack requires one audited d20')
        profile = self.actor_read(a['campaign_id'], a['attacker_id'])
        sheet = profile.get('sheet')
        modifier = roll['modifier']
        if self.complete_sheet(sheet):
            action = next((entry for entry in profile['derived']['attacks'] + profile['derived']['spells']
                           if entry['name'] == a.get('attack_name')), None)
            if not action or action['attack_bonus'] is None:
                raise AIMasterError('invalid_attack', 'Choose a saved attack with an attack roll')
            modifier = action['attack_bonus']
            a = {**a, 'damage_dice_count':action['damage_count'], 'damage_sides':action['damage_sides'],
                 'damage_modifier':action['damage_modifier']}
        result = self.rules.resolve(campaign['rules_version'], 'attack', roll=roll['faces'][0], modifier=modifier, armor_class=target['armor_class'])
        damage = 0
        if result['hit']:
            count = a['damage_dice_count'] * (2 if result['critical'] else 1)
            if count:
                if not a['damage_roll_event_id'] or a['damage_roll_event_id'] == a['attack_roll_event_id']:
                    raise AIMasterError('invalid_roll', 'A hit needs a separate audited damage roll')
                damage_roll = self.unused_roll(a['campaign_id'], a['damage_roll_event_id'])
                if len(damage_roll['faces']) != count or damage_roll['sides'] != a['damage_sides'] or damage_roll['modifier'] != a['damage_modifier']:
                    raise AIMasterError('invalid_roll', 'Damage roll must match the declared dice, doubled on a critical hit, and modifier')
                damage = damage_roll['total']
            else:
                if a['damage_roll_event_id']:
                    raise AIMasterError('invalid_roll', 'Fixed damage does not use a damage roll')
                damage = a['damage_modifier']
            if damage < 0:
                raise AIMasterError('invalid_roll', 'Damage cannot be negative')
            state = self.rules.resolve(campaign['rules_version'], 'damage', hp=target['hp'], temporary_hp=target['temporary_hp'], amount=damage)
            self.save_hit_points(a['campaign_id'], a['target_id'], target['kind'], state)
            self.after_hp_change(a['campaign_id'], a['target_id'], target['hp'], state['hp'],
                                 damage=max(0, damage-target['temporary_hp']), max_hp=target['max_hp'], critical=result['critical'])
        else:
            if a['damage_roll_event_id']:
                raise AIMasterError('invalid_roll', 'A missed attack does not apply a damage roll')
            state = {'hp': target['hp'], 'temporary_hp': target['temporary_hp']}
        turn['action_used'] = True
        self.db.execute('UPDATE combat_turns SET content=? WHERE campaign_id=?', (encoded(turn), a['campaign_id']))
        result.update(attacker_id=a['attacker_id'], target_id=a['target_id'], attack_roll_event_id=a['attack_roll_event_id'], damage_roll_event_id=a['damage_roll_event_id'], damage=damage, **state)
        result['event_id'] = self.event(a['campaign_id'], 'attack', result.copy())
        return result

    def end_combat(self, a):
        if not self.db.execute('DELETE FROM combat_turns WHERE campaign_id=?', (a['campaign_id'],)).rowcount:
            raise AIMasterError('invalid_state', 'No active combat')
        event_id = self.event(a['campaign_id'], 'combat_end', {'summary': a['summary']})
        return {'ended': True, 'event_id': event_id}

    def asset_read(self, campaign_id, asset_id):
        row = self.db.execute('SELECT id,kind,name,content FROM snapshots WHERE campaign_id=? AND id=?', (campaign_id, asset_id)).fetchone()
        if not row:
            raise AIMasterError('not_found', 'Asset not found in campaign')
        result = dict(row)
        result['content'] = json.loads(result['content'])
        state = self.db.execute('SELECT hp,temporary_hp FROM foe_state WHERE snapshot_id=?', (asset_id,)).fetchone()
        if state:
            result['state'] = dict(state)
        return result

    def reference_resolve(self, a):
        campaign = self.campaign(a['campaign_id'])
        if a['accept_older']:
            raise AIMasterError('reference_version_mismatch', 'AIMaster accepts only the 2024 edition')
        key = {'query': a['query'].strip().casefold(), 'kind': a['kind'], 'provider_version': 'dndsu-2024'}
        for row in self.db.execute("SELECT id,content FROM snapshots WHERE campaign_id=? AND kind='reference'", (a['campaign_id'],)):
            cached = json.loads(row['content'])
            if cached['key'] == key:
                return {**cached['result'], 'snapshot_id': row['id'], 'cache_hit': True}
        result = self.sources.resolve(campaign['rules_version'], a['query'], a['kind'], a['accept_older'])
        snapshot_id = uid()
        self.db.execute('INSERT INTO snapshots VALUES(?,?,?,?,?)', (snapshot_id, a['campaign_id'], 'reference', a['query'], encoded({'key': key, 'result': result})))
        self.event(a['campaign_id'], 'reference', {'snapshot_id': snapshot_id, 'kind': a['kind']})
        return {**result, 'snapshot_id': snapshot_id, 'cache_hit': False}
