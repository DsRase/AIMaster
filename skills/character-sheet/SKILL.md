---
name: character-sheet
description: Returns printable HTML when a player asks about a character, stats, skills, features, attacks or equipment.
---
# Character sheet

1. Read the current saved character with `character.read` using its ID in the campaign. For NPCs, use the saved creature profile exclusively as GM data; never attach a secret NPC stat block or reveal its undiscovered traits. Report unavailable source details honestly; do not make up numbers or official descriptions.
2. Call `character.render_sheet` with campaign_id, character_id and language=en (or ru when requested). The renderer reads the same authoritative projection; pass IDs, not copied stats, and do not generate or paste HTML yourself. Attach the returned HTML resource as a file if the client supports it. The randomized /tmp path belongs to the tool runtime and is temporary. If the client cannot attach or export the file, explain this limitation instead of claiming delivery or sending an inaccessible path.
3. Every mutation affecting the sheet regenerates it from committed data; never reuse an old export. After edits, render the latest revision for any file you deliver; don't send unsolicited attachments for routine combat changes.

The HTML always follows this order:
1. Character name
2. Class, level
3. Background
4. Species
5. Alignment
6. Experience
7. Ability scores (Strength, Dexterity, Constitution, Intelligence, Wisdom, Charisma)
8. Proficiency bonus
9. All six saving throws
10. Skills: Acrobatics (Dex), Investigation (Int), Athletics (Str), Perception (Wis), Survival (Wis), Performance (Cha), Intimidation (Cha), History (Int), Sleight of Hand (Dex), Arcana (Int), Medicine (Wis), Deception (Cha), Nature (Int), Insight (Wis), Religion (Int), Stealth (Dex), Persuasion (Cha), Animal Handling (Wis)
11. Armor class
12. Initiative
13. Speed
14. Hit points (current/max)
15. Temporary hit points
16. Hit die
17. Death saving throws
18. Attacks and spells
19. Equipment
20. Features and abilities
21. Proficiencies and languages

For every attack or spell show name, attack bonus and damage dice/type where applicable (e.g. greataxe, +5, 1d12 + 3 slashing). A spell resolved by a save uses its save DC; an effect without a roll or damage has an explicit “not applicable,” not an invented number. Include each item's brief function, each feature's detailed sourced description, equipment and armor proficiencies and all languages. Keep explicit empty and unavailable distinct. For this campaign's house death saves, display attempts, failures, outcome, and whether the only recovery chance was used.
