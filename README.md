# AIMaster

AIMaster is a local AI game master kit. A compatible AI client supplies the narrator; Compose runs the MCP tools and stores campaign state in a Docker volume.

## Start

You need Docker with Compose and an AI client that supports local stdio MCP servers and can read this checkout. No host Python, Node.js or database installation is needed.

1. Download this repository and note its absolute path. Start Docker.
2. Open the checkout in the client and say: **“Use `skills/aimaster/SKILL.md` to set up AIMaster and create a campaign.”** For Russian, point to `RU/skills/aimaster/SKILL.md`. A tool-capable client can build the container with `docker compose build mcp` and guide you through enabling it. Approve local access if prompted.
3. If your client requires manual MCP setup, add the following server (replace the checkout path). Use the equivalent configuration if your client does not use JSON.

   ```json
   {
     "mcpServers": {
       "aimaster": {
         "command": "docker",
         "args": ["compose", "--project-directory", "/absolute/path/to/AIMaster", "run", "--rm", "--no-deps", "-T", "mcp"]
       }
     }
   }
   ```

   Your client may use a different configuration format. Enable the server and approve local tool access if prompted. The client must be able to launch or attach to a stdio MCP server; a text-only chat cannot run AIMaster.
4. Give the host your campaign preferences and character choices. The host prepares and saves the campaign before play.
5. In a fresh chat, say: **“Use AIMaster and continue campaign [name].”** Ask for a recap whenever needed. The named Docker volume retains campaign data when the tool container is removed; do not delete the volume if you want to keep your campaigns.

The host keeps future story details out of normal narration and recaps, but the campaign is stored locally and its owner can inspect it. Rules and assets may be unavailable; the host should report gaps rather than invent official material.

The default rule pack includes searchable SRD 5.2.1 gameplay rules, classes, spells, and monster-running guidance. Creature and magic-item catalogues are not bundled. See the rule pack attribution in `rules/manifest.json`.

## Character sheet

Ask your host to show your character sheet. It attaches a printable HTML file when your MCP client supports embedded resources. If it does not, export the HTML resource from a compatible client. The sheet is updated from the saved character each time stats, HP, or gear change. NPC sheets and hidden checks are for the host, not player-facing recaps; if your client shows raw tool traces, use a separate game-master view.

The host rolls checks from your saved modifiers. AIMaster uses one house rule: at zero HP, a death save of 10 or higher stabilizes you, three failures kill you, and after stabilizing successfully once a later drop to zero is permanent. The kit does not automate every spell or tactical rule; the host handles those using the pinned rules.

## Backup and restore

From the checkout, run `docker compose run --rm --no-deps -T --entrypoint python mcp -m aimaster.bootstrap.backup backup`. Save the printed backup ID. To restore it, close all AIMaster clients, then run `docker compose run --rm --no-deps -T --entrypoint python mcp -m aimaster.bootstrap.backup restore BACKUP_ID`. Restoration validates the backup and first saves any existing current database in the same volume; a corrupt database is preserved as a raw `.corrupt` file. Backups share that volume, so copy the volume separately for protection against its loss.

## Optional reference lookup

The default server works offline. To enable the separate network-enabled reference adapter, run `docker compose --profile reference up -d reference` in the checkout, then use `mcp-reference` in the MCP launch command instead of `mcp` and add `--profile reference` before `run`. The reference adapter uses [DnD.su's 2024 site](https://next.dnd.su/) only. Results retain the exact page and community provenance. If content is missing or its edition cannot be confirmed, AIMaster does not import it. The bundled 2024 SRD 5.2.1 is the rules baseline; 2014 rules are not mixed in.
