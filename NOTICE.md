# NOTICE / 第三方归属与免责声明

## 本项目自有内容

`SKILL.md`、`README.md`、`docs/`、`playbooks/` 中的原创文档与脚本采用 **MIT License**（见 `LICENSE`）。

## 第三方组件与数据（重要）

| 组件 / 数据 | 许可 | 使用方式 |
|---|---|---|
| [qgis-mcp](https://github.com/nkarasiak/qgis-mcp)（MCP 服务端 + QGIS 插件），作者 Nicolas Karasiak | **GPLv2** | 本项目**不分发**其二进制，仅通过 `connector/README.md` 提供安装指引；本项目代码不修改、不链接其源码 |
| OpenStreetMap 数据（人口聚落点、河流、POI） | **ODbL** | 使用时须保留署名：`© OpenStreetMap contributors`；衍生数据库需遵守 ODbL 共享条款 |
| 阿里云 DataV 行政区划边界 | 以 DataV 服务条款为准 | 仅作示例底图，商用前请自行确认授权 |
| AWS Terrain Tiles（terrarium DEM） | AWS 开放数据 | 免费使用，示例脚本中按原协议访问 |
| QGIS / PyQGIS | GPLv2 | 脚本为调用方，通过 QGIS 官方 Python API 运行，不修改 QGIS 本体 |

如未来将本项目与 GPLv2 组件合并分发（例如把插件二进制打进发布包），整个分发包须按 **GPLv2** 授权——届时本项目 MIT 声明不再单独适用。

## 数据准确性免责声明

本项目脚本产出的地图与统计结果依赖第三方实时数据（OSM 标签、公开 DEM、行政区划边界）。人口数值多为 OSM 中记录的官方普查值，可能存在年份差异；核密度为相对强度示意，**不作为人口统计或规划决策依据**。

## 发布者声明模板（可按需修改放入 README 或 Release Notes）

> 本项目为个人学习与实验性质的开源作品，采用 MIT 许可。项目复用 qgis-mcp（GPLv2，版权归原作者）作为连接层，不包含其二进制；地图数据来自 OpenStreetMap（ODbL）、阿里云 DataV 与 AWS Terrain Tiles，版权归各自权利人。作者不对数据准确性、完整性或特定用途适用性作任何保证。使用本项目即表示你已阅读并同意上述条款。
