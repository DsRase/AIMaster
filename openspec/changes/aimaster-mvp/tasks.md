# AIMaster MVP implementation tasks

## 1. Foundation and tool contracts
- [x] 1.1 Establish Python package boundaries, root README, test harness and Compose service with persistent named volume.
- [x] 1.2 Implement typed MCP registry and representative client stdio setup; verify stdout isolation, tool discovery and clean teardown.
- [x] 1.3 Add standard validation, error mapping, stable identifiers and idempotency conventions.

- [x] 1.4 Start with a vertical slice: connect the reference client, create a campaign, make a recorded roll, then reconnect and retrieve both.

## 2. Campaign persistence
- [x] 2.1 Design migrations, repositories and unit of work for campaigns, participants, characters, scenes, rules pins, snapshots and event records.
- [x] 2.2 Implement character resource/inventory commands and campaign-scoped reads.
- [x] 2.3 Implement revisioned checkpoints, current-scene projections, recap, selective compaction, backup and restoration.
- [x] 2.4 Verify correct scoping, transactional rollback, fresh chats/containers, concurrent writes and retry handling.

## 3. Rules, dice and encounters
- [x] 3.1 Bundle and attribute a versioned local rules package; index it for compact lookup and verify edition consistency.
- [x] 3.2 Implement deterministic-testable dice, typed results and idempotent audit events.
- [x] 3.3 Implement encounter validation for party and character level/size, pinned rules edition and origin tags.
- [x] 3.4 Implement structured, allowlisted external references with backoff and legal source policy; cache used creatures/items in the campaign.
- [x] 3.5 Test offline play, source mismatch, network failure, malformed data and homebrew checks.

- [x] 3.6 Implement the supported combat, initiative and resource transitions with rules fixtures and explicit unsupported-rule errors.

## 4. Skills and game loop
- [x] 4.1 Write English entry skill plus focused setup, preparation, encounter, play, rules and save skills.
- [x] 4.2 Implement seven options, character choice plus a hidden plan with objective, twists and endings; save foes, items and opening scene.
- [x] 4.3 Test restart/resume, spoiler-safe recaps, changes after unexpected choices, difficulty hints and rules teaching.
- [x] 4.4 Mirror the skill tree under RU and check English/Russian parity for tool names, capabilities and expected behavior.

## 5. Release validation
- [ ] 5.1 From a clean checkout with only Docker/Compose and a supported client, run setup, create, start in a fresh chat, make a roll, update inventory, resume and finish.
- [x] 5.2 Repeat important flows offline and in RU; verify upgrades do not rewrite active campaign rules and backup recovery works.
- [x] 5.3 Verify a second character can be represented in state fixtures without enabling multiplayer; document deferred expansion in design.
- [x] 5.4 Keep the root README as the only user-facing manual; replace planned wording after release verification.

## Verification notes

- The first MVP was verified with 32 tests and strict OpenSpec validation. The reference MCP client completed create → prepare → start → combat/inventory → pause → a fresh Compose container and MCP connection → resume → finish in EN and with Russian campaign data. Verified Docker volume backup and restore, in the pre-update MVP. The EN/RU skill contracts were verified by parity tests.
- 5.1 remains open for a manual playthrough in a real AI client on a clean user setup. The reference-client round trip does not test model-generated narration or that client's local approval interface.

## 6. Full profiles and revised rules workflow
- [x] 6.1 Validate complete profiles for playable characters, allied, neutral and hostile creatures before starting; store additional creatures before their mechanics run.
- [x] 6.2 Generate and automatically refresh EN/RU HTML from canonical state, send it as an MCP resource, and test temporary file behavior.
- [x] 6.3 Persist hidden checks outside public views and implement the campaign’s permanent-death house rule.
- [x] 6.4 Compare the linked Starter Set edition with the official 2024 baseline and enforce DnD.su's 2024 source without a legacy fallback.
