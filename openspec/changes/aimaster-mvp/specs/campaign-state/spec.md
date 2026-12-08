# campaign-state

## Purpose

Stores campaign truth outside the model and restores a consistent spoiler-safe view after a restart.

## ADDED Requirements

### Requirement: The system
The system SHALL isolate campaign data and associate a character with a participant.

#### Scenario: A player loads one of two campaigns with similarly named characters
- **WHEN** a player loads one of two campaigns with similarly named characters
- **THEN** only the selected campaign's entities and resources are returned

### Requirement: Durable checkpoints
Durable checkpoints SHALL restore the active scene and character state.

#### Scenario: A player changes inventory, saves and starts a fresh chat after recreating a container
- **WHEN** a player changes inventory, saves and starts a fresh chat after recreating a container
- **THEN** the saved scene, recent actions and correct quantities are restored with no repeated writes

### Requirement: Recaps
Recaps SHALL only expose information known to the player.

#### Scenario: A player asks for a full recap before the planned ending
- **WHEN** a player asks for a full recap before the planned ending
- **THEN** the recap describes played events without future scenes or secret notes

### Requirement: Compaction
Compaction SHALL preserve facts needed for continuation.

#### Scenario: An older scene contains both flavor detail and an unresolved clue
- **WHEN** an older scene contains both flavor detail and an unresolved clue
- **THEN** only expendable detail may be compacted; the clue, material consequences and current state remain intact

### Requirement: State-changing tools
State-changing tools SHALL handle stale and repeated requests consistently.

#### Scenario: Two commands send the same write ID or one sends an outdated revision
- **WHEN** two commands send the same write ID or one sends an outdated revision
- **THEN** a retry returns the prior outcome and a stale conflicting command is rejected without partial writes

### Requirement: Complete actor records and character-sheet export
New campaigns SHALL reject an incomplete player, ally, neutral creature, or enemy before becoming ready. An improvised creature SHALL be persisted before its mechanics are used. Player-facing character sheet export SHALL be rendered from the canonical projection rather than written by the model.

#### Scenario: An allied creature has no saved profile
- **WHEN** a new plan includes a named ally without a full canonical profile
- **THEN** preparation cannot become ready until the ally's profile is saved

#### Scenario: A player's hit points or equipment change
- **WHEN** a character field changes and the player requests the sheet
- **THEN** the renderer produces the current projection in a random temporary HTML file and returns it as a resource, without exposing other actors
