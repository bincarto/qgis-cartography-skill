# Playbooks

可直接通过 `execute_code` 执行的完整制图脚本（改地名/指标即可复用）：

| 脚本 | 用途 |
|---|---|
| `hangzhou_terrain.py` | 地形图全流程（DEM→山影→等高线→A3） |
| `anhui_population_heatmap_v5.py` | 分位数五级人口热力图（左图右栏） |
| `terrain_map_source.py` | 原地形图任务模板（步骤闭包参考） |
| `sdk_helpers_source.py` | 高层制图 SDK 源码（图层/样式/版面帮手） |

调用方式：
```python
exec(open("/path/to/playbook.py", encoding="utf-8").read())
```
注意：脚本依赖本地缓存数据目录（`/tmp/automapper_data/`），首次使用需按 `docs/AGENT_GUIDE.md` 抓取数据。
