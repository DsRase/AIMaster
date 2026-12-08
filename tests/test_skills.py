from pathlib import Path
import re

from aimaster.adapters.mcp.server import REGISTRY

ROOT = Path(__file__).resolve().parents[1]
IDS = {
    "aimaster", "campaign-setup", "campaign-prepare", "encounter-design",
    "gameplay", "rules-guide", "campaign-save", "character-sheet",
}
TOOLS = set(REGISTRY)


def test_skill_ids_and_tool_parity():
    trees = [ROOT / "skills", ROOT / "RU" / "skills"]
    seen = []
    for tree in trees:
        assert {p.name for p in tree.iterdir() if p.is_dir()} == IDS
        tools = set()
        for name in IDS:
            text = (tree / name / "SKILL.md").read_text(encoding="utf-8")
            assert re.search(rf"^name: {name}$", text, re.M)
            tools.update(re.findall(r"`([a-z]+\.[a-z_]+)`", text))
        seen.append(tools)
    assert seen == [TOOLS, TOOLS]


def test_dispatch_and_game_contract():
    for tree in (ROOT / "skills", ROOT / "RU" / "skills"):
        entry = (tree / "aimaster" / "SKILL.md").read_text(encoding="utf-8")
        assert all(f"`{name}`" in entry for name in IDS - {"aimaster"})
        setup = (tree / "campaign-setup" / "SKILL.md").read_text(encoding="utf-8")
        assert all(choice in setup for choice in ("length", "difficulty", "genre", "setting", "character_name", "class", "humor"))
        game = (tree / "gameplay" / "SKILL.md").read_text(encoding="utf-8")
        guide = (tree / "rules-guide" / "SKILL.md").read_text(encoding="utf-8")
        assert all(tool in game for tool in ("dice.roll", "mechanics.resolve", "scene.checkpoint"))
        assert "rules.lookup" in guide and "mechanics.resolve" in guide


def test_missing_choices_and_difficulty_guidance():
    en = ROOT / "skills"
    ru = ROOT / "RU" / "skills"
    assert "only for missing choices" in (en / "campaign-setup" / "SKILL.md").read_text()
    assert "только недостающее" in (ru / "campaign-setup" / "SKILL.md").read_text()
    for tree, phrases in (
        (en, ("impossible actions", "warn explicitly on easy", "perceptible cues on normal", "no extra hints on hard")),
        (ru, ("невозможные действия", "предупреждай явно", "заметные подсказки", "никаких дополнительных подсказок")),
    ):
        text = (tree / "gameplay" / "SKILL.md").read_text().lower()
        assert all(phrase in text for phrase in phrases)


def test_sheet_privacy_render_and_order():
    for tree in (ROOT / "skills", ROOT / "RU" / "skills"):
        sheet = (tree / "character-sheet" / "SKILL.md").read_text()
        assert all(word in sheet for word in ("`character.read`", "`character.render_sheet`", "/tmp"))
        assert re.findall(r"^([0-9]+)\. ", sheet.split("HTML always follows", 1)[-1].split("HTML всегда", 1)[-1], re.M) == [
            str(number) for number in range(1, 22)
        ]
        game = (tree / "gameplay" / "SKILL.md").read_text()
        assert all(word in game for word in ("hidden=true", "`character.death_save`"))
