# QGIS Cartography Skill

**English** | [简体中文](README.zh-CN.md)

### One sentence in. A print-ready map out.

An [Agent Skill](https://www.anthropic.com/news/skills) + battle-tested PyQGIS playbooks that let any MCP-capable AI client drive your **local QGIS** — terrain maps, quantile population heatmaps, thematic maps and A3 layouts, produced end-to-end without touching a single dialog box.

[![License: MIT](https://img.shields.io/badge/License-MIT-2ea44f.svg)](LICENSE)
[![Python 3.9+](https://img.shields.io/badge/Python-3.9%2B-3776ab.svg)](https://python.org)
[![QGIS 3.28+](https://img.shields.io/badge/QGIS-3.28%2B-589632.svg)](https://qgis.org)
[![MCP](https://img.shields.io/badge/MCP-compatible-8a2be2.svg)](https://modelcontextprotocol.io)
[![PRs Welcome](https://img.shields.io/badge/PRs-welcome-ff69b4.svg)](https://github.com/bincarto/qgis-cartography-skill/pulls)
[![Stars](https://img.shields.io/github/stars/bincarto/qgis-cartography-skill?style=social)](https://github.com/bincarto/qgis-cartography-skill/stargazers)

![hero](assets/demo/hero.png)

---

## Why this exists

Most "AI + GIS" demos stop at *"the model can call a tool"*. This project goes further — it ships the **cartographic knowledge**:

- 🧠 **Playbooks, not prompts** — every workflow is a runnable PyQGIS script. The agent edits two constants and re-runs. No re-derivation, no drift.
- 🎯 **Print-grade output** — quantile breaks computed from the raster itself, discrete 5-class ramps, map + sidebar A3 layouts, contour labels, hillshade blending. The stuff that separates a "plot" from a *map*.
- 🛡 **Self-verifying** — every export is OCR-checked and pixel-sampled before delivery. The agent finds its own mistakes (bullseye artefacts, blank areas, duplicate labels) and fixes them.
- 🔒 **Local by design** — QGIS, the MCP server and all data stay on your machine. No cloud, no telemetry.

## Quick start

```bash
# 1. Install the connector (upstream, GPLv2) — see connector/README.md
#    QGIS → Plugins → install qgis_mcp_plugin zip → enable → port 9876

# 2. Install uv (once)
curl -LsSf https://astral.sh/uv/install.sh | sh

# 3. Point your MCP client at the connector
#    {"mcpServers": {"qgis": {"command": "uvx",
#      "args": ["--from", "https://github.com/nkarasiak/qgis-mcp/archive/refs/heads/main.zip", "qgis-mcp-server"]}}}
```

Then load this repository as a Skill in your agent and ask:

> *"Make a terrain map of Hangzhou, same spec as the Anhui one."*

## Gallery

**Anhui population heatmap** — 13,876 OSM settlements, kernel density, quantile 5-class discrete ramp, map + sidebar A3 layout.

![Anhui population heatmap](assets/demo/anhui-population-heatmap.png)

**Hangzhou terrain map** — AWS DEM, hillshade blend, 200 m contours with labels, 8-class hypsometric palette.

![Hangzhou terrain map](assets/demo/hangzhou-terrain.png)

## What's inside

| Path | Description |
|---|---|
| `SKILL.md` | Skill entry point — frontmatter + the agent workflow |
| `playbooks/hangzhou_terrain.py` | Terrain pipeline: DEM → clip → hillshade → contours → A3 |
| `playbooks/anhui_population_heatmap_v5.py` | Quantile heatmap pipeline: settlements → KDE → 5-class ramp → sidebar layout |
| `docs/AGENT_GUIDE.md` | QGIS API pitfall checklist (the hard-won stuff) |
| `connector/README.md` | Connector install & MCP client config (binaries **not** bundled) |
| `SECURITY.md` | Security model & privacy statement |

## How it works

```mermaid
flowchart LR
    A[You<br/>natural language] --> B[Agent + Skill<br/>pick playbook]
    B --> C[MCP client<br/>stdio]
    C --> D[qgis-mcp-server]
    D -->|localhost:9876| E[QGIS + plugin]
    E --> F[PDF · PNG · QGZ]
    F --> G{Verify<br/>OCR + pixel check}
    G -->|issues| B
    G -->|ok| H[Deliver]
```

The loop is deliberately boring: **fetch real data → write PyQGIS → execute → look at the result → fix → ship**. Boring is what makes it reliable.

## Data sources

| Layer | Source | Licence |
|---|---|---|
| Administrative boundaries | [Alibaba Cloud DataV](https://datav.aliyun.com/portal/school/atlas/area_selector) | DataV terms |
| Settlements, rivers, POIs | [OpenStreetMap](https://www.openstreetmap.org) via Overpass API | ODbL |
| Elevation | [AWS Terrain Tiles](https://registry.opendata.aws/terrain-tiles/) (terrarium) | AWS open data |

## Security & privacy

The connector exposes `execute_code` — arbitrary Python inside QGIS, by design. **Only connect MCP clients you trust**, and never expose port `9876` beyond localhost. Full model and privacy statement: [`SECURITY.md`](SECURITY.md).

## License & credits

- Original content (Skill docs, playbooks, demo assets): **MIT** — see [`LICENSE`](LICENSE)
- Upstream [qgis-mcp](https://github.com/nkarasiak/qgis-mcp): **GPLv2**, © Nicolas Karasiak — not bundled here
- Third-party attributions & disclaimers: [`NOTICE.md`](NOTICE.md)

---

**Keywords:** QGIS automation · PyQGIS · MCP server · Model Context Protocol · cartography · GIS · spatial analysis · kernel density estimation · choropleth · quantile classification · hillshade · terrain map · heatmap · A3 map layout · agent skills

<sub>Built with QGIS 3.44, driven by an agent, verified by OCR. If this saved you an afternoon, a ⭐ helps others find it.</sub>
