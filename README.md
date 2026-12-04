# QGIS Cartography Skill

**English** | [简体中文](README.zh-CN.md)

> One sentence in, a professional map out — terrain maps, quantile population heatmaps, thematic maps and print-ready A3 layouts. The agent writes PyQGIS, executes it in a sandbox, inspects the result and iterates.

An [Agent Skill](https://www.anthropic.com/news/skills) plus a battle-tested playbook library that drives a **local QGIS** through the [qgis-mcp](https://github.com/nkarasiak/qgis-mcp) connector.

```
You (any MCP client: Claude / Cursor / Doubao / WorkBuddy)
   │  natural-language request
   ▼
Agent + this Skill (pick a playbook / write PyQGIS / self-repair)
   │  MCP tools (execute_code, …)
   ▼
qgis-mcp-server ──localhost:9876──> QGIS + plugin ──> PDF / PNG / QGZ
```

## Gallery

| Anhui population heatmap | Hangzhou terrain map |
|---|---|
| ![heatmap](assets/demo/anhui-population-heatmap.png) | ![terrain](assets/demo/hangzhou-terrain.png) |
| 13,876 OSM settlement points · kernel density · quantile 5-class · map + sidebar layout | AWS DEM · hillshade · 200 m contours · 8-class hypsometric palette |

## What's inside

| Path | Description |
|---|---|
| `SKILL.md` | Skill entry point (frontmatter + workflow) |
| `playbooks/` | Working scripts: terrain map, quantile population heatmap, task-template and SDK references |
| `docs/AGENT_GUIDE.md` | QGIS API pitfall checklist and connection setup |
| `connector/README.md` | Installing and configuring the upstream MCP connector (**binaries are not bundled**) |
| `SECURITY.md` | Security policy and privacy notes (local-only, no telemetry, credential handling) |

## Quick start

1. Configure the QGIS plugin and your MCP client following [`connector/README.md`](connector/README.md)
2. Load this repository as a Skill in your agent (drop it into your skills directory)
3. Ask: `make a terrain map of Hangzhou, same spec as the Anhui one`

## Design notes

- **Playbooks over prompts** — every workflow is a runnable Python script, not a paragraph of instructions; the agent edits two constants and re-runs.
- **Data first** — administrative boundaries (DataV), settlements and rivers (OSM via Overpass, fetched in quadrants with truncation salvage), DEM (AWS terrarium tiles).
- **Zero-blank cartography** — province fill uses the lowest class colour, quantile breaks keep every region coloured, heat kernels are dense enough to avoid bullseye artefacts.
- **Self-verifying** — every export is OCR-checked and pixel-sampled before delivery.

## License & credits

- Original content (Skill docs, playbooks, demo images): **MIT**
- Upstream [qgis-mcp](https://github.com/nkarasiak/qgis-mcp) (MCP server and QGIS plugin): **GPLv2**, © Nicolas Karasiak — **not bundled** here; install from its official repository
- Data credits: OpenStreetMap contributors (ODbL), Alibaba Cloud DataV, AWS Terrain Tiles

See [`NOTICE.md`](NOTICE.md) for third-party attribution and disclaimers, and [`SECURITY.md`](SECURITY.md) for the privacy statement.
