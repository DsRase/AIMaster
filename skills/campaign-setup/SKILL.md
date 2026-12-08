---
name: campaign-setup
description: Collects campaign preferences and creates a character when starting AIMaster.
---
# Campaign setup
Collect exactly seven choices: length, difficulty, genre, setting, character_name, class, humor. Ask only for missing choices; let the player choose a valid name and offer fitting classes with short descriptions when needed. Use `campaign.create` with title, preferences and a unique write_id, then `character.create` with name, class_name, level and max_hp for the character. Continue with `campaign-prepare`. Keep the returned campaign ID and revision.

If the player specifies mood or character quirks, keep them as tone and character_traits. Set armor_class using the rules and gear.

Before play, save a rules-based character sheet through `character.create` with sheet or `character.set_sheet` for legacy characters: ability scores, skill and saving throw proficiencies, expertise, tool proficiencies, species/background, speed, features and equipment. Use SRD rules and record items as inventory and spendable currency, hit dice and inspiration as resources. Use canonical item key thieves_tools for thieves’ tools.

Do not start a walk-on player character with only level, HP and AC. Save alignment, XP, abilities, save and skill proficiency, expertise, equipment, every attack/spell and feature, training and languages before ready. Use the same stored sheet for rolls. See `character-sheet` for the fixed displayed format.
