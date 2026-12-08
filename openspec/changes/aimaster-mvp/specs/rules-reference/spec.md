# rules-reference

## Purpose

Resolves rules and campaign assets with provenance while keeping normal play independent from internet access.

## ADDED Requirements

### Requirement: The kit
The kit SHALL ship versioned licensed rules with local retrieval.

#### Scenario: The game is offline and a bundled rule is needed
- **WHEN** the game is offline and a bundled rule is needed
- **THEN** the lookup returns applicable content for the campaign's pinned rules version without an external request

### Requirement: A single external reference tool
A single external reference tool SHALL provide structured edition-aware results.

#### Scenario: Preparation needs data not present locally
- **WHEN** preparation needs data not present locally
- **THEN** the tool returns relevant authorized rules, foes or items with source provenance and distinguishes official, community and homebrew

### Requirement: Campaign lookup
Campaign lookup SHALL reuse persisted assets and avoid play-time network by default.

#### Scenario: A prepared Standard or homebrew foe appears in a scene
- **WHEN** a prepared Standard or homebrew foe appears in a scene
- **THEN** its stat block and abilities load locally without a network call

### Requirement: Exceptional live lookups
Exceptional live lookups SHALL be bounded and cached.

#### Scenario: Unexpected player action requires an asset not available locally
- **WHEN** unexpected player action requires an asset not available locally
- **THEN** the system attempts a targeted approved lookup, saves a valid result to the campaign, or reports it unavailable without fabricating official data

### Requirement: Rule updates
Rule updates SHALL not change active campaigns silently.

#### Scenario: A newer content pack is installed
- **WHEN** a newer content pack is installed
- **THEN** new campaigns can choose it while existing campaigns retain their recorded version until an explicit migration
