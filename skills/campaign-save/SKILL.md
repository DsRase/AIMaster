---
name: campaign-save
description: Saves AIMaster progress and provides spoiler-safe recaps for resumption.
---
# Campaign save
Use `scene.checkpoint` to persist current scene, consequences and unresolved hooks; use `campaign.transition` to pause or finish when appropriate. For each write supply campaign_id, current expected_revision and a unique write_id. Retry the same operation with the same write_id; on a stale revision reload before deciding what to do. Use `recap.read` for player-known history and `recap.compact` only for expendable detail, preserving unresolved clues and material consequences. For a fresh chat use `campaign.list`, `campaign.load`, `scene.load` and `character.read` to restore state. Never include secret future plans in a recap.

Persist the number of actual completed fights and whether the boss was fought so that resuming or compacting cannot erase the selected difficulty's requirements. Follow `gameplay` before declaring a successful ending.
