# -*- coding: utf-8 -*-
"""杭州市地形图 playbook（安徽同规格：DEM 自适应 → 裁剪 → 山影/等高线 → 配色 → A3 精排）。

通过 qgis-mcp 的 execute_code 执行：
    exec(open("<本文件路径>", encoding="utf-8").read())
依赖注入的命名空间：QgsProject, iface, QgsApplication（其余全部在脚本内 import）。
"""
import json
import math
import os
import time
import urllib.request

import numpy as np
from osgeo import gdal, ogr, osr
from qgis.core import (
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
    QgsLayoutPoint,
    QgsLayoutSize,
    QgsPalLayerSettings,
    QgsPrintLayout,
    QgsProject,
    QgsRasterLayer,
    QgsRasterShader,
    QgsSingleBandPseudoColorRenderer,
    QgsSingleSymbolRenderer,
    QgsTextBufferSettings,
    QgsUnitTypes,
    QgsApplication,
    QgsVectorLayer,
    QgsVectorLayerSimpleLabeling,
)
from qgis.PyQt.QtGui import QColor, QFont, QPainter

gdal.UseExceptions()

ADCODE = "330100"          # 杭州市
TITLE = "杭州市地形图"
CONTOUR_IV = 200
GRATICULE = 0.5
PALETTE = ["#A9D3A3", "#7DBB72", "#5FA054", "#E4D68B", "#C9A05C",
           "#A6703F", "#D9C9B6", "#F5F2EC"]
OUT_DIR = os.path.expanduser("~/Documents/AutoMapper输出")
TMP = "/tmp/automapper_terrain_hz"
os.makedirs(OUT_DIR, exist_ok=True)
os.makedirs(TMP, exist_ok=True)


def log(msg):
    print(msg, flush=True)


def _download(url, dest, timeout=90):
    req = urllib.request.Request(url, headers={"User-Agent": "AutoMapper/0.1"})
    with urllib.request.urlopen(req, timeout=timeout) as r, open(dest, "wb") as f:
        while True:
            chunk = r.read(1 << 16)
            if not chunk:
                break
            f.write(chunk)
    return dest


def _ramp_color(hexes, idx, n):
    t = idx / float(n - 1)
    pos = t * (len(hexes) - 1)
    k = min(int(pos), len(hexes) - 2)
    f = pos - k
    c1, c2 = QColor(hexes[k]), QColor(hexes[k + 1])
    return QColor(int(c1.red() + (c2.red() - c1.red()) * f),
                  int(c1.green() + (c2.green() - c1.green()) * f),
                  int(c1.blue() + (c2.blue() - c1.blue()) * f))


log("① 下载杭州市行政边界（DataV）")
prov_path = os.path.join(TMP, "city.json")
full_path = os.path.join(TMP, "city_full.json")
_download("https://geo.datav.aliyun.com/areas_v3/bound/{}.json".format(ADCODE), prov_path)
_download("https://geo.datav.aliyun.com/areas_v3/bound/{}_full.json".format(ADCODE), full_path)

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
log("范围: {:.3f}E-{:.3f}E, {:.3f}N-{:.3f}N".format(*[bbox[0], bbox[2], bbox[1], bbox[3]]))

log("② 下载并合成 DEM（自适应缩放级别）")
lon_min, lat_min, lon_max, lat_max = bbox
pad_x = max((lon_max - lon_min) * 0.02, 0.01)
pad_y = max((lat_max - lat_min) * 0.02, 0.01)
z = 9
n = 2 ** z
while True:
    x0 = int((lon_min - pad_x + 180) / 360 * n)
    x1 = int((lon_max + pad_x + 180) / 360 * n)
    y0 = int((1 - math.asinh(math.tan(math.radians(lat_max + pad_y))) / math.pi) / 2 * n)
    y1 = int((1 - math.asinh(math.tan(math.radians(lat_min - pad_y))) / math.pi) / 2 * n)
    if (x1 - x0 + 1) * (y1 - y0 + 1) <= 120 or z <= 7:
        break
    z -= 1
    n = 2 ** z
cols, rows = x1 - x0 + 1, y1 - y0 + 1
log("DEM z={} 瓦片 {}x{} = {} 块".format(z, cols, rows, cols * rows))
big = np.zeros((rows * 256, cols * 256), dtype=np.float32)
got = 0
for ty in range(y0, y1 + 1):
    for tx in range(x0, x1 + 1):
        turl = ("https://s3.amazonaws.com/elevation-tiles-prod/terrarium/"
                "{}/{}/{}.png").format(z, tx, ty)
        tlocal = os.path.join(TMP, "t.png")
        ok = False
        for _ in range(3):
            try:
                _download(turl, tlocal, timeout=60)
                ok = True
                break
            except Exception as e:
                log("  瓦片 {}/{} 重试: {}".format(tx, ty, e))
                time.sleep(3)
        if not ok:
            continue
        ds = gdal.Open(tlocal)
        r = ds.GetRasterBand(1).ReadAsArray().astype("float32")
        g = ds.GetRasterBand(2).ReadAsArray().astype("float32")
        b = ds.GetRasterBand(3).ReadAsArray().astype("float32")
        elev = r * 256 + g + b / 256 - 32768
        cx, cy = (tx - x0) * 256, (ty - y0) * 256
        big[cy:cy + 256, cx:cx + 256] = elev
        got += 1
        os.remove(tlocal)
if got < cols * rows * 0.6:
    raise RuntimeError("有效 DEM 瓦片过少 ({}/{})".format(got, cols * rows))
dem_merged = os.path.join(TMP, "dem_merged.tif")
tile_size = 40075016.68 / n
ox = -20037508.34 + x0 * tile_size
oy = 20037508.34 - y0 * tile_size
srs = osr.SpatialReference()
srs.ImportFromEPSG(3857)
out = gdal.GetDriverByName("GTiff").Create(
    dem_merged, cols * 256, rows * 256, 1, gdal.GDT_Float32)
out.SetGeoTransform((ox, tile_size / 256, 0, oy, 0, -tile_size / 256))
out.SetProjection(srs.ExportToWkt())
out.GetRasterBand(1).WriteArray(big)
out.FlushCache()
out = None
log("DEM 合成完成（{}/{} 瓦片）".format(got, cols * rows))

log("③ 按市界裁剪")
dem_clip = os.path.join(TMP, "dem_clip.tif")
gdal.Warp(dem_clip, dem_merged, format="GTiff",
          cutlineDSName=prov_path, cropToCutline=True, dstNodata=-32768)

log("④ 生成山影")
hill_path = os.path.join(TMP, "hillshade.tif")
gdal.DEMProcessing(hill_path, dem_clip, "hillshade", format="GTiff", zFactor=1.3)

log("⑤ 生成等高线（{}m）".format(CONTOUR_IV))
cpath = os.path.join(TMP, "contours.gpkg")
src = gdal.Open(dem_clip)
srs3857 = osr.SpatialReference()
srs3857.ImportFromEPSG(3857)
ods = ogr.GetDriverByName("GPKG").CreateDataSource(cpath)
clyr = ods.CreateLayer("contours", srs3857, ogr.wkbLineString)
clyr.CreateField(ogr.FieldDefn("elev", ogr.OFTReal))
gdal.Contour(ods, src, options=["-b", "1", "-i", str(CONTOUR_IV), "-a", "elev"])
ods = None

log("⑥ 加载图层与地貌配色")
proj = QgsProject.instance()
for nm in ["高程(DEM)", "山影", "等高线", "杭州市界", "区县界", "区县名"]:
    for l in list(proj.mapLayersByName(nm)):
        proj.removeMapLayer(l.id())

dem_lyr = QgsRasterLayer(dem_clip, "高程(DEM)")
if not dem_lyr.isValid():
    raise RuntimeError("DEM 图层无效")
stats = dem_lyr.dataProvider().bandStatistics(1)
vmax = max(300.0, float(stats.maximumValue or 1000))
stepv = 10 ** max(0, len(str(int(vmax))) - 2)
nice_max = (int(vmax / stepv) + 1) * stepv
n_class = 8
items = []
for i in range(n_class):
    lo = nice_max * i / n_class
    hi = nice_max * (i + 1) / n_class
    items.append(QgsColorRampShader.ColorRampItem(
        hi, _ramp_color(PALETTE, i, n_class), "{:.0f} - {:.0f} 米".format(lo, hi)))
shader = QgsRasterShader()
ramp = QgsColorRampShader()
ramp.setColorRampType(QgsColorRampShader.Discrete)
ramp.setColorRampItemList(items)
shader.setRasterShaderFunction(ramp)
dem_lyr.setRenderer(QgsSingleBandPseudoColorRenderer(dem_lyr.dataProvider(), 1, shader))
dem_lyr.triggerRepaint()
proj.addMapLayer(dem_lyr)

hill_lyr = QgsRasterLayer(hill_path, "山影")
hill_lyr.setBlendMode(QPainter.CompositionMode_Multiply)
proj.addMapLayer(hill_lyr)

cont_lyr = QgsVectorLayer(cpath, "等高线", "ogr")
if cont_lyr.isValid():
    cont_lyr.setRenderer(QgsSingleSymbolRenderer(QgsFillSymbol.createSimple(
        {"color": "0,0,0,0", "outline_color": "110,95,70", "outline_width": "0.12"})))
    cont_lyr.setOpacity(0.55)
    cpal = QgsPalLayerSettings()
    cpal.fieldName = "elev"
    cpal.placement = QgsPalLayerSettings.Placement.Line
    cfmt = cpal.format()
    cfmt.setFont(QFont("Helvetica", 7, QFont.StyleItalic))
    cfmt.setColor(QColor("#8A6B3D"))
    cpal.setFormat(cfmt)
    cont_lyr.setLabeling(QgsVectorLayerSimpleLabeling(cpal))
    cont_lyr.setLabelsEnabled(True)
    proj.addMapLayer(cont_lyr)

dist_lyr = QgsVectorLayer(full_path, "区县界", "ogr")
dist_lyr.setRenderer(QgsSingleSymbolRenderer(QgsFillSymbol.createSimple(
    {"color": "0,0,0,0", "outline_color": "255,255,255", "outline_width": "0.25"})))
proj.addMapLayer(dist_lyr)

city_lyr = QgsVectorLayer(prov_path, "杭州市界", "ogr")
city_lyr.setRenderer(QgsSingleSymbolRenderer(QgsFillSymbol.createSimple(
    {"color": "0,0,0,0", "outline_color": "90,60,40", "outline_width": "0.6"})))
proj.addMapLayer(city_lyr)

pt_lyr = QgsVectorLayer("Point?crs=EPSG:4326&field=name:string", "区县名", "memory")
pf = pt_lyr.dataProvider()
for ft in dist_lyr.getFeatures():
    f = QgsFeature(pt_lyr.fields())
    f.setAttributes([str(ft["name"])])
    f.setGeometry(ft.geometry().centroid())
    pf.addFeature(f)
pt_lyr.updateExtents()
pal = QgsPalLayerSettings()
pal.fieldName = "name"
pal.placement = QgsPalLayerSettings.Placement.OverPoint
fmt = pal.format()
fmt.setFont(QFont("PingFang SC", 8))
fmt.setColor(QColor("#3A2A18"))
buf = QgsTextBufferSettings()
buf.setEnabled(True)
buf.setSize(1.2)
buf.setColor(QColor(255, 255, 255, 230))
fmt.setBuffer(buf)
pal.setFormat(fmt)
pt_lyr.setLabeling(QgsVectorLayerSimpleLabeling(pal))
pt_lyr.setLabelsEnabled(True)
proj.addMapLayer(pt_lyr)

log("⑦ A3 竖版精排")
layout = QgsPrintLayout(QgsProject.instance())
layout.initializeDefaults()
layout.setName("{} A3".format(TITLE))
layout.pageCollection().page(0).setPageSize("A3", QgsLayoutItemPage.Portrait)
mm = QgsUnitTypes.LayoutMillimeters
m = QgsLayoutItemMap(layout)
layout.addLayoutItem(m)
m.attemptMove(QgsLayoutPoint(15, 42, mm))
m.attemptResize(QgsLayoutSize(200, 300, mm))
m.setCrs(QgsCoordinateReferenceSystem("EPSG:32651"))
try:
    xf = QgsCoordinateTransform(QgsCoordinateReferenceSystem("EPSG:4326"),
                                QgsCoordinateReferenceSystem("EPSG:32651"), proj)
    g = QgsGeometry(list(city_lyr.getFeatures())[0].geometry())
    g.transform(xf)
    r = g.boundingBox()
    r.grow(max(r.width(), r.height()) * 0.04)
    m.setExtent(r)
except Exception as e:
    log("范围计算告警: {}".format(e))
m.setLayers([pt_lyr, dist_lyr, city_lyr, cont_lyr, hill_lyr, dem_lyr])
m.setFrameEnabled(True)
grid = m.grid()
grid.setCrs(QgsCoordinateReferenceSystem("EPSG:4326"))
grid.setIntervalX(GRATICULE)
grid.setIntervalY(GRATICULE)
grid.setAnnotationEnabled(True)
grid.setGridLineColor(QColor(255, 255, 255, 110))
grid.setAnnotationFont(QFont("Helvetica", 6))

t = QgsLayoutItemLabel(layout)
t.setText(TITLE)
tf = QFont("PingFang SC", 22)
tf.setBold(True)
t.setFont(tf)
layout.addLayoutItem(t)
t.attemptMove(QgsLayoutPoint(15, 10, mm))
t.attemptResize(QgsLayoutSize(267, 14, mm))
st = QgsLayoutItemLabel(layout)
st.setText("Terrain Map · 山影叠加 · 等高线距 {} 米 · 配色 hypsometric".format(CONTOUR_IV))
st.setFont(QFont("Helvetica", 9))
st.setFontColor(QColor("#666666"))
layout.addLayoutItem(st)
st.attemptMove(QgsLayoutPoint(15, 28, mm))
st.attemptResize(QgsLayoutSize(267, 8, mm))
legend = QgsLayoutItemLegend(layout)
legend.setTitle("图 例")
legend.setLinkedMap(m)
layout.addLayoutItem(legend)
legend.attemptMove(QgsLayoutPoint(222, 42, mm))
sb = QgsLayoutItemScaleBar(layout)
sb.setStyle("Single Box")
sb.setLinkedMap(m)
try:
    sb.applyDefaultSize()
    sb.setUnits(QgsUnitTypes.DistanceKilometers)
    sb.setUnitLabel("km")
    sb.setUnitsPerSegment(10)
    sb.setNumberOfSegments(4)
except Exception:
    pass
layout.addLayoutItem(sb)
sb.attemptMove(QgsLayoutPoint(15, 350, mm))
try:
    north = QgsLayoutItemPicture(layout)
    north.setPicturePath(os.path.join(QgsApplication.pkgDataPath(),
                                      "svg", "arrows", "NorthArrow_02.svg"))
    layout.addLayoutItem(north)
    north.attemptMove(QgsLayoutPoint(262, 352, mm))
    north.attemptResize(QgsLayoutSize(16, 16, mm))
except Exception:
    pass
ft = QgsLayoutItemLabel(layout)
ft.setText("数据来源：AWS Terrain Tiles DEM · 行政区划：阿里云 DataV · 制作：AutoMapper    {}    投影：WGS84 / UTM".format(
    time.strftime("%Y-%m-%d")))
ft.setFont(QFont("Helvetica", 7))
ft.setFontColor(QColor("#555555"))
layout.addLayoutItem(ft)
ft.attemptMove(QgsLayoutPoint(15, 408, mm))
ft.attemptResize(QgsLayoutSize(267, 6, mm))
proj.layoutManager().addLayout(layout)

log("⑧ 导出三件套")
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
