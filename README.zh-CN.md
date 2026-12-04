# QGIS Cartography Skill

[English](README.md) | **简体中文**

### 一句话输入，一张印刷级地图输出。

一个 [Agent Skill](https://www.anthropic.com/news/skills) + 实战 PyQGIS playbook 库，让任何支持 MCP 的 AI 客户端驱动你**本机的 QGIS**——地形图、分位数人口热力图、专题图、A3 版面，全程不碰一个对话框。

[![License: MIT](https://img.shields.io/badge/License-MIT-2ea44f.svg)](LICENSE)
[![Python 3.9+](https://img.shields.io/badge/Python-3.9%2B-3776ab.svg)](https://python.org)
[![QGIS 3.28+](https://img.shields.io/badge/QGIS-3.28%2B-589632.svg)](https://qgis.org)
[![MCP](https://img.shields.io/badge/MCP-compatible-8a2be2.svg)](https://modelcontextprotocol.io)
[![PRs Welcome](https://img.shields.io/badge/PRs-welcome-ff69b4.svg)](https://github.com/bincarto/qgis-cartography-skill/pulls)
[![Stars](https://img.shields.io/github/stars/bincarto/qgis-cartography-skill?style=social)](https://github.com/bincarto/qgis-cartography-skill/stargazers)

![门面图](assets/demo/hero.png)

---

## 为什么做这个

大多数「AI + GIS」演示止步于*「模型能调工具」*。这个项目更进一步——它把**制图知识**一起交付：

- 🧠 **Playbook 而非提示词** —— 每个工作流都是可运行的 PyQGIS 脚本，改两个常量就能复用，不靠模型临场发挥。
- 🎯 **印刷级输出** —— 分位断点从栅格实算、五级离散色阶、左图右栏 A3 版面、等高线注记、山影混合。这些决定了成品是「一张图」还是「一张地图」。
- 🛡 **自检闭环** —— 每次导出都过 OCR 与像素校验；靶心伪影、空白区域、重复标注这类问题，由 Agent 自己发现并修掉。
- 🔒 **本地优先** —— QGIS、MCP 服务与全部数据都在你的机器上。无云端、无遥测。

## 快速开始

```bash
# 1. 安装连接器（上游 GPLv2）—— 详见 connector/README.md
#    QGIS → 插件 → 从 ZIP 安装 qgis_mcp_plugin → 启用 → 端口 9876

# 2. 安装 uv（一次性）
curl -LsSf https://astral.sh/uv/install.sh | sh

# 3. 在 MCP 客户端中配置
#    {"mcpServers": {"qgis": {"command": "uvx",
#      "args": ["--from", "https://github.com/nkarasiak/qgis-mcp/archive/refs/heads/main.zip", "qgis-mcp-server"]}}}
```

然后把本仓库作为 Skill 加载给你的 Agent，对它说：

> *「出一张杭州市地形图，跟安徽那张一样的规格」*

## 作品展示

**安徽省人口聚集热力图** —— 13,876 个 OSM 聚落点、核密度、分位数五级离散色阶、左图右栏 A3 版面。

![安徽省人口聚集热力图](assets/demo/anhui-population-heatmap.png)

**杭州市地形图** —— AWS DEM、山影混合、200 米等高线注记、8 档地貌配色。

![杭州市地形图](assets/demo/hangzhou-terrain.png)

## 仓库内容

| 路径 | 说明 |
|---|---|
| `SKILL.md` | Skill 入口 —— frontmatter + Agent 工作流 |
| `playbooks/hangzhou_terrain.py` | 地形图流程：DEM → 裁剪 → 山影 → 等高线 → A3 |
| `playbooks/anhui_population_heatmap_v5.py` | 热力图流程：聚落点 → 核密度 → 五级色阶 → 侧栏版面 |
| `docs/AGENT_GUIDE.md` | QGIS API 陷阱清单（都是血泪教训） |
| `connector/README.md` | 连接器安装与 MCP 客户端配置（**不含上游二进制**） |
| `SECURITY.md` | 安全模型与隐私声明 |

## 工作原理

```mermaid
flowchart LR
    A[你<br/>自然语言] --> B[Agent + Skill<br/>选 playbook]
    B --> C[MCP 客户端<br/>stdio]
    C --> D[qgis-mcp-server]
    D -->|localhost:9876| E[QGIS + 插件]
    E --> F[PDF · PNG · QGZ]
    F --> G{自检<br/>OCR + 像素校验}
    G -->|有问题| B
    G -->|通过| H[交付]
```

循环刻意做得「无聊」：**取真实数据 → 写 PyQGIS → 执行 → 看结果 → 修 → 交付**。无聊，才可靠。

## 数据来源

| 图层 | 来源 | 许可 |
|---|---|---|
| 行政区划 | [阿里云 DataV](https://datav.aliyun.com/portal/school/atlas/area_selector) | DataV 服务条款 |
| 聚落、河流、POI | [OpenStreetMap](https://www.openstreetmap.org)（Overpass API） | ODbL |
| 高程 | [AWS Terrain Tiles](https://registry.opendata.aws/terrain-tiles/)（terrarium） | AWS 开放数据 |

## 安全与隐私

连接器开放了 `execute_code`（在 QGIS 内执行任意 Python，设计如此）。**只连接你信任的 MCP 客户端**，永远不要把 `9876` 端口暴露到 localhost 之外。完整模型与隐私声明见 [`SECURITY.md`](SECURITY.md)。

## 许可与致谢

- 自有内容（Skill 文档、playbook、演示素材）：**MIT** —— 见 [`LICENSE`](LICENSE)
- 上游 [qgis-mcp](https://github.com/nkarasiak/qgis-mcp)：**GPLv2**，© Nicolas Karasiak —— 本仓库不分发
- 第三方归属与免责声明：[`NOTICE.md`](NOTICE.md)

---

**关键词：** QGIS 自动化 · PyQGIS · MCP 服务器 · Model Context Protocol · 制图 · GIS · 空间分析 · 核密度估计 · 分级设色 · 分位数分类 · 山影 · 地形图 · 热力图 · A3 版面 · Agent Skill

<sub>用 QGIS 3.44 构建，Agent 驱动，OCR 验收。如果它帮你省下了一个下午，一颗 ⭐ 能让更多人找到它。</sub>
