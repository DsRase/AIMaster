from aimaster.domain.errors import AIMasterError

ABILITIES = ('str', 'dex', 'con', 'int', 'wis', 'cha')
SKILLS = dict(zip(
    ('athletics', 'acrobatics', 'sleight_of_hand', 'stealth', 'arcana', 'history',
     'investigation', 'nature', 'religion', 'animal_handling', 'insight', 'medicine',
     'perception', 'survival', 'deception', 'intimidation', 'performance', 'persuasion'),
    ('str', 'dex', 'dex', 'dex', 'int', 'int', 'int', 'int', 'int', 'wis', 'wis', 'wis',
     'wis', 'wis', 'cha', 'cha', 'cha', 'cha'),
))
TOOL_ABILITIES = {"thieves_tools": "dex"}


def modifiers(sheet, level, kind, ability=None, skill=None, tool=None):
    if skill and (skill not in SKILLS or kind != 'ability'):
        raise AIMasterError('invalid_input', 'Choose a known skill for an ability check')
    if tool and (kind != 'ability' or (tool not in TOOL_ABILITIES and not ability)):
        raise AIMasterError('invalid_input', 'Choose the ability for this tool check')
    if tool in TOOL_ABILITIES and ability and ability != TOOL_ABILITIES[tool]:
        raise AIMasterError('invalid_input', 'Thieves’ Tools use Dexterity')
    ability = ability or TOOL_ABILITIES.get(tool) or SKILLS.get(skill)
    if ability not in ABILITIES:
        raise AIMasterError('invalid_input', 'Select a check ability')
    bonus = sheet.get('proficiency_bonus') or 2 + (level - 1) // 4
    if kind == 'save':
        multiplier = int(ability in sheet['saving_throws'])
    elif skill in sheet['expertise']:
        multiplier = 2
    else:
        multiplier = int(skill in sheet['skills'] or tool in sheet['tools'])
    return {'ability': ability, 'ability_modifier': (sheet['abilities'][ability] - 10) // 2,
            'proficiency_bonus': bonus * multiplier,
            'tool_skill_advantage': bool(skill in sheet['skills'] and tool in sheet['tools'])}
