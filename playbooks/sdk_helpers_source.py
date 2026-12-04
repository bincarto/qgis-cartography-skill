# -*- coding: utf-8 -*-
"""沙盒制图 SDK：给 AI 用的高层制图函数 + 真实数据通道。

设计目标：让模型只写「数据 + 调用」，把 PyQGIS 的 API 陷阱全部封装在内部。
所有函数都在 coder.run_code 的命名空间中注入。
"""
import os
import time

from qgis.core import (
    QgsCoordinateReferenceSystem,
    QgsFeature,
    QgsGeometry,
    QgsLayoutExporter,
    QgsLayoutItemLabel,
    QgsLayoutItemLegend,
    QgsLayoutItemMap,
    QgsLayoutItemPage,
    QgsLayoutItemScaleBar,
    QgsLayoutPoint,
    QgsLayoutSize,
    QgsMarkerLineSymbolLayer,
    QgsMarkerSymbol,
    QgsPalLayerSettings,
    QgsPointXY,
    QgsPrintLayout,
    QgsProject,
    QgsRectangle,
    QgsSimpleMarkerSymbolLayer,
    QgsSingleSymbolRenderer,
    QgsTextBufferSettings,
    QgsUnitTypes,
    QgsVectorLayer,
    QgsVectorLayerSimpleLabeling,
    QgsFillSymbol,
    QgsLineSymbol,
)
from qgis.PyQt.QtGui import QColor, QFont

MM = QgsUnitTypes.LayoutMillimeters


def _download(url, dest, timeout=90):
    import urllib.request as _ur
    req = _ur.Request(url, headers={"User-Agent": "AutoMapper-Agent/0.1"})
    with _ur.urlopen(req, timeout=timeout) as r, open(dest, "wb") as f:
        while True:
            chunk = r.read(1 << 16)
            if not chunk:
                break
            f.write(chunk)
    return dest


def _pairs(points):
    """容忍 [(x,y),...] 或 [x1,y1,x2,y2,...] 两种写法。"""
    if points and not isinstance(points[0], (int, float, tuple, list)):
        return [(float(points[i]), float(points[i + 1]))
                for i in range(0, len(points) - 1, 2)]
    return [(float(x), float(y)) for x, y in points]


def _qcolor(c, default="#666666"):
    col = QColor(c) if c else QColor(default)
    return col if col.isValid() else QColor(default)


# ---------------- 图层与样式 ----------------

def make_memory_layer(name, geom="point", fields=(("name", "string"),)):
    """创建内存图层。geom: point / line / polygon；fields: ((字段名, 类型), ...)"""
    uri = {"point": "Point", "line": "LineString", "polygon": "Polygon"}[geom]
    parts = ["crs=EPSG:4326"] + ["field={}:{}".format(n, t) for n, t in fields]
    layer = QgsVectorLayer("{}?{}".format(uri, "&".join(parts)), str(name), "memory")
    QgsProject.instance().addMapLayer(layer)
    return layer


def add_points(layer, items):
    """items: [(名称, 经度, 纬度), ...]，属性按字段顺序取元组元素"""
    feats = []
    for it in items:
        f = QgsFeature(layer.fields())
        f.setAttributes([v for v in it])
        f.setGeometry(QgsGeometry.fromPointXY(QgsPointXY(float(it[1]), float(it[2]))))
        feats.append(f)
    layer.dataProvider().addFeatures(feats)
    layer.updateExtents()
    return len(feats)


def add_polyline(layer, points, attrs=()):
    f = QgsFeature(layer.fields())
    if attrs:
        f.setAttributes(list(attrs))
    f.setGeometry(QgsGeometry.fromPolylineXY([QgsPointXY(x, y) for x, y in _pairs(points)]))
    layer.dataProvider().addFeature(f)
    layer.updateExtents()
    return f


def add_polygon(layer, points, attrs=()):
    f = QgsFeature(layer.fields())
    if attrs:
        f.setAttributes(list(attrs))
    f.setGeometry(QgsGeometry.fromPolygonXY([[QgsPointXY(x, y) for x, y in _pairs(points)]]))
    layer.dataProvider().addFeature(f)
    layer.updateExtents()
    return f


def set_point_style(layer, shape="circle", color="#e24b4a", size=6.0, outline="#8b1a1a"):
    sym = QgsMarkerSymbol.createSimple({
        "name": shape, "size": str(size),
        "color": _qcolor(color).name(), "outline_color": _qcolor(outline).name(),
        "outline_width": "0.3"})
    layer.setRenderer(QgsSingleSymbolRenderer(sym))
    layer.triggerRepaint()
    return sym


def set_line_style(layer, color="#1f5fa5", width=0.7, dash=False, arrow=False):
    sym = QgsLineSymbol.createSimple({
        "color": _qcolor(color).name(), "width": str(width),
        "line_style": "dash" if dash else "solid"})
    if arrow:
        try:
            ml = QgsMarkerLineSymbolLayer(True)
            ml.setPlacement(QgsMarkerLineSymbolLayer.LastVertex)
            sub = QgsSimpleMarkerSymbolLayer()
            sub.setShape(QgsSimpleMarkerSymbolLayer.Arrow)
            sub.setSize(3.0)
            sub.setColor(_qcolor(color))
            ml.setSubSymbol(sub)
            sym.appendSymbolLayer(ml)
        except Exception:  # noqa: BLE001
            pass
    layer.setRenderer(QgsSingleSymbolRenderer(sym))
    layer.triggerRepaint()
    return sym


def set_fill_style(layer, fill="#bfe3f5", outline="#2b6ca3", outline_width=0.5):
    sym = QgsFillSymbol.createSimple({
        "color": _qcolor(fill).name(),
        "outline_color": _qcolor(outline).name(),
        "outline_width": str(outline_width)})
    layer.setRenderer(QgsSingleSymbolRenderer(sym))
    layer.triggerRepaint()
    return sym


def label_layer(layer, field="name", size=10, color="#333333", bold=False):
    pal = QgsPalLayerSettings()
    pal.fieldName = str(field)
    pal.placement = QgsPalLayerSettings.Placement.OverPoint
    fmt = pal.format()
    f = QFont("PingFang SC", int(size))
    f.setBold(bool(bold))
    fmt.setFont(f)
    fmt.setColor(_qcolor(color))
    buf = QgsTextBufferSettings()
    buf.setEnabled(True)
    buf.setSize(1.2)
    buf.setColor(QColor(255, 255, 255, 230))
    fmt.setBuffer(buf)
    pal.setFormat(fmt)
    layer.setLabeling(QgsVectorLayerSimpleLabeling(pal))
    layer.setLabelsEnabled(True)
    layer.triggerRepaint()
    return layer


# ---------------- 版面 ----------------

def make_layout(name="AI 版面"):
    """创建 A3 竖版并注册到工程（顺序：先设纸张、后注册，避免对象被回收）。"""
    layout = QgsPrintLayout(QgsProject.instance())
    layout.initializeDefaults()
    layout.setName(str(name or "AI 版面"))
    layout.pageCollection().page(0).setPageSize("A3", QgsLayoutItemPage.Portrait)
    QgsProject.instance().layoutManager().addLayout(layout)
    return layout


def add_map(layout, rect=(15, 40, 200, 250), extent=None, crs="EPSG:4326", layers=None):
    """rect=(x, y, 宽, 高) 毫米；extent=(xmin, ymin, xmax, ymax) 经纬度；
    layers=要放进地图的图层列表。返回地图项。"""
    m = QgsLayoutItemMap(layout)
    layout.addLayoutItem(m)
    x, y, w, h = rect
    m.attemptMove(QgsLayoutPoint(x, y, MM))
    m.attemptResize(QgsLayoutSize(w, h, MM))
    m.setCrs(QgsCoordinateReferenceSystem(crs))
    if layers:
        m.setLayers(list(layers))
    if extent:
        m.setExtent(QgsRectangle(*[float(v) for v in extent]))
    m.setFrameEnabled(True)
    return m


def add_title(layout, text, rect=(15, 12, 267, 16), size=22, bold=True, color="#222222"):
    t = QgsLayoutItemLabel(layout)
    t.setText(str(text))
    f = QFont("PingFang SC", int(size))
    f.setBold(bool(bold))
    t.setFont(f)
    t.setFontColor(_qcolor(color))
    layout.addLayoutItem(t)
    t.attemptMove(QgsLayoutPoint(rect[0], rect[1], MM))
    t.attemptResize(QgsLayoutSize(rect[2], rect[3], MM))
    return t


def add_text(layout, text, rect=(15, 30, 267, 8), size=9, color="#666666"):
    return add_title(layout, text, rect=rect, size=size, bold=False, color=color)


def add_legend(layout, map_item, point=(222, 40), title="图 例"):
    lg = QgsLayoutItemLegend(layout)
    lg.setTitle(str(title))
    lg.setLinkedMap(map_item)
    try:
        lg.setColumnCount(1)
    except Exception:  # noqa: BLE001
        pass
    layout.addLayoutItem(lg)
    lg.attemptMove(QgsLayoutPoint(point[0], point[1], MM))
    return lg


def add_scalebar(layout, map_item, point=(15, 300)):
    sb = QgsLayoutItemScaleBar(layout)
    sb.setStyle("Single Box")
    sb.setLinkedMap(map_item)
    try:
        sb.applyDefaultSize()
        sb.setUnits(QgsUnitTypes.DistanceKilometers)
        sb.setUnitLabel("km")
    except Exception:  # noqa: BLE001
        pass
    layout.addLayoutItem(sb)
    sb.attemptMove(QgsLayoutPoint(point[0], point[1], MM))
    return sb


def export_layout(layout, name, out_dir):
    """导出 PDF(300dpi)/PNG(200dpi) 并保存工程，返回文件路径列表。"""
    os.makedirs(out_dir, exist_ok=True)
    ex = QgsLayoutExporter(layout)
    pdf = os.path.join(out_dir, "{}.pdf".format(name))
    ps = QgsLayoutExporter.PdfExportSettings()
    ps.dpi = 300
    ex.exportToPdf(pdf, ps)
    png = os.path.join(out_dir, "{}.png".format(name))
    ims = QgsLayoutExporter.ImageExportSettings()
    ims.dpi = 200
    ex.exportToImage(png, ims)
    qgz = os.path.join(out_dir, "{}.qgz".format(name))
    QgsProject.instance().write(qgz)
    return [p for p in (pdf, png, qgz) if os.path.exists(p)]


# ---------------- 真实数据通道 ----------------

_OVERPASS_ENDPOINTS = [
    "https://overpass-api.de/api/interpreter",
    "https://overpass.kumi.systems/api/interpreter",
    "https://overpass.private.coffee/api/interpreter",
]


def _overpass(query, timeout=170):
    import json as _json
    import urllib.parse as _up
    import urllib.request as _ur
    body = "data=" + _up.quote(query)
    last = None
    for ep in _OVERPASS_ENDPOINTS:
        try:
            req = _ur.Request(ep, data=body.encode("utf-8"), headers={
                "Content-Type": "application/x-www-form-urlencoded",
                "User-Agent": "AutoMapper-Agent/0.1"})
            with _ur.urlopen(req, timeout=timeout) as r:
                return _json.loads(r.read().decode("utf-8"))
        except Exception as e:  # noqa: BLE001
            last = e
    raise RuntimeError("Overpass 数据服务不可用: {}".format(last))


def _assemble_rings(outers):
    """把多条开放的 way 段按端点拼接成闭合环。"""
    rings = []
    pool = list(outers)
    while pool:
        ring = pool.pop(0)
        changed = True
        while changed and pool:
            changed = False
            for i, s2 in enumerate(pool):
                if ring[-1] == s2[0]:
                    ring = ring + s2[1:]
                elif ring[-1] == s2[-1]:
                    ring = ring + s2[::-1][1:]
                elif ring[0] == s2[-1]:
                    ring = s2[:-1] + ring
                elif ring[0] == s2[0]:
                    ring = s2[::-1][:-1] + ring
                else:
                    continue
                pool.pop(i)
                changed = True
        rings.append(ring)
    return rings


def load_admin_boundary(name):
    """按名称加载任意中国行政区划边界（省/地级市/区县均可，如 巢湖市）。
    返回 (图层, bbox=(西, 南, 东, 北))。图层已加入工程。"""
    import json as _json
    cache = "/tmp/automapper_datav_all.json"
    if not os.path.exists(cache):
        _download("https://geo.datav.aliyun.com/areas_v3/bound/all.json",
                  cache, timeout=90)
    with open(cache, encoding="utf-8") as f:
        data = _json.load(f)
    items = data if isinstance(data, list) else data.get("features", [])
    core = str(name).replace("省", "").replace("市", "").replace("地区", "").strip()
    adcode, real_name = "", ""
    for it in items:
        props = it.get("properties", it) if isinstance(it, dict) else {}
        nm = str(props.get("name", it.get("name", "") if isinstance(it, dict) else ""))
        ac = str(props.get("adcode", it.get("adcode", "") if isinstance(it, dict) else ""))
        if not nm:
            continue
        if nm == str(name) or nm.replace("省", "").replace("市", "") == core:
            adcode, real_name = ac, nm
            break
    if not adcode:
        for it in items:
            props = it.get("properties", it) if isinstance(it, dict) else {}
            nm = str(props.get("name", ""))
            if core and core in nm:
                adcode = str(props.get("adcode", ""))
                real_name = nm
                break
    if not adcode:
        raise RuntimeError("DataV 中找不到行政区「{}」".format(name))
    bpath = os.path.join("/tmp", "boundary_{}.geojson".format(adcode))
    _download("https://geo.datav.aliyun.com/areas_v3/bound/{}.json".format(adcode),
              bpath, timeout=60)
    layer = QgsVectorLayer(bpath, "{}界".format(real_name), "ogr")
    if not layer.isValid():
        raise RuntimeError("边界数据无效: {}".format(adcode))
    bnd_sym = QgsFillSymbol.createSimple({"color": "0,0,0,0",
                                          "outline_color": "90,60,40",
                                          "outline_width": "0.6"})
    layer.setRenderer(QgsSingleSymbolRenderer(bnd_sym))
    QgsProject.instance().addMapLayer(layer)
    with open(bpath, encoding="utf-8") as f:
        gj = _json.load(f)
    xs, ys = [], []
    for ft in gj.get("features", []):
        g = ft.get("geometry") or {}
        polys = (g.get("coordinates") if g.get("type") == "MultiPolygon"
                 else [g.get("coordinates")] if g.get("type") == "Polygon" else [])
        for poly in polys or []:
            for ring in poly or []:
                for x, y in ring:
                    xs.append(x)
                    ys.append(y)
    if not xs:
        raise RuntimeError("边界坐标为空")
    return layer, (min(xs), min(ys), max(xs), max(ys))


def fetch_osm_water(bbox, name_contains=None):
    """下载真实水体与河流（OpenStreetMap，分三个轻查询，部分失败不影响整体）。
    bbox=(西, 南, 东, 北)；name_contains 传已知水体名（如 "巢湖"）可大幅加速关系查询。
    返回 (湖泊面图层, 河流线图层)，已加入工程并配好蓝色系样式。"""
    w, s, e, n = bbox
    lakes_rings = []
    rivers = []
    bb = "{},{},{},{}".format(s, w, n, e)

    try:  # 1) 小水体（封闭 way，快）
        q = '[out:json][timeout:110];way["natural"="water"]({});out geom;'.format(bb)
        for el in _overpass(q, timeout=140).get("elements", []):
            if el.get("type") == "way" and el.get("geometry"):
                pts = [(p["lon"], p["lat"]) for p in el["geometry"]]
                if len(pts) >= 4 and pts[0] == pts[-1]:
                    lakes_rings.append(pts)
    except Exception as e:  # noqa: BLE001
        log("小水体查询失败: {}".format(e))

    try:  # 2) 大水体关系（按名过滤则快）
        namef = '["name"~"{}"]'.format(name_contains) if name_contains else ""
        q = '[out:json][timeout:150];relation["natural"="water"]{}({});out geom;'.format(namef, bb)
        for el in _overpass(q, timeout=170).get("elements", []):
            if el.get("type") != "relation":
                continue
            segs = [[(p["lon"], p["lat"]) for p in m["geometry"]]
                    for m in el.get("members", [])
                    if m.get("role") == "outer" and m.get("type") == "way" and m.get("geometry")]
            for ring in _assemble_rings(segs):
                if len(ring) >= 4:
                    lakes_rings.append(ring)
    except Exception as e:  # noqa: BLE001
        log("大水体关系查询失败: {}".format(e))

    try:  # 3) 干流（仅 river，避开海量小溪）
        q = '[out:json][timeout:110];way["waterway"="river"]({});out geom;'.format(bb)
        for el in _overpass(q, timeout=140).get("elements", []):
            if el.get("type") == "way" and el.get("geometry"):
                pts = [(p["lon"], p["lat"]) for p in el["geometry"]]
                rivers.append((pts, (el.get("tags") or {}).get("name", "river")))
    except Exception as e:  # noqa: BLE001
        log("河流查询失败: {}".format(e))

    if not lakes_rings and not rivers:
        raise RuntimeError("该范围内未找到水体数据，请扩大范围或稍后重试")

    lake_layer = QgsVectorLayer("Polygon?crs=EPSG:4326&field=name:string",
                                "水体", "memory")
    feats = []
    for ring in lakes_rings:
        f = QgsFeature(lake_layer.fields())
        f.setGeometry(QgsGeometry.fromPolygonXY(
            [[QgsPointXY(x, y) for x, y in ring]]))
        feats.append(f)
    lake_layer.dataProvider().addFeatures(feats)
    lake_layer.updateExtents()
    lake_layer.setRenderer(QgsSingleSymbolRenderer(
        QgsFillSymbol.createSimple({"color": "#A8D3E8", "outline_color": "#2B6CA3",
                                    "outline_width": "0.4"})))
    QgsProject.instance().addMapLayer(lake_layer)

    river_layer = QgsVectorLayer("LineString?crs=EPSG:4326&field=kind:string",
                                 "河流", "memory")
    rf = []
    for pts, kind in rivers:
        f = QgsFeature(river_layer.fields())
        f.setAttributes([kind])
        f.setGeometry(QgsGeometry.fromPolylineXY([QgsPointXY(x, y) for x, y in pts]))
        rf.append(f)
    river_layer.dataProvider().addFeatures(rf)
    river_layer.updateExtents()
    river_layer.setRenderer(QgsSingleSymbolRenderer(
        QgsLineSymbol.createSimple({"color": "#1F5FA5", "width": "0.5"})))
    QgsProject.instance().addMapLayer(river_layer)
    return lake_layer, river_layer


def fetch_osm_places(bbox, min_rank=None):
    """下载真实城镇点（OpenStreetMap place=city/town）。返回点图层（含 name），已加入工程。"""
    w, s, e, n = bbox
    q = ("[out:json][timeout:60];"
         "node[\"place\"~\"city|town\"]({},{},{},{});out;").format(s, w, n, e)
    data = _overpass(q)
    layer = QgsVectorLayer("Point?crs=EPSG:4326&field=name:string",
                           "城镇", "memory")
    feats = []
    for el in data.get("elements", []):
        nm = (el.get("tags") or {}).get("name")
        if not nm:
            continue
        f = QgsFeature(layer.fields())
        f.setAttributes([nm])
        f.setGeometry(QgsGeometry.fromPointXY(QgsPointXY(el["lon"], el["lat"])))
        feats.append(f)
    layer.dataProvider().addFeatures(feats)
    layer.updateExtents()
    sym = QgsMarkerSymbol.createSimple({"name": "circle", "color": "#444444",
                                        "outline_color": "#ffffff", "size": "3"})
    layer.setRenderer(QgsSingleSymbolRenderer(sym))
    pal = QgsPalLayerSettings()
    pal.fieldName = "name"
    pal.placement = QgsPalLayerSettings.Placement.OverPoint
    fmt = pal.format()
    fmt.setFont(QFont("PingFang SC", 8))
    fmt.setColor(QColor("#333333"))
    buf = QgsTextBufferSettings()
    buf.setEnabled(True)
    buf.setSize(1.0)
    buf.setColor(QColor(255, 255, 255, 220))
    fmt.setBuffer(buf)
    pal.setFormat(fmt)
    layer.setLabeling(QgsVectorLayerSimpleLabeling(pal))
    layer.setLabelsEnabled(True)
    QgsProject.instance().addMapLayer(layer)
    return layer


def fetch_osm_green(bbox):
    """下载真实城市绿地（OpenStreetMap：草地/森林/公园/林地）。返回绿地面图层，已加入工程。"""
    w, s, e, n = bbox
    q = ("[out:json][timeout:120];("
         "way[\"landuse\"~\"grass|meadow|forest\"]({},{},{},{});"
         "way[\"natural\"~\"wood|scrub\"]({},{},{},{});"
         "way[\"leisure\"=\"park\"]({},{},{},{});"
         ");out geom;").format(s, w, n, e, s, w, n, e, s, w, n, e)
    data = _overpass(q)
    polys = []
    for el in data.get("elements", []):
        if el.get("type") == "way" and el.get("geometry"):
            pts = [(p["lon"], p["lat"]) for p in el["geometry"]]
            if len(pts) >= 4 and pts[0] == pts[-1]:
                kind = (el.get("tags") or {}).get("landuse") or (el.get("tags") or {}).get("natural") or "park"
                polys.append((pts, kind))
        elif el.get("type") == "relation":
            segs = [[(p["lon"], p["lat"]) for p in m["geometry"]]
                    for m in el.get("members", [])
                    if m.get("role") == "outer" and m.get("type") == "way" and m.get("geometry")]
            kind = (el.get("tags") or {}).get("landuse") or (el.get("tags") or {}).get("natural") or "park"
            for ring in _assemble_rings(segs):
                if len(ring) >= 4:
                    polys.append((ring, kind))
    if not polys:
        raise RuntimeError("该范围内未找到绿地数据")
    layer = QgsVectorLayer("Polygon?crs=EPSG:4326&field=kind:string",
                           "城市绿地", "memory")
    feats = []
    cats = {"forest": "#2E7D32", "wood": "#2E7D32", "grass": "#7CC47F",
            "meadow": "#7CC47F", "park": "#66BB6A"}
    for pts, kind in polys:
        f = QgsFeature(layer.fields())
        f.setAttributes([str(kind)])
        f.setGeometry(QgsGeometry.fromPolygonXY([[QgsPointXY(x, y) for x, y in pts]]))
        feats.append(f)
    layer.dataProvider().addFeatures(feats)
    layer.updateExtents()
    sym = QgsFillSymbol.createSimple({"color": "#7CC47F", "outline_color": "#4E9A51",
                                      "outline_width": "0.2"})
    layer.setRenderer(QgsSingleSymbolRenderer(sym))
    QgsProject.instance().addMapLayer(layer)
    return layer
