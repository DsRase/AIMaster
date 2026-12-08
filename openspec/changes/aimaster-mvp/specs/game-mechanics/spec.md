# game-mechanics

## Purpose

Keeps dice, structured state and computable game checks historically consistent and separate from narration.

## ADDED Requirements

### Requirement: The tool layer
The tool layer SHALL be authoritative for dice and deterministic state operations.

#### Scenario: The agent needs a roll or tries to change carried equipment
- **WHEN** the agent needs a roll or tries to change carried equipment
- **THEN** the appropriate tool validates inputs, executes the operation and returns the recorded outcome for narration

### Requirement: Encounter preparation
Encounter preparation SHALL use versioned balance rules.

#### Scenario: The agent prepares standard or homebrew foes for a party
- **WHEN** the agent prepares standard or homebrew foes for a party
- **THEN** a tool checks the encounter against pinned rules and party size/level, and stores the stat block, abilities, provenance and balance assessment

### Requirement: Rules explanations
Rules explanations SHALL remain clear independently of difficulty.

#### Scenario: The player proposes an action that is impossible or asks how it works
- **WHEN** the player proposes an action that is impossible or asks how it works
- **THEN** the agent identifies the rule or missing resource and explains it in plain language without inventing a result

### Requirement: Risk hints
Risk hints SHALL respect requested difficulty.

#### Scenario: The player proposes a valid but plainly dangerous action
- **WHEN** the player proposes a valid but plainly dangerous action
- **THEN** the agent warns explicitly on easy, may give only perceptible clues on normal and adds no hints on hard

### Requirement: Automate deterministic mechanics
Supported combat and resource mechanics SHALL be evaluated in tools using declared inputs and the rules version of the active campaign.

#### Scenario: An encounter action changes resources
- **WHEN** a supported action deals damage, consumes a resource, or changes turn state
- **THEN** the tool computes or validates the resulting structured change and the AI explains it without inventing a substitute number

### Requirement: Character-backed D20 Tests
The system SHALL store the character sheet and resolve ability checks and saving throws from the stored attributes, proficiencies and expertise with audited dice.

#### Scenario: Proficient tool check
- **WHEN** an active character with Dexterity 17, proficiency bonus 2, and proficiency and possession of Thieves’ Tools attempts a DC 15 lock check
- **THEN** the system SHALL roll with a +5 modifier, compare the total to 15, and persist the result

#### Scenario: Missing character sheet
- **WHEN** an active legacy character does not have a persisted sheet
- **THEN** the system SHALL return an error before rolling dice

### Requirement: Private automatic checks
Hidden checks SHALL use the same calculated modifiers as public checks. Hidden roll events SHALL be excluded from public loads and recaps.

#### Scenario: A hidden perception check fails
- **WHEN** the hidden check does not reach the DC
- **THEN** the public timeline contains no roll or unrevealed discovery

### Requirement: Last Chance house rule
A creature SHALL receive at most one successful lifetime stabilization. At zero hit points, a death save at 10 or higher stabilizes it; three failures kill it. If the creature later recovers and drops to zero again it dies permanently. Massive damage still applies.

#### Scenario: A creature stabilizes and falls again after recovering
- **WHEN** it returns to positive hit points after a successful death save and later reaches zero again
- **THEN** the system marks it permanently dead without another death save
