# agent-bootstrap

## Purpose

Starts the AI host through one local entry skill and routes requests to small bilingual workflows.

## ADDED Requirements

### Requirement: A single entry skill
A single entry skill SHALL route to independent skills.

#### Scenario: Opening AIMaster using the documented entry skill
- **WHEN** opening AIMaster using the documented entry skill
- **THEN** the agent checks tool availability, starts or attaches to the Compose-packaged tool runner with approved local permissions, then delegates to the relevant focused skill

### Requirement: Docker-only host setup
The kit SHALL require only Docker and Compose on a supported host.

#### Scenario: A new user starts without host application runtimes installed
- **WHEN** a new user starts without host application runtimes installed
- **THEN** the tool services run in containers with campaign data persisted outside container instances

### Requirement: Explicit client capability check
The kit SHALL distinguish supported clients from text-only clients.

#### Scenario: The client cannot start local tools or attach to a supported adapter
- **WHEN** the client cannot start local tools or attach to a supported adapter
- **THEN** the agent explains the missing capability before claiming that AIMaster is running

### Requirement: English
English SHALL be canonical and RU SHALL be an equivalent separate tree.

#### Scenario: The user selects Russian
- **WHEN** the user selects Russian
- **THEN** the corresponding RU skills use the same tool IDs and deliver the same flow in Russian

### Requirement: The README is the only player manual
The released project SHALL provide a short root README with prerequisites, the entry-skill prompt, campaign creation and resumption.

#### Scenario: A new player opens the download
- **WHEN** the player reads the README from a fresh checkout
- **THEN** the README provides a single starting skill and does not require the player to read architecture notes or install an extra host language runtime
