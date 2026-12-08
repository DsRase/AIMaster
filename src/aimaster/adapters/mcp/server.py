import json
from typing import Annotated, Any, Literal

import anyio
import mcp.types as types
from mcp.server.lowlevel import Server
from mcp.server.stdio import stdio_server
from pydantic import BaseModel, ConfigDict, Field, ValidationError, create_model, model_validator

from aimaster.application.store import Store
from aimaster.domain.characters import ABILITIES, SKILLS
from aimaster.domain.errors import AIMasterError


class StrictModel(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True)


class ToolError(StrictModel):
    code: str
    message: str


class ToolResult(StrictModel):
    ok: bool
    result: dict[str, Any] | None = None
    error: ToolError | None = None


class DiceResult(StrictModel):
    faces: list[int]
    sides: int
    modifier: int
    total: int
    event_id: str
    revision: int


class DiceEnvelope(StrictModel):
    ok: bool
    result: DiceResult | None = None
    error: ToolError | None = None


class Preferences(StrictModel):
    length: str = Field(min_length=1)
    difficulty: str = Field(pattern='^(easy|normal|hard)$')
    genre: str = Field(min_length=1)
    setting: str = Field(min_length=1)
    character_name: str = Field(min_length=1)
    character_class: str = Field(alias='class', min_length=1)
    humor: str = Field(min_length=1)
    tone: str | None = Field(default=None, max_length=200)
    character_traits: list[Annotated[str, Field(min_length=1, max_length=200)]] = Field(default_factory=list, max_length=12)


Text = Annotated[str, Field(min_length=1, max_length=1000)]
Id = Annotated[str, Field(min_length=1, max_length=128)]
Write = {'campaign_id': (Id, ...), 'expected_revision': (Annotated[int, Field(ge=0)], ...), 'write_id': (Id, ...)}
Read = {'campaign_id': (Id, ...)}


class Described(StrictModel):
    name: Text
    description: Annotated[str, Field(min_length=1, max_length=8000)]


class Equipment(Described):
    quantity: int = Field(default=1, ge=0, le=10000)
    display_name: Text | None = None


class Attack(Described):
    attack_bonus: int | None = Field(default=None, ge=-50, le=100)
    attack_ability: Literal['str','dex','con','int','wis','cha'] | None = None
    attack_proficient: bool = True
    damage_adds_ability: bool = False
    damage: Text | None = None
    damage_type: Text | None = None
    damage_count: int | None = Field(default=None, ge=0, le=50)
    damage_sides: int | None = Field(default=None, ge=2, le=1000)
    damage_modifier: int | None = Field(default=None, ge=-1000, le=1000)
    save_dc: int | None = Field(default=None, ge=1, le=99)

    @model_validator(mode='after')
    def require_attack_dice(self):
        if (self.attack_bonus is not None or self.attack_ability is not None) and (not self.damage or self.damage_count is None or self.damage_modifier is None or (self.damage_count and self.damage_sides is None)):
            raise ValueError('Attacks need their damage expression, dice count, sides and modifier')
        return self


class CharacterSheet(StrictModel):
    abilities: dict[str, Annotated[int, Field(ge=1, le=30)]]
    saving_throws: list[str]
    skills: list[str]
    expertise: list[str]
    tools: list[Text]
    species: Text
    background: Text
    size: Text
    speed_ft: int = Field(ge=0, le=500)
    hit_die: int = Field(ge=4, le=12)
    languages: list[Text]
    features: list[Text | Described]
    armor_training: list[Text]
    weapon_proficiencies: list[Text]
    wealth_unit: Text = 'gp'
    alignment: Text | None = None
    xp: int | None = Field(default=None, ge=0)
    proficiency_bonus: int | None = Field(default=None, ge=1, le=10)
    initiative_bonus: int = Field(default=0, ge=-20, le=20)
    saving_throw_modifiers: dict[str, Annotated[int, Field(ge=-30, le=50)]] = Field(default_factory=dict)
    skill_modifiers: dict[str, Annotated[int, Field(ge=-30, le=50)]] = Field(default_factory=dict)
    attacks: list[Attack] = Field(default_factory=list, max_length=80)
    spells: list[Attack] = Field(default_factory=list, max_length=100)
    equipment: list[Equipment] = Field(default_factory=list, max_length=200)

    @model_validator(mode='after')
    def validate_proficiencies(self):
        if set(self.abilities) != set(ABILITIES):
            raise ValueError('Provide all six ability scores')
        if not set(self.saving_throws) <= set(ABILITIES) or not set(self.skills) <= set(SKILLS):
            raise ValueError('Use known saving throw and skill keys')
        if not set(self.saving_throw_modifiers) <= set(ABILITIES) or not set(self.skill_modifiers) <= set(SKILLS):
            raise ValueError('Stat block overrides need known ability and skill keys')
        if not set(self.expertise) <= set(self.skills):
            raise ValueError('Expertise requires skill proficiency')
        if self.hit_die not in (4, 6, 8, 10, 12, 20):
            raise ValueError('Use a D&D Hit Die')
        if len({item.name for item in self.equipment}) != len(self.equipment):
            raise ValueError('Equipment keys must be distinct')
        names = [action.name for action in self.attacks + self.spells]
        if len(set(names)) != len(names):
            raise ValueError('Attack and spell names must be distinct')
        return self


def model(name, fields):
    return create_model(name.replace('.', '_'), __base__=StrictModel, **fields)


def fields(base, **extra):
    return {**base, **extra}


# The registry is the single source for names, argument schemas and write permissions.
REGISTRY = {
    'campaign.create': (model('create', {'title': (Text, ...), 'preferences': (Preferences, ...), 'write_id': (Id, ...)}), 'create'),
    'campaign.list': (model('list', {}), 'read'),
    'campaign.load': (model('load', Read), 'read'),
    'campaign.read_preparation': (model('private', Read), 'private'),
    'campaign.save_preparation': (model('prepare', fields(Write, plan=(dict[str, Any], ...))), 'write'),
    'campaign.mark_ready': (model('ready', Write), 'write'),
    'campaign.transition': (model('transition', fields(Write, phase=(str, ...))), 'write'),
    'character.create': (model('character_create', fields(Write, name=(Text, ...), class_name=(Text, ...), level=(Annotated[int, Field(ge=1, le=20)], ...), max_hp=(Annotated[int, Field(ge=1, le=10000)], ...), armor_class=(Annotated[int, Field(ge=1, le=30)], 10), sheet=(CharacterSheet | None, None))), 'write'),
    'character.set_sheet': (model('character_set_sheet', fields(Write, character_id=(Id, ...), sheet=(CharacterSheet, ...))), 'write'),
    'character.check': (model('character_check', fields(Write, character_id=(Id, ...), kind=(Literal['ability', 'save'], 'ability'), ability=(str | None, None), skill=(str | None, None), tool=(str | None, None), dc=(Annotated[int, Field(ge=1, le=99)], ...), advantage=(bool, False), disadvantage=(bool, False), situational_modifier=(Annotated[int, Field(ge=-30, le=30)], 0), hidden=(bool, False))), 'write'),
    'character.death_save': (model('death_save', fields(Write, character_id=(Id, ...))), 'write'),
    'character.render_sheet': (model('render_sheet', fields(Read, character_id=(Id, ...), language=(Literal['ru','en'], 'en'))), 'read'),
    'character.read': (model('character_read', fields(Read, character_id=(Id, ...))), 'read'),
    'creature.save': (model('creature_save', fields(Write, actor_id=(Id | None, None), role=(Literal['ally','neutral','hostile'], ...), name=(Text, ...), class_name=(Text | None, None), level=(Annotated[int, Field(ge=1,le=30)], 1), hp=(Annotated[int, Field(ge=1,le=10000)], ...), armor_class=(Annotated[int, Field(ge=1,le=30)], ...), sheet=(CharacterSheet, ...), source=(Text, ...), origin=(Literal['official','community','homebrew'], ...))), 'write'),
    'inventory.adjust': (model('inventory', fields(Write, character_id=(Id, ...), name=(Text, ...), delta=(int, ...), description=(Text | None, None))), 'write'),
    'resource.apply': (model('resource', fields(Write, character_id=(Id, ...), name=(Text, ...), delta=(int, ...))), 'write'),
    'scene.load': (model('scene_load', Read), 'read'),
    'scene.checkpoint': (model('checkpoint', fields(Write, scene=(dict[str, Any], ...), summary=(Text, ...), unresolved=(list[str], ...))), 'write'),
    'scene.flavor': (model('flavor', fields(Write, summary=(Text, ...))), 'write'),
    'recap.read': (model('recap', fields(Read, after=(Annotated[int, Field(ge=0)], 0), limit=(Annotated[int, Field(ge=1, le=100)], 50))), 'read'),
    'recap.compact': (model('compact', fields(Write, summary=(Text, ...), unresolved=(list[str], ...))), 'write'),
    'dice.roll': (model('dice', fields(Write, count=(Annotated[int, Field(ge=1, le=100)], ...), sides=(Annotated[int, Field(ge=2, le=1000)], ...), modifier=(int, 0))), 'write'),
    'mechanics.apply': (model('mechanics_apply', fields(Write, character_id=(Id, ...), action=(Text, ...), roll_event_id=(Id, ...))), 'write'),
    'combat.advance': (model('combat_advance', fields(Write, order=(Annotated[list[Id], Field(min_length=1, max_length=100)], ...))), 'write'),
    'combat.attack': (model('combat_attack', fields(Write, attacker_id=(Id, ...), target_id=(Id, ...), attack_roll_event_id=(Id, ...), damage_roll_event_id=(Id | None, None), damage_dice_count=(Annotated[int, Field(ge=0, le=50)], 0), damage_sides=(Annotated[int, Field(ge=2, le=1000)], 6), damage_modifier=(Annotated[int, Field(ge=-1000, le=1000)], 0), attack_name=(Text | None, None))), 'write'),
    'combat.end': (model('combat_end', fields(Write, summary=(Text, ...))), 'write'),
    'asset.read': (model('asset_read', fields(Read, asset_id=(Id, ...))), 'private'),
    'mechanics.resolve': (model('mechanics', fields(Read, action=(Text, ...), inputs=(dict[str, Any], ...), roll_event_id=(str | None, None))), 'read'),
    'encounter.assess': (model('encounter', fields(Read, party_levels=(list[int], ...), foes=(list[dict[str, Any]], ...))), 'read'),
    'rules.lookup': (model('rules', fields(Read, query=(Text, ...), kind=(str, 'rule'))), 'read'),
    'references.resolve': (model('references', fields(Write, query=(Text, ...), kind=(str, 'rule'), accept_older=(bool, False))), 'write'),
}


def invoke(store, name, args):
    schema, permission = REGISTRY[name]
    a = schema.model_validate(args).model_dump(by_alias=True)
    if name == 'character.create' and a['sheet'] is None:
        a.pop('sheet')  # Keep legacy write fingerprints valid.
    if name == 'inventory.adjust' and a['description'] is None:
        a.pop('description')
    if name == 'combat.attack' and a['attack_name'] is None:
        a.pop('attack_name')
    if name == 'campaign.save_preparation':
        for key in ('characters', 'foes'):
            group = a['plan'].get(key)
            if isinstance(group, list):
                for actor in group:
                    if isinstance(actor, dict) and actor.get('sheet') is not None:
                        if not isinstance(actor.get('level', 1), int) or isinstance(actor.get('level', 1), bool) or not 1 <= actor.get('level', 1) <= 30:
                            raise AIMasterError('invalid_asset', 'Creature level or effective tier must be from 1 through 30')
                        actor['sheet'] = CharacterSheet.model_validate(actor['sheet']).model_dump()
    if name == 'character.check' and a['hidden'] is False:
        a.pop('hidden')
    if permission in ('write', 'create'):
        handlers = {
            'campaign.create': store.create,
            'campaign.save_preparation': store.save_preparation,
            'campaign.mark_ready': store.mark_ready,
            'campaign.transition': store.transition,
            'character.create': store.character_create,
            'character.set_sheet': store.character_set_sheet,
            'character.check': store.character_check,
            'character.death_save': store.death_save,
            'creature.save': store.creature_save,
            'inventory.adjust': lambda v: store.balance(v, 'inventory'),
            'resource.apply': lambda v: store.balance(v, 'resource'),
            'scene.checkpoint': store.checkpoint,
            'scene.flavor': store.flavor,
            'recap.compact': store.compact,
            'dice.roll': store.dice_roll,
            'mechanics.apply': store.apply_mechanics,
            'combat.advance': store.advance_turn,
            'combat.attack': store.attack,
            'combat.end': store.end_combat,
            'references.resolve': store.reference_resolve,
        }
        result = store.write(name, a, handlers[name], create=permission == 'create')
        if name in {'campaign.mark_ready','character.create','character.set_sheet','inventory.adjust',
                    'resource.apply','mechanics.apply','character.death_save','combat.attack','creature.save'}:
            try:
                store.refresh_rendered_sheets(a['campaign_id'])
            except OSError:
                # The DB write is authoritative. Render can be retried on request.
                result = {**result, 'sheet_refresh_pending': True}
        return result
    if name == 'campaign.list':
        return store.list()
    campaign_id = a['campaign_id']
    campaign = store.campaign(campaign_id)
    if name == 'campaign.load':
        return store.load(campaign_id)
    if name == 'campaign.read_preparation':
        return {'plan': json.loads(campaign['plan']) if campaign['plan'] else None, 'assets': [dict(row) for row in store.db.execute('SELECT id,kind,name FROM snapshots WHERE campaign_id=?', (campaign_id,))], 'revision': campaign['revision']}
    if name == 'character.read':
        return store.actor_read(campaign_id, a['character_id'])
    if name == 'character.render_sheet':
        return store.store_render(campaign_id, a['character_id'], a['language'])
    if name == 'scene.load':
        return {'scene': store.load(campaign_id)['scene'], 'revision': campaign['revision']}
    if name == 'recap.read':
        return {**store.recap(campaign_id, a['after'], a['limit']), 'revision': campaign['revision']}
    if name == 'encounter.assess':
        return store.rules.assess(campaign['rules_version'], a['party_levels'], a['foes'])
    if name == 'rules.lookup':
        return store.rules.lookup(campaign['rules_version'], a['query'], a['kind'])
    if name == 'asset.read':
        return store.asset_read(campaign_id, a['asset_id'])
    if name == 'mechanics.resolve':
        inputs = dict(a['inputs'])
        if 'roll' in inputs:
            raise AIMasterError('invalid_roll', 'Use roll_event_id for an audited d20 roll')
        if a['roll_event_id']:
            event = store.db.execute("SELECT content FROM events WHERE id=? AND campaign_id=? AND kind='dice'", (a['roll_event_id'], campaign_id)).fetchone()
            if not event:
                raise AIMasterError('not_found', 'Roll event not found in campaign')
            roll = json.loads(event['content'])
            if roll['sides'] != 20 or len(roll['faces']) != 1:
                raise AIMasterError('invalid_roll', 'A single d20 roll is required')
            inputs['roll'] = roll['faces'][0]
        return store.rules.resolve(campaign['rules_version'], a['action'], **inputs)
    raise AIMasterError('not_found', 'Tool not found')


def create_server(store):
    app = Server('AIMaster')

    @app.list_tools()
    async def list_tools():
        return [types.Tool(name=name, description=f'{name}; permission: {permission}. Private preparation must never be shown to the player.' if permission == 'private' else f'{name}; permission: {permission}.', inputSchema=schema.model_json_schema(by_alias=True), outputSchema=(DiceEnvelope if name == 'dice.roll' else ToolResult).model_json_schema()) for name, (schema, permission) in REGISTRY.items()]

    @app.call_tool(validate_input=False)
    async def call_tool(name, arguments):
        attachment = None
        try:
            if name not in REGISTRY:
                raise AIMasterError('not_found', 'Tool not found')
            payload = invoke(store, name, arguments or {})
            if name == 'character.render_sheet':
                attachment = types.EmbeddedResource(type='resource', resource=types.TextResourceContents(
                    uri=f"file://{payload['path']}", mimeType='text/html', text=payload.pop('html')))
            result = {'ok': True, 'result': payload}
        except AIMasterError as exc:
            result = {'ok': False, 'error': {'code': exc.code, 'message': exc.message}}
        except ValidationError as exc:
            result = {'ok': False, 'error': {'code': 'validation_error', 'message': str(exc)}}
        audience = types.Annotations(audience=['assistant']) if name == 'character.check' and (arguments or {}).get('hidden') else None
        content = [types.TextContent(type='text', text=json.dumps(result, ensure_ascii=False), annotations=audience)]
        if attachment:
            content.append(attachment)
        return types.CallToolResult(content=content, structuredContent=result, isError=not result['ok'])

    return app


def main():
    async def run():
        store = Store()
        try:
            app = create_server(store)
            async with stdio_server() as streams:
                await app.run(streams[0], streams[1], app.create_initialization_options())
        finally:
            store.close()
    anyio.run(run)
