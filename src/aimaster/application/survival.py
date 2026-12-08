"""Campaign-persistent death saves and the Last Chance house rule."""

import json

from aimaster.domain.errors import AIMasterError


class Survival:
    """Store mixin. Mutating methods run inside the caller's write transaction."""

    def _death_record(self, cid, actor_id):
        row = self.db.execute(
            """SELECT content FROM events WHERE campaign_id=? AND kind='death_state'
               AND json_extract(content,'$.character_id')=? ORDER BY rowid DESC LIMIT 1""",
            (cid, actor_id),
        ).fetchone()
        return json.loads(row['content']) if row else {}

    def death_state(self, cid, actor_id):
        record = self._death_record(cid, actor_id)
        return {key: record.get(key, value) for key, value in
                {'status': 'alive', 'failures': 0, 'attempts': 0, 'used': False}.items()}

    def _save_death_state(self, cid, actor_id, state, *, turn_event_id=None):
        self.event(cid, 'death_state', {**state, 'character_id': actor_id, 'turn_event_id': turn_event_id})
        return state

    def require_living(self, cid, actor_id):
        if self.death_state(cid, actor_id)['status'] == 'dead':
            raise AIMasterError('permanent_death', 'This creature is permanently dead')

    def after_hp_change(self, cid, actor_id, old_hp, new_hp, *, damage=0, max_hp=None, critical=False):
        """Apply zero-HP transitions; damage must exclude any temporary HP absorbed."""
        state = self.death_state(cid, actor_id)
        status = state['status']
        if status == 'dead':
            self.require_living(cid, actor_id)
        if new_hp > 0:
            if status != 'alive':
                return self._save_death_state(
                    cid, actor_id, {**state, 'status': 'alive', 'failures': 0, 'attempts': 0}
                )
            return state
        if max_hp is not None and max_hp > 0 and damage - old_hp >= max_hp:
            return self._save_death_state(cid, actor_id, {**state, 'status': 'dead', 'used': True})
        if old_hp > 0:
            return self._save_death_state(cid, actor_id, {**state, 'status': 'dead' if state['used'] else 'dying'})
        if not damage:
            return state
        if state['used']:
            return self._save_death_state(cid, actor_id, {**state, 'status': 'dead'})
        failures = min(3, state['failures'] + (2 if critical else 1))
        return self._save_death_state(
            cid, actor_id, {**state, 'failures': failures, 'status': 'dead' if failures == 3 else 'dying',
                            'used': failures == 3},
            turn_event_id=self._death_record(cid, actor_id).get('turn_event_id'),
        )

    def death_save(self, a):
        cid, actor_id = a['campaign_id'], a['character_id']
        if self.campaign(cid)['phase'] != 'active':
            raise AIMasterError('invalid_phase', 'Death saves require active play')
        self.require_living(cid, actor_id)
        actor = self.combatant(cid, actor_id)
        state = self.death_state(cid, actor_id)
        if actor['hp'] != 0 or state['used']:
            raise AIMasterError('invalid_state', 'Only a dying creature at zero HP with a chance remaining can roll')
        turn = self.db.execute(
            'SELECT content FROM combat_turns WHERE campaign_id=?', (cid,)
        ).fetchone()
        turn_event_id = None
        if turn:
            if json.loads(turn['content'])['combatant'] != actor_id:
                raise AIMasterError('invalid_turn', 'Death saves are only made at the start of your turn')
            event = self.db.execute(
                "SELECT id FROM events WHERE campaign_id=? AND kind='turn' ORDER BY rowid DESC LIMIT 1", (cid,)
            ).fetchone()
            turn_event_id = event['id'] if event else None
            if turn_event_id and self._death_record(cid, actor_id).get('turn_event_id') == turn_event_id:
                raise AIMasterError('invalid_turn', 'One death save per turn')
        roll = self.dice_roll({'campaign_id': cid, 'count': 1, 'sides': 20, 'modifier': 0})
        face = roll['faces'][0]
        success = face >= 10
        failures = min(3, state['failures'] + int(not success))
        status = 'stable' if success else ('dead' if failures == 3 else 'dying')
        state = {'status': status, 'failures': failures, 'attempts': state['attempts'] + 1,
                 'used': status in ('stable', 'dead')}
        self._save_death_state(cid, actor_id, state, turn_event_id=turn_event_id)
        result = {**state, 'action': 'death_save', 'character_id': actor_id, 'face': face, 'total': face,
                  'dc': 10, 'success': success, 'roll_event_id': roll['event_id']}
        result['event_id'] = self.event(cid, 'mechanics', result)
        return result
