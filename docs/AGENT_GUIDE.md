# QGIS 制图 Agent 指南（给未来的自己）

## 连接
- QGIS 里装着 nkarasiak/qgis-mcp 插件（v0.15.3，socket 服务，默认 localhost:9876）
- 每次开 QGIS 后需在插件工具栏点一下启动服务（端口配置在工具栏下拉）
- MCP 配置：~/.workbuddy-ai/mcp.json → qgis 条目（uvx --from GitHub archive qgis-mcp-server）
- 优先调 `diagnose` 工具做全链路健康检查

## QGIS API 陷阱清单（血泪教训，写代码前过一遍）
1. QgsPrintLayout 没有 setPageSize() → 用 layout.pageCollection().page(0).setPageSize("A3", QgsLayoutItemPage.Portrait)
2. 版面元素顺序：addLayoutItem → attemptMove → attemptResize → **最后** setExtent（resize 会重置范围）
3. QgsLayoutItemMap 没有 addMapLayer → 用 m.setLayers([...])（列表首=底层）
4. QgsVectorLayer 范围用 extent()，不是 boundingBox()
5. 字段类型用 QVariant.String（不存在 QgsField.String）
6. 版面必须带父对象创建并 addLayout 进 layoutManager（无父对象会被 GC → "object has been deleted"）
7. 标注定位：QgsPalLayerSettings.Placement.OverPoint（嵌套枚举）
8. 3.44 是 Qt6：不要 import PyQt5（qgis.PyQt 是垫片）
9. 空图层数据统计会产出 NaN → JSON 序列化前清洗

## 成熟流程 playbook（terrain_map_source.py / sdk_helpers_source.py）
- 省市地形图全流程：AWS terrarium 瓦片 → numpy 解码 → gdal 裁剪/山影/等高线 → 分级配色 → A3 版面（含 34 省级行政区字典、省会坐标）
- 需要时读取该文件，把 build_steps 里的闭包展开为顺序脚本执行

## 历史产物（已清理入废纸篓，可还原）
安徽/安庆/阜阳/巢湖/淮河/皖北/长三角 等案例在 ~/.Trash/AutoMapper案例清理_20261024/
