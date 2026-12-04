# QGIS Cartography Skill

[English](README.md) | **简体中文**

> 一句话驱动 QGIS 出专业地图：地形图、分位数人口热力图、专题图、A3 版面——AI 写代码、沙盒执行、自检迭代。

一个 [Agent Skill](https://www.anthropic.com/news/skills) + 实战 playbook 库，通过 [qgis-mcp](https://github.com/nkarasiak/qgis-mcp) 连接器控制本机 QGIS。

```
你（任何 MCP 客户端：豆包/Claude/Cursor/WorkBuddy）
   │  自然语言需求
   ▼
Agent + 本 Skill（选 playbook / 写 PyQGIS / 自修复）
   │  MCP 工具（execute_code 等）
   ▼
qgis-mcp-server ──localhost:9876──> QGIS + 插件 ──> PDF / PNG / QGZ
```

## 效果示例

| 安徽省人口聚集热力图 | 杭州市地形图 |
|---|---|
| ![heatmap](assets/demo/anhui-population-heatmap.png) | ![terrain](assets/demo/hangzhou-terrain.png) |
| OSM 13,876 聚落点 · 核密度 · 分位数五级 · 左图右栏 | AWS DEM · 山影 · 200m 等高线 · 8 档地貌配色 |

## 仓库内容

| 路径 | 说明 |
|---|---|
| `SKILL.md` | Skill 入口（frontmatter + 工作流） |
| `playbooks/` | 实战脚本：地形图、分位数人口热力图、原任务模板与 SDK 参考 |
| `docs/AGENT_GUIDE.md` | QGIS API 陷阱清单与连接配置 |
| `connector/README.md` | 上游 MCP 连接器的安装与配置（**本仓库不含上游二进制**） |
| `SECURITY.md` | 安全策略与隐私说明（本地运行、无遥测、凭据处理） |

## 快速开始

1. 按 [`connector/README.md`](connector/README.md) 配置 QGIS 插件与 MCP 客户端
2. 把本仓库作为 Skill 加载到你的 Agent（Claude / WorkBuddy：放到 skills 目录即可）
3. 对 AI 说：`出一张杭州市地形图，跟安徽那张一样的规格`

## 许可与致谢

- 本仓库自有内容（Skill 文档、playbook 脚本、演示图）：**MIT**
- 上游 [qgis-mcp](https://github.com/nkarasiak/qgis-mcp)（MCP 服务端与 QGIS 插件）：**GPLv2**，版权归原作者 Nicolas Karasiak；本仓库**不分发**其二进制，请从其官方仓库获取
- 数据致谢：OpenStreetMap contributors（ODbL）、阿里云 DataV、AWS Terrain Tiles

发布前请阅读 [`NOTICE.md`](NOTICE.md)（第三方归属、数据准确性免责声明）与 [`SECURITY.md`](SECURITY.md)。
