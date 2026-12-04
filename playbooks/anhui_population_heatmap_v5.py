# -*- coding: utf-8 -*-
"""安徽省人口聚集热力图 · v5（对标专业分析图版）

参考配方：分位数五级离散色阶（浅蓝灰→淡粉→玫红→红→深红）+ 左图右栏
（侧栏含关键指标/五分位图例/数据源）+ 红色标线标题 + 省域底图（16 市名坐标）。
数据：OSM 416 带人口标签聚落点（本地缓存）+ DataV 行政区划。
通过 qgis-mcp execute_code 执行：exec(open(本文件).read())
"""
import json
import math
import os
import time
import urllib.request

import numpy as np
import processing
from osgeo import gdal
from processing.core.Processing import Processing
from qgis.core import (
    QgsApplication,
    QgsColorRampShader,
    QgsCoordinateReferenceSystem,
    QgsCoordinateTransform,
    QgsFeature,
    QgsFillSymbol,
    QgsGeometry,
    QgsLayoutExporter,
    QgsLayoutItemLabel,
    QgsLayoutItemLegend,
    QgsLayoutItemMap,
    QgsLayoutItemPage,
    QgsLayoutItemPicture,
    QgsLayoutItemScaleBar,
    QgsLayoutItemShape,
    QgsLayoutPoint,
    QgsLayoutSize,
    QgsLineSymbol,
    QgsMarkerSymbol,
    QgsPalLayerSettings,
    QgsPointXY,
    QgsPrintLayout,
    QgsProject,
    QgsRasterLayer,
    QgsRasterShader,
    QgsRectangle,
    QgsSingleBandPseudoColorRenderer,
    QgsSingleSymbolRenderer,
    QgsTextBufferSettings,
    QgsUnitTypes,
    QgsVectorLayer,
    QgsVectorLayerSimpleLabeling,
    Qgis,
)
from qgis.PyQt.QtCore import QRectF
from qgis.PyQt.QtGui import QColor, QFont
from qgis.PyQt.QtCore import QRectF

gdal.UseExceptions()

OUT_DIR = os.path.expanduser("~/Documents/AutoMapper输出")
os.makedirs(OUT_DIR, exist_ok=True)
TITLE = "安徽省人口聚集热力图"
DATA = "/tmp/automapper_data"


def log(msg):
    print(msg, flush=True)


def _download(url, dest, timeout=90):
    req = urllib.request.Request(url, headers={"User-Agent": "AutoMapper-Agent/0.1"})
    with urllib.request.urlopen(req, timeout=timeout) as r, open(dest, "wb") as f:
        while True:
            chunk = r.read(1 << 16)
            if not chunk:
                break
            f.write(chunk)
    return dest


proj = QgsProject.instance()
_PREFIX = ("邻省", "河流水系", "安徽省界", "省域底色", "市界", "市名",
           "人口点", "热力面", "城市规模", "主要城市",
           "江苏省界", "浙江省界", "山东省界", "河南省界", "湖北省界", "江西省界")
for _l in list(proj.mapLayers().values()):
    if _l.name().startswith(_PREFIX):
        proj.removeMapLayer(_l.id())
for lay in list(proj.layoutManager().layouts()):
    if lay.name().startswith(TITLE):
        proj.layoutManager().removeLayout(lay)

# ---------- 1) 底图：省界 + 邻省 + 底色 ----------
log("① 底图图层")
prov_path = os.path.join(DATA, "anhui_boundary.json")
if not os.path.exists(prov_path):
    _download("https://geo.datav.aliyun.com/areas_v3/bound/340000.json", prov_path, timeout=60)
prov = QgsVectorLayer(prov_path, "安徽省界", "ogr")
prov.setRenderer(QgsSingleSymbolRenderer(QgsFillSymbol.createSimple(
    {"color": "0,0,0,0", "outline_color": "#4A3524", "outline_width": "1.0"})))
proj.addMapLayer(prov)
with open(prov_path, encoding="utf-8") as f:
    gj = json.load(f)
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
bbox = (min(xs), min(ys), max(xs), max(ys))
prov_geom = list(prov.getFeatures())[0].geometry()

nb_layers = []  # 用户要求：不放其他省份

fill_lyr = QgsVectorLayer(prov_path, "省域底色", "ogr")
fill_lyr.setRenderer(QgsSingleSymbolRenderer(QgsFillSymbol.createSimple(
    {"color": "#DCE6EC", "outline_color": "0,0,0,0", "outline_width": "0"})))
proj.addMapLayer(fill_lyr)

# ---------- 2) （河流水系已按要求移除）----------

# ---------- 3) 16 市界 + 市名（全部城市，含坐标） ----------
log("③ 16 市界与市名")
dist_path = os.path.join(DATA, "anhui_dist_full.json")
if not os.path.exists(dist_path):
    _download("https://geo.datav.aliyun.com/areas_v3/bound/340000_full.json",
              dist_path, timeout=60)
dist_lyr = QgsVectorLayer(dist_path, "市界", "ogr")
dist_lyr.setRenderer(QgsSingleSymbolRenderer(QgsFillSymbol.createSimple(
    {"color": "0,0,0,0", "outline_color": "#FFFFFF", "outline_width": "0.4"})))
proj.addMapLayer(dist_lyr)
city_lbl = QgsVectorLayer("Point?crs=EPSG:4326&field=name:string", "市名", "memory")
cpf = city_lbl.dataProvider()
dist_centroids = {}
for ft in dist_lyr.getFeatures():
    nm = str(ft["name"])
    c = ft.geometry().centroid().asPoint()
    dist_centroids[nm] = (c.x(), c.y())
    f = QgsFeature(city_lbl.fields())
    f.setAttributes([nm])
    f.setGeometry(ft.geometry().centroid())
    cpf.addFeature(f)
city_lbl.updateExtents()
pal_c = QgsPalLayerSettings()
pal_c.fieldName = "name"
pal_c.placement = QgsPalLayerSettings.Placement.OverPoint
fmt_c = pal_c.format()
fmt_c.setFont(QFont("PingFang SC", 9, QFont.DemiBold))
fmt_c.setColor(QColor("#3D3225"))
buf_c = QgsTextBufferSettings()
buf_c.setEnabled(True)
buf_c.setSize(1.4)
buf_c.setColor(QColor(255, 255, 255, 240))
fmt_c.setBuffer(buf_c)
pal_c.setFormat(fmt_c)
city_lbl.setLabeling(QgsVectorLayerSimpleLabeling(pal_c))
city_lbl.setLabelsEnabled(True)
proj.addMapLayer(city_lbl)
log("市名坐标: {}".format("、".join("{}({:.2f},{:.2f})".format(k, *v)
                                for k, v in list(dist_centroids.items())[:4]) + " …"))

# ---------- 4) 人口点（416 聚落点，省内过滤 → 3857） ----------
log("④ 全量聚落点（四象限合并，省内过滤）")
import glob as _glob
raw_els = []
for f in sorted(_glob.glob(os.path.join(DATA, "places_*.json"))):
    try:
        d = json.load(open(f, encoding="utf-8"))
        raw_els.extend(d.get("elements", []))
    except Exception as e:
        log("跳过 {}: {}".format(os.path.basename(f), e))
xf = QgsCoordinateTransform(QgsCoordinateReferenceSystem("EPSG:4326"),
                            QgsCoordinateReferenceSystem("EPSG:3857"), proj)
pop3857 = QgsVectorLayer(
    "Point?crs=EPSG:3857&field=name:string&field=population:integer&field=wpop:real",
    "人口点3857", "memory")
feats3857 = []
city_data = []
for el in raw_els:
    if el.get("type") != "node":
        continue
    tags = el.get("tags") or {}
    name = tags.get("name") or ""
    rawv = str(tags.get("population", "")).strip()
    pop = int(rawv) if rawv.isdigit() else 0
    pt = QgsGeometry.fromPointXY(QgsPointXY(float(el["lon"]), float(el["lat"])))
    if not prov_geom.contains(pt):
        continue
    w = float(pop) ** 0.5 if pop > 0 else 1.0
    f = QgsFeature(pop3857.fields())
    f.setAttributes([name, pop, w])
    f.setGeometry(QgsGeometry.fromPointXY(xf.transform(QgsPointXY(
        float(el["lon"]), float(el["lat"])))))
    feats3857.append(f)
    if pop > 0:
        city_data.append({"name": name, "pop": pop,
                          "lon": float(el["lon"]), "lat": float(el["lat"])})
pop3857.dataProvider().addFeatures(feats3857)
pop3857.updateExtents()
proj.addMapLayer(pop3857)
log("省内聚落点: {} 个（其中带人口标签 {} 个）".format(len(feats3857), len(city_data)))
if len(feats3857) < 1000:
    raise RuntimeError("聚落点过少")

# ---------- 5) 核密度面 ----------
log("⑤ 核密度面（250m 像元 / 25km 核 / 人口开方加权）")
Processing.initialize()
heat_alg = None
for a in QgsApplication.processingRegistry().algorithms():
    if "heatmap" in a.id().lower():
        heat_alg = a.id()
        break
heat_tif = os.path.join(DATA, "anhui_heat_v5_3857.tif")
alg = QgsApplication.processingRegistry().algorithmById(heat_alg)
pnames = [d.name() for d in alg.parameterDefinitions()]
params = {"RADIUS": 8000, "PIXEL_SIZE": 200, "INPUT": pop3857}
if "WEIGHT_FIELD" in pnames:
    params["WEIGHT_FIELD"] = "wpop"
params["OUTPUT"] = heat_tif
res = processing.run(heat_alg, params)
heat_tif = res.get("OUTPUT", heat_tif)
log("核密度面完成: {}".format(heat_tif))

heat_4326 = os.path.join(DATA, "anhui_heat_v5_4326.tif")
gdal.Warp(heat_4326, heat_tif, format="GTiff",
          cutlineDSName=prov_path, cropToCutline=True,
          dstNodata=0, dstSRS="EPSG:4326")

heat_lyr = QgsRasterLayer(heat_4326, "热力面")
if not heat_lyr.isValid():
    raise RuntimeError("热力面无效")
proj.addMapLayer(heat_lyr)

# ---------- 6) 分位数五级离散色阶 ----------
log("⑥ 分位数五级离散色阶")
ds = gdal.Open(heat_4326)
arr = ds.GetRasterBand(1).ReadAsArray().astype("float32")
valid = arr[arr > 0]
q20, q40, q60, q80 = np.percentile(valid, [20, 40, 60, 80])
maxv = float(valid.max())
meanv = float(valid.mean())
log("五分位: q20={:.2f} q40={:.2f} q60={:.2f} q80={:.2f} max={:.2f}".format(
    q20, q40, q60, q80, maxv))

CLASS_COLORS = ["#DCE6EC", "#F3E0D6", "#E3A996", "#BF4B3B", "#7E1F17"]
CLASS_LABELS = ["1 级: KDE = 0", "2 级: KDE < {:.0f}".format(q20),
                "3 级: {:.0f} ≤ KDE < {:.0f}".format(q20, q40),
                "4 级: {:.0f} ≤ KDE < {:.0f}".format(q40, q60),
                "5 级: KDE ≥ {:.0f}".format(q80)]
shader = QgsRasterShader()
ramp_shader = QgsColorRampShader()
ramp_shader.setColorRampType(QgsColorRampShader.Discrete)
items = []
bounds = [q20, q40, q60, q80, 1e12]
for i, (b, color, label) in enumerate(zip(bounds, CLASS_COLORS, CLASS_LABELS)):
    items.append(QgsColorRampShader.ColorRampItem(b, QColor(color), label))
ramp_shader.setColorRampItemList(items)
shader.setRasterShaderFunction(ramp_shader)
heat_lyr.setRenderer(QgsSingleBandPseudoColorRenderer(heat_lyr.dataProvider(), 1, shader))
heat_lyr.setOpacity(0.92)
heat_lyr.triggerRepaint()

# ---------- 7) A3 版面：左图右栏 ----------
log("⑦ A3 版面（左图右栏）")
LAYOUT_NAME = "{} A3 · {}".format(TITLE, time.strftime("%H%M%S"))
layout = QgsPrintLayout(QgsProject.instance())
layout.initializeDefaults()
layout.setName(LAYOUT_NAME)
layout.pageCollection().page(0).setPageSize("A3", QgsLayoutItemPage.Portrait)
QgsProject.instance().layoutManager().addLayout(layout)
mm = QgsUnitTypes.LayoutMillimeters

bar = QgsLayoutItemShape(layout)
bar.setRect(QRectF(0, 0, 3, 14))
bar.attemptMove(QgsLayoutPoint(12, 9, mm))
bar.attemptResize(QgsLayoutSize(3, 14, mm))
bar.setSymbol(QgsFillSymbol.createSimple({"color": "#B2182B", "outline_color": "0,0,0,0"}))
layout.addLayoutItem(bar)

t = QgsLayoutItemLabel(layout)
t.setText(TITLE)
tf = QFont("PingFang SC", 20)
tf.setBold(True)
t.setFont(tf)
t.setFontColor(QColor("#1A1A1A"))
layout.addLayoutItem(t)
t.attemptMove(QgsLayoutPoint(18, 8, mm))
t.attemptResize(QgsLayoutSize(240, 15, mm))
st = QgsLayoutItemLabel(layout)
st.setText("OSM 聚落密度核估计 · {:,} 个聚落点 · 8 km 核 · 200 m 像元 · 分位数五级".format(len(feats3857)))
st.setFont(QFont("Helvetica", 9))
st.setFontColor(QColor("#777777"))
layout.addLayoutItem(st)
st.attemptMove(QgsLayoutPoint(18, 24, mm))
st.attemptResize(QgsLayoutSize(240, 6, mm))

m = QgsLayoutItemMap(layout)
layout.addLayoutItem(m)
m.attemptMove(QgsLayoutPoint(12, 34, mm))
m.attemptResize(QgsLayoutSize(178, 268, mm))
m.setCrs(QgsCoordinateReferenceSystem("EPSG:4326"))
m.setExtent(QgsRectangle(bbox[0] - 0.08, bbox[1] - 0.08, bbox[2] + 0.08, bbox[3] + 0.08))
m.setBackgroundColor(QColor("#EDF0F2"))
order = [heat_lyr, city_lbl, dist_lyr, fill_lyr, prov]
m.setLayers(order)
m.setFrameEnabled(True)
m.setFrameStrokeColor(QColor("#CCCCCC"))
grid = m.grid()
grid.setCrs(QgsCoordinateReferenceSystem("EPSG:4326"))
grid.setIntervalX(1)
grid.setIntervalY(1)
grid.setAnnotationEnabled(True)
grid.setGridLineColor(QColor(255, 255, 255, 120))
grid.setAnnotationFont(QFont("Helvetica", 6))

sb = QgsLayoutItemScaleBar(layout)
sb.setStyle("Single Box")
sb.setLinkedMap(m)
try:
    sb.applyDefaultSize()
    sb.setUnits(QgsUnitTypes.DistanceKilometers)
    sb.setUnitLabel("km")
    sb.setUnitsPerSegment(50)
    sb.setNumberOfSegments(4)
except Exception:
    pass
layout.addLayoutItem(sb)
sb.attemptMove(QgsLayoutPoint(18, 292, mm))
try:
    north = QgsLayoutItemPicture(layout)
    north.setPicturePath(os.path.join(QgsApplication.pkgDataPath(),
                                      "svg", "arrows", "NorthArrow_02.svg"))
    layout.addLayoutItem(north)
    north.attemptMove(QgsLayoutPoint(172, 40, mm))
    north.attemptResize(QgsLayoutSize(14, 14, mm))
except Exception:
    pass

# 侧栏
side = QgsLayoutItemShape(layout)
side.setRect(QRectF(0, 0, 89, 262))
side.attemptMove(QgsLayoutPoint(196, 34, mm))
side.attemptResize(QgsLayoutSize(89, 262, mm))
side.setSymbol(QgsFillSymbol.createSimple({"color": "#FFFFFF", "outline_color": "#D8D4CC",
                                           "outline_width": "0.4"}))
layout.addLayoutItem(side)

s1 = QgsLayoutItemLabel(layout)
s1.setText("关键指标")
s1.setFont(QFont("PingFang SC", 12, QFont.Bold))
s1.setFontColor(QColor("#2C2C2A"))
layout.addLayoutItem(s1)
s1.attemptMove(QgsLayoutPoint(202, 42, mm))
s1.attemptResize(QgsLayoutSize(80, 8, mm))
s2 = QgsLayoutItemLabel(layout)
s2.setText(
    "聚落点：{:,} 个\n"
    "核密度峰值：{:.0f}\n"
    "核半径：8 km · 像元 200 m\n"
    "权重：人口开方 / 聚落基准 1\n"
    "范围：安徽省域（严格裁剪）".format(len(feats3857), maxv))
s2.setFont(QFont("Helvetica", 9))
s2.setFontColor(QColor("#444444"))
layout.addLayoutItem(s2)
s2.attemptMove(QgsLayoutPoint(202, 54, mm))
s2.attemptResize(QgsLayoutSize(80, 32, mm))

s3 = QgsLayoutItemLabel(layout)
s3.setText("KDE 五分位分级")
s3.setFont(QFont("PingFang SC", 11, QFont.Bold))
s3.setFontColor(QColor("#2C2C2A"))
layout.addLayoutItem(s3)
s3.attemptMove(QgsLayoutPoint(202, 96, mm))
s3.attemptResize(QgsLayoutSize(80, 8, mm))

swatches = []
sw_colors = CLASS_COLORS[::-1]
sw_labels = CLASS_LABELS[::-1]
for i, (color, label) in enumerate(zip(sw_colors, sw_labels)):
    sw = QgsLayoutItemShape(layout)
    sw.setRect(QRectF(0, 0, 6, 4))
    sw.attemptMove(QgsLayoutPoint(202, 106 + i * 8, mm))
    sw.attemptResize(QgsLayoutSize(6, 4, mm))
    sw.setSymbol(QgsFillSymbol.createSimple({"color": color, "outline_color": "0,0,0,0"}))
    layout.addLayoutItem(sw)
    lb = QgsLayoutItemLabel(layout)
    lb.setText(label)
    lb.setFont(QFont("Helvetica", 8))
    lb.setFontColor(QColor("#444444"))
    layout.addLayoutItem(lb)
    lb.attemptMove(QgsLayoutPoint(211, 104.5 + i * 8, mm))
    lb.attemptResize(QgsLayoutSize(72, 6, mm))
    swatches.append(sw)

s4 = QgsLayoutItemLabel(layout)
s4.setText("数据源\n· 人口点：OpenStreetMap place 标签\n· 行政区划：阿里云 DataV\n· 河流：OSM waterway\n\n© OpenStreetMap contributors · ODbL\n制作：AutoMapper Agent · {}".format(
    time.strftime("%Y-%m-%d")))
s4.setFont(QFont("Helvetica", 8))
s4.setFontColor(QColor("#666666"))
layout.addLayoutItem(s4)
s4.attemptMove(QgsLayoutPoint(202, 230, mm))
s4.attemptResize(QgsLayoutSize(80, 60, mm))

ft = QgsLayoutItemLabel(layout)
ft.setText("© OpenStreetMap contributors · ODbL | 人口为 OSM 标签值（多为官方普查口径）| 热力为核密度相对强度示意    {}".format(
    time.strftime("%Y-%m-%d")))
ft.setFont(QFont("Helvetica", 7))
ft.setFontColor(QColor("#888888"))
layout.addLayoutItem(ft)
ft.attemptMove(QgsLayoutPoint(12, 406, mm))
ft.attemptResize(QgsLayoutSize(273, 6, mm))

# ---------- 8) 导出 ----------
log("⑧ 导出三件套")
layout = proj.layoutManager().layoutByName(LAYOUT_NAME) or layout
ex = QgsLayoutExporter(layout)
pdf = os.path.join(OUT_DIR, "{}.pdf".format(TITLE))
ps = QgsLayoutExporter.PdfExportSettings()
ps.dpi = 300
ex.exportToPdf(pdf, ps)
png = os.path.join(OUT_DIR, "{}.png".format(TITLE))
ims = QgsLayoutExporter.ImageExportSettings()
ims.dpi = 200
ex.exportToImage(png, ims)
qgz = os.path.join(OUT_DIR, "{}.qgz".format(TITLE))
proj.write(qgz)
log("RESULT OK: {}".format("、".join(os.path.basename(p) for p in (pdf, png, qgz))))
