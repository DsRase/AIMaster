---
name: aimaster
description: Use for creating, preparing, running, continuing or inspecting an AIMaster D&D campaign, including character sheets; routes to focused local skills.
---
# AIMaster
Check that this client can start or attach to the local Compose MCP server and that its tools are available. If setup is needed and the client can execute local commands, run `docker compose build mcp` from the checkout, then enable the MCP connection using the README and ask for any required client approval; if tools are unavailable, explain the missing capability and stop. Route to the matching sibling skill: `campaign-setup`, `campaign-prepare`, `encounter-design`, `gameplay`, `rules-guide`, `campaign-save`, or `character-sheet`. Pass the campaign ID and current revision, not the whole campaign. On a fresh chat use `campaign.list`, `campaign.load` and `scene.load` to resume; do not repeat preparation.
