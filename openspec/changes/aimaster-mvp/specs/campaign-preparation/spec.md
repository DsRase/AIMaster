# campaign-preparation

## Purpose

Converts player preferences into a complete hidden plan with a ready opening and an achievable ending.

## ADDED Requirements

### Requirement: Setup
Setup SHALL collect the seven player-controlled campaign choices.

#### Scenario: The player provides some but not all of length, difficulty, genre, setting, character name, class and humor level
- **WHEN** the player provides some but not all of length, difficulty, genre, setting, character name, class and humor level
- **THEN** the agent asks only for missing choices, lets the player choose a valid name and offers fitting classes with concise descriptions when needed

### Requirement: Preparation
Preparation SHALL save a playable hidden campaign plan.

#### Scenario: The assistant finishes the design pass
- **WHEN** the assistant finishes the design pass
- **THEN** the stored plan has a goal, start, development, twists, climax, viable endings, relevant scenes and characters, prepared foes/items and an opening checkpoint

### Requirement: Players
Players SHALL be able to start without redoing the preparation.

#### Scenario: The host opens a fresh session and names the prepared campaign
- **WHEN** the host opens a fresh session and names the prepared campaign
- **THEN** the system loads the saved opening and the agent begins play without revealing the plan or rerunning the setup analysis

### Requirement: The plan
The plan SHALL allow meaningful player divergence and a reachable finish.

#### Scenario: The player takes a path the planner did not anticipate
- **WHEN** the player takes a path the planner did not anticipate
- **THEN** the agent adapts the active scene and its checkpoint without forcing the outcome while keeping a possible end to the campaign
