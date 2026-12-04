---
name: qgis-cartography
description: 通过 QGIS MCP 连接器驱动本机 QGIS 制作专业地图——地形图、分位数人口热力图、专题图、A3 版面导出。当用户要求 QGIS 出图、制图、空间分析或处理地理数据时使用。需要本机运行 QGIS 并安装 qgis-mcp 插件。
---

# QGIS Cartography Skill

通过 MCP 工具（`mcp__qgis__*`）控制用户本机的 QGIS，一句话完成制图。

## 前置条件
1. 本机 QGIS 3.28+ 正在运行，qgis-mcp 插件的 socket 服务在 `localhost:9876`
2. MCP 客户端已接入 `qgis-mcp-server`（见 `connector/README.md`）
3. 先调 `ping` / `get_qgis_info` / `diagnose` 确认连通

## 工作流
1. **判断需求类型**：地形图 / 热力图 / 专题图 / 自由探索
2. **选 playbook**：从 `playbooks/` 读取最接近的现成脚本作为骨架（改地名/指标/数据源）
3. **取真实数据**：优先本地缓存 → DataV 行政区划（中国省/市/县边界）→ Overpass OSM（人口点/河流/POI）
4. **数据落地缓存**：大响应先用 curl 抓取存本地，再由脚本离线构建图层（避免网络波动拖垮执行）
5. **执行与修复**：用 `execute_code` 跑脚本（timeout 给足）；报错先查 `docs/AGENT_GUIDE.md` 的 API 陷阱清单
6. **交付**：导出 PDF/PNG/QGZ 三件套；用截图/OCR 验收，不合格继续迭代

## `execute_code` 标准调用模式
```python
exec(open("/path/to/playbook.py", encoding="utf-8").read())
```
脚本必须：静态导入齐全（用正则对比 used/imported）、版面名唯一（时间戳）、同名图层先清理。

## 制图要点（血泪教训）
- 精确分级用**分位数 + Discrete 色阶**（`QgsColorRampShader.Discrete`），不要连续渐变充数
- 热力点必须**密集**（几千个以上）+ 小核半径，否则出现“同心圆靶心”
- 省域内**零留白**：底色直接用最低级颜色
- 版面注册后遇同名会被删除 → 版面名加时间戳
- 详细清单见 `docs/AGENT_GUIDE.md`

## 数据源
- 行政区划：DataV `https://geo.datav.aliyun.com/areas_v3/bound/<adcode>.json`（`_full.json` 含下级行政区）
- OSM 数据：Overpass API（大响应按象限分片抓；`overpass-api.de` 必须带 User-Agent；POST 不支持断点续传，截断时用括号深度扫描抢救完整元素）
- DEM：AWS terrarium 瓦片
