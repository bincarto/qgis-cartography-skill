# -*- coding: utf-8 -*-
"""省级/市级地形图任务：一句话「出 XX 省地形图」或「出 XX 市地形图」-> 自动找数据 -> 精排出图。

数据通道（全部免鉴权）：
- 行政边界：阿里云 DataV GeoJSON（省/市/区县三级）
- 地形 DEM：AWS Terrain Tiles (terrarium)，自适应缩放级别
制图要素：地貌分级配色、山影、等高线（含高程标注）、下级政区界、名称标注、
省会红星（省级模式）、经纬网、图例、km 比例尺、指北针、数据来源脚注。
"""
import json
import math
import os
import time
import urllib.request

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
    QgsLayoutItemMapGrid,
    QgsLayoutItemPage,
    QgsLayoutItemPicture,
    QgsLayoutItemScaleBar,
    QgsLayoutPoint,
    QgsLayoutSize,
    QgsMarkerSymbol,
    QgsPalLayerSettings,
    QgsPointXY,
    QgsPrintLayout,
    QgsProject,
    QgsRasterLayer,
    QgsRasterShader,
    QgsSingleBandPseudoColorRenderer,
    QgsSingleSymbolRenderer,
    QgsTextBufferSettings,
    QgsUnitTypes,
    QgsVectorLayer,
    QgsVectorLayerSimpleLabeling,
)
from qgis.PyQt.QtGui import QColor, QFont, QPainter

from ..registry import register
from .base import ParamSpec, TaskTemplate

LOG = "/tmp/automapper_terrain_task.log"


def log(msg):
    try:
        with open(LOG, "a", encoding="utf-8") as f:
            f.write(str(msg) + "\n")
    except Exception:  # noqa: BLE001
        pass


PROVINCES = {
    "北京市": "110000", "天津市": "120000", "河北省": "130000", "山西省": "140000",
    "内蒙古自治区": "150000", "辽宁省": "210000", "吉林省": "220000", "黑龙江省": "230000",
    "上海市": "310000", "江苏省": "320000", "浙江省": "330000", "安徽省": "340000",
    "福建省": "350000", "江西省": "360000", "山东省": "370000", "河南省": "410000",
    "湖北省": "420000", "湖南省": "430000", "广东省": "440000", "广西壮族自治区": "450000",
    "海南省": "460000", "重庆市": "500000", "四川省": "510000", "贵州省": "520000",
    "云南省": "530000", "西藏自治区": "540000", "陕西省": "610000", "甘肃省": "620000",
    "青海省": "630000", "宁夏回族自治区": "640000", "新疆维吾尔自治区": "650000",
    "台湾省": "710000", "香港特别行政区": "810000", "澳门特别行政区": "820000",
}
CAPITALS = {
    "110000": "北京", "120000": "天津", "130000": "石家庄", "140000": "太原",
    "150000": "呼和浩特", "210000": "沈阳", "220000": "长春", "230000": "哈尔滨",
    "310000": "上海", "320000": "南京", "330000": "杭州", "340000": "合肥",
    "350000": "福州", "360000": "南昌", "370000": "济南", "410000": "郑州",
    "420000": "武汉", "430000": "长沙", "440000": "广州", "450000": "南宁",
    "460000": "海口", "500000": "重庆", "510000": "成都", "520000": "贵阳",
    "530000": "昆明", "540000": "拉萨", "610000": "西安", "620000": "兰州",
    "630000": "西宁", "640000": "银川", "650000": "乌鲁木齐",
    "710000": "台北", "810000": "香港", "820000": "澳门",
}
RAMPS = {
    "hypsometric": ["#A9D3A3", "#7DBB72", "#5FA054", "#E4D68B", "#C9A05C",
                    "#A6703F", "#D9C9B6", "#F5F2EC"],
    "warm": ["#F7E4C3", "#E8C48A", "#D89A55", "#C2703C", "#9C4A2A", "#703020",
             "#5A2A18", "#46200F"],
    "cool": ["#DCEEF5", "#A9CDE3", "#7BA8CC", "#5B82B4", "#3E5F96", "#2A4270",
             "#203458", "#16263F"],
    "gray": ["#F0F0F0", "#D5D5D5", "#BBBBBB", "#9A9A9A", "#7A7A7A", "#5A5A5A",
             "#3A3A3A", "#202020"],
}


def _match_province(name):
    n = str(name or "").replace("省", "").replace("市", "").strip()
    for full, code in PROVINCES.items():
        if full.replace("省", "").replace("市", "") == n or full == str(name):
            return full, code
    for full, code in PROVINCES.items():
        if n and n in full:
            return full, code
    raise RuntimeError("无法识别省级行政区「{}」，请输入如：安徽省 / 内蒙古自治区".format(name))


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
    if n <= 1:
        return QColor(hexes[-1])
    t = idx / float(n - 1)
    pos = t * (len(hexes) - 1)
    k = min(int(pos), len(hexes) - 2)
    f = pos - k
    c1, c2 = QColor(hexes[k]), QColor(hexes[k + 1])
    return QColor(
        int(c1.red() + (c2.red() - c1.red()) * f),
        int(c1.green() + (c2.green() - c1.green()) * f),
        int(c1.blue() + (c2.blue() - c1.blue()) * f))


@register
class TerrainMapTask(TaskTemplate):
    id = "terrain_map"
    name = "省级/市级地形图（DEM 精排）"
    description = ("自动下载指定省份或省内城市的行政边界与 DEM 地形数据，生成含山影、等高线、"
                   "地貌配色、下级政区标注的 A3 精排地形图。参数：province=省级行政区（必填，如 安徽省）；"
                   "city=省内城市（可选，填了则只出该市，如 安庆市 / 黄山市）")

    def params(self):
        return [
            ParamSpec("province", "省级行政区", kind="text", default="安徽省",
                      placeholder="如：安徽省 / 浙江省"),
            ParamSpec("city", "省内城市（可选）", kind="text", required=False,
                      placeholder="留空=全省；如：安庆市 / 黄山市"),
            ParamSpec(
                "palette", "配色方案", kind="choice", default="hypsometric",
                choices=[("hypsometric", "地貌色（绿-黄-棕-白）"), ("warm", "暖色"),
                         ("cool", "冷色"), ("gray", "灰度")]),
            ParamSpec(
                "contour_interval", "等高线距(米)", kind="choice", default=200,
                choices=[(100, "100"), (200, "200"), (300, "300")]),
            ParamSpec(
                "graticule", "经纬网间隔(度)", kind="choice", default=0.5,
                choices=[(0.25, "0.25°"), (0.5, "0.5°"), (1, "1°"), (2, "2°")]),
            ParamSpec("with_children", "显示下级政区界与名称标注", kind="bool", default=True),
            ParamSpec("title", "图名", kind="text", required=False,
                      placeholder="留空则自动命名为「XX市地形图」"),
            ParamSpec("out_dir", "输出文件夹", kind="folder", required=False),
        ]

    def build_steps(self, iface, params):
        from qgis.PyQt.QtWidgets import QApplication

        prov_full, prov_code = _match_province(params.get("province") or "安徽省")
        city_req = str(params.get("city") or "").strip()
        palette = params.get("palette") if params.get("palette") in RAMPS else "hypsometric"
        contour_iv = int(params.get("contour_interval") or 200)
        graticule = float(params.get("graticule") or 0.5)
        with_children = bool(params.get("with_children", True))
        out_dir = str(params.get("out_dir") or "").strip() or os.path.join(
            os.path.expanduser("~"), "Documents", "AutoMapper输出")
        tmp = "/tmp/automapper_terrain"
        os.makedirs(tmp, exist_ok=True)
        region_name = city_req if city_req else prov_full
        title = str(params.get("title") or "").strip() or "{}地形图".format(region_name)

        def pe():
            QApplication.processEvents()

        # ---------- 步骤 1：下载边界（自动解析市/区县 adcode） ----------
        def s1_boundary(ctx):
            prov_path = os.path.join(tmp, "prov.json")
            full_path = os.path.join(tmp, "prov_full.json")
            for attempt in range(3):
                try:
                    _download("https://geo.datav.aliyun.com/areas_v3/bound/{}.json".format(prov_code),
                              prov_path, timeout=60)
                    _download("https://geo.datav.aliyun.com/areas_v3/bound/{}_full.json".format(prov_code),
                              full_path, timeout=60)
                    break
                except Exception as e:  # noqa: BLE001
                    log("边界下载第{}次失败: {}".format(attempt + 1, e))
                    time.sleep(5)
            else:
                raise RuntimeError("行政边界下载失败（已重试 3 次）")

            boundary_path, boundary_name = prov_path, prov_full
            dist_path = ""
            if city_req:
                with open(full_path, encoding="utf-8") as f:
                    children = json.load(f).get("features", [])
                core = city_req.replace("市", "").replace("地区", "").strip()
                adcode, real_name = "", ""
                for ft in children:
                    nm = str((ft.get("properties") or {}).get("name", ""))
                    if core and (core in nm or nm.replace("市", "") == core):
                        adcode = str((ft.get("properties") or {}).get("adcode", ""))
                        real_name = nm
                        break
                if not adcode:
                    cand = "、".join(str((ft.get("properties") or {}).get("name", ""))
                                     for ft in children)
                    raise RuntimeError("在{}中找不到「{}」。可选：{}".format(
                        prov_full, city_req, cand))
                city_path = os.path.join(tmp, "city.json")
                dist_path = os.path.join(tmp, "city_dist.json")
                _download("https://geo.datav.aliyun.com/areas_v3/bound/{}.json".format(adcode),
                          city_path, timeout=60)
                try:
                    _download("https://geo.datav.aliyun.com/areas_v3/bound/{}_full.json".format(adcode),
                              dist_path, timeout=60)
                except Exception as e:  # noqa: BLE001
                    log("区县数据下载失败（不影响出图）: {}".format(e))
                    dist_path = ""
                boundary_path, boundary_name = city_path, real_name
                log("已解析城市: {} (adcode {})".format(real_name, adcode))
            ctx["boundary_path"] = boundary_path
            ctx["boundary_name"] = boundary_name
            ctx["dist_path"] = dist_path

            with open(boundary_path, encoding="utf-8") as f:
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
            if not xs:
                raise RuntimeError("边界数据为空")
            ctx["bbox"] = (min(xs), min(ys), max(xs), max(ys))
            log("范围: {:.3f}E-{:.3f}E, {:.3f}N-{:.3f}N".format(
                min(xs), max(xs), min(ys), max(ys)))
            return "边界就绪：{}（{}）".format(boundary_name,
                                          "市级" if city_req else "省级")

        # ---------- 步骤 2：下载并合成 DEM ----------
        def s2_dem(ctx):
            from osgeo import gdal, osr
            import numpy as np
            gdal.UseExceptions()
            lon_min, lat_min, lon_max, lat_max = ctx["bbox"]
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
                    turl = "https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{}/{}/{}.png".format(z, tx, ty)
                    tlocal = os.path.join(tmp, "t.png")
                    ok = False
                    for _ in range(3):
                        try:
                            _download(turl, tlocal, timeout=60)
                            ok = True
                            break
                        except Exception as e:  # noqa: BLE001
                            log("  瓦片 {}/{} 重试: {}".format(tx, ty, e))
                            time.sleep(3)
                    if not ok:
                        continue
                    try:
                        ds = gdal.Open(tlocal)
                        r = ds.GetRasterBand(1).ReadAsArray().astype("float32")
                        g = ds.GetRasterBand(2).ReadAsArray().astype("float32")
                        b = ds.GetRasterBand(3).ReadAsArray().astype("float32")
                        elev = r * 256 + g + b / 256 - 32768
                        cx, cy = (tx - x0) * 256, (ty - y0) * 256
                        big[cy:cy + 256, cx:cx + 256] = elev
                        got += 1
                        os.remove(tlocal)
                    except Exception as e:  # noqa: BLE001
                        log("  瓦片解码失败: {}".format(e))
                    pe()
            if got < cols * rows * 0.6:
                raise RuntimeError("有效 DEM 瓦片过少 ({}/{})，请稍后重试".format(got, cols * rows))
            dem_merged = os.path.join(tmp, "dem_merged.tif")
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
            ctx["dem_merged"] = dem_merged
            return "DEM 合成完成（{}/{} 瓦片）".format(got, cols * rows)

        # ---------- 步骤 3：按行政界裁剪 ----------
        def s3_clip(ctx):
            from osgeo import gdal
            gdal.UseExceptions()
            dem_clip = os.path.join(tmp, "dem_clip.tif")
            gdal.Warp(dem_clip, ctx["dem_merged"], format="GTiff",
                      cutlineDSName=ctx["boundary_path"], cropToCutline=True,
                      dstNodata=-32768)
            ctx["dem_clip"] = dem_clip
            return "按「{}」裁剪完成".format(ctx["boundary_name"])

        # ---------- 步骤 4：山影 ----------
        def s4_hill(ctx):
            from osgeo import gdal
            gdal.UseExceptions()
            hill = os.path.join(tmp, "hillshade.tif")
            gdal.DEMProcessing(hill, ctx["dem_clip"], "hillshade", format="GTiff", zFactor=1.3)
            ctx["hill_path"] = hill
            return "山影生成完成"

        # ---------- 步骤 5：等高线 ----------
        def s5_contour(ctx):
            from osgeo import gdal, ogr, osr
            gdal.UseExceptions()
            cpath = os.path.join(tmp, "contours.gpkg")
            src = gdal.Open(ctx["dem_clip"])
            band = src.GetRasterBand(1)
            srs = osr.SpatialReference()
            srs.ImportFromEPSG(3857)
            ods = ogr.GetDriverByName("GPKG").CreateDataSource(cpath)
            clyr = ods.CreateLayer("contours", srs, ogr.wkbLineString)
            clyr.CreateField(ogr.FieldDefn("elev", ogr.OFTReal))
            try:
                gdal.Contour(ods, src, options=["-b", "1", "-i", str(contour_iv), "-a", "elev"])
            except Exception as e:  # noqa: BLE001
                log("等高线跳过: {}".format(e))
            ods = None
            ctx["contour_path"] = cpath
            return "等高线生成完成（{}m）".format(contour_iv)

        # ---------- 步骤 6：加载图层与配色 ----------
        def s6_layers(ctx):
            proj = QgsProject.instance()
            for n in ["高程(DEM)", "山影", "等高线",
                      "{}界".format(ctx["boundary_name"]), "下级政区界", "名称标注", "省会"]:
                for l in list(proj.mapLayersByName(n)):
                    proj.removeMapLayer(l.id())
            dem_lyr = proj.addMapLayer(QgsRasterLayer(ctx["dem_clip"], "高程(DEM)"))
            if not dem_lyr.isValid():
                raise RuntimeError("DEM 图层无效")
            stats = dem_lyr.dataProvider().bandStatistics(1)
            vmax = max(300.0, float(stats.maximumValue or 1000))
            stepv = 10 ** max(0, len(str(int(vmax))) - 2)
            nice_max = (int(vmax / stepv) + 1) * stepv
            n_class = 8
            hexes = RAMPS[palette]
            items = []
            for i in range(n_class):
                lo = nice_max * i / n_class
                hi = nice_max * (i + 1) / n_class
                items.append(QgsColorRampShader.ColorRampItem(
                    hi, _ramp_color(hexes, i, n_class), "{:.0f} - {:.0f} 米".format(lo, hi)))
            shader = QgsRasterShader()
            f = QgsColorRampShader()
            f.setColorRampType(QgsColorRampShader.Discrete)
            f.setColorRampItemList(items)
            shader.setRasterShaderFunction(f)
            dem_lyr.setRenderer(QgsSingleBandPseudoColorRenderer(dem_lyr.dataProvider(), 1, shader))
            dem_lyr.triggerRepaint()
            if os.path.exists(ctx.get("hill_path", "")):
                hill_lyr = proj.addMapLayer(QgsRasterLayer(ctx["hill_path"], "山影"))
                hill_lyr.setBlendMode(QPainter.CompositionMode_Multiply)
                hill_lyr.triggerRepaint()
            cont_lyr = proj.addMapLayer(QgsVectorLayer(ctx["contour_path"], "等高线", "ogr"))
            if cont_lyr and cont_lyr.isValid():
                cont_lyr.setRenderer(QgsSingleSymbolRenderer(
                    QgsFillSymbol.createSimple({"color": "0,0,0,0", "outline_color": "110,95,70",
                                                "outline_width": "0.12"})))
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
                cont_lyr.triggerRepaint()

            # 下级政区界 + 名称标注（省级=地级市；市级=区县）
            src_children = ""
            if with_children:
                if city_req and ctx.get("dist_path") and os.path.exists(ctx["dist_path"]):
                    src_children = ctx["dist_path"]
                elif not city_req and os.path.exists(os.path.join(tmp, "prov_full.json")):
                    src_children = os.path.join(tmp, "prov_full.json")
            ch_lyr = None
            if src_children:
                ch_lyr = proj.addMapLayer(QgsVectorLayer(src_children, "下级政区界", "ogr"))
            pt_lyr = QgsVectorLayer("Point?crs=EPSG:4326&field=name:string", "名称标注", "memory")
            pf = pt_lyr.dataProvider()
            if ch_lyr and ch_lyr.isValid():
                ch_lyr.setRenderer(QgsSingleSymbolRenderer(
                    QgsFillSymbol.createSimple({"color": "0,0,0,0",
                                                "outline_color": "255,255,255",
                                                "outline_width": "0.25"})))
                for ft in ch_lyr.getFeatures():
                    feat = QgsFeature(pt_lyr.fields())
                    feat.setGeometry(ft.geometry().centroid())
                    feat.setAttributes([str(ft["name"])])
                    pf.addFeature(feat)
            else:
                ch_lyr = None
            pt_lyr.updateExtents()
            pal = QgsPalLayerSettings()
            pal.fieldName = "name"
            pal.placement = QgsPalLayerSettings.Placement.OverPoint
            fmt = pal.format()
            fmt.setFont(QFont("PingFang SC", 8 if city_req else 9))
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
            if ch_lyr:
                ch_lyr.triggerRepaint()

            bnd_lyr = proj.addMapLayer(QgsVectorLayer(ctx["boundary_path"],
                                                      "{}界".format(ctx["boundary_name"]), "ogr"))
            if bnd_lyr and bnd_lyr.isValid():
                bnd_lyr.setRenderer(QgsSingleSymbolRenderer(
                    QgsFillSymbol.createSimple({"color": "0,0,0,0", "outline_color": "90,60,40",
                                                "outline_width": "0.6"})))
                bnd_lyr.triggerRepaint()

            if not city_req:
                capital = CAPITALS.get(prov_code, "")
                if capital:
                    cap_lyr = QgsVectorLayer("Point?crs=EPSG:4326&field=name:string", "省会", "memory")
                    cf = cap_lyr.dataProvider()
                    cap_src = os.path.join(tmp, "prov_full.json")
                    if os.path.exists(cap_src):
                        capsrc = QgsVectorLayer(cap_src, "cap", "ogr")
                        for ft in capsrc.getFeatures():
                            if capital in str(ft["name"]):
                                feat = QgsFeature(cap_lyr.fields())
                                feat.setGeometry(ft.geometry().centroid())
                                feat.setAttributes([capital])
                                cf.addFeature(feat)
                        capsrc = None
                    cap_lyr.updateExtents()
                    if cap_lyr.featureCount():
                        cap_lyr.setRenderer(QgsSingleSymbolRenderer(QgsMarkerSymbol.createSimple(
                            {"name": "star", "color": "230,60,40", "outline_color": "120,20,10",
                             "size": "5.5"})))
                        kpal = QgsPalLayerSettings()
                        kpal.fieldName = "name"
                        kpal.placement = QgsPalLayerSettings.Placement.OverPoint
                        kfmt = kpal.format()
                        kfmt.setFont(QFont("PingFang SC", 10, QFont.Bold))
                        kfmt.setColor(QColor("#8B1A1A"))
                        kb = QgsTextBufferSettings()
                        kb.setEnabled(True)
                        kb.setSize(1.4)
                        kb.setColor(QColor(255, 255, 255, 235))
                        kfmt.setBuffer(kb)
                        kpal.setFormat(kfmt)
                        cap_lyr.setLabeling(QgsVectorLayerSimpleLabeling(kpal))
                        cap_lyr.setLabelsEnabled(True)
                        proj.addMapLayer(cap_lyr)
            ctx["dem_lyr"] = dem_lyr
            return "图层与配色就绪（{} 档，最高约 {} 米）".format(n_class, int(nice_max))

        # ---------- 步骤 7：A3 竖版精排 ----------
        def s7_layout(ctx):
            proj = QgsProject.instance()
            layout = QgsPrintLayout(proj)
            layout.initializeDefaults()
            layout.setName("{} A3".format(title))
            layout.pageCollection().page(0).setPageSize("A3", QgsLayoutItemPage.Portrait)
            mm = QgsUnitTypes.LayoutMillimeters
            m = QgsLayoutItemMap(layout)
            m.setRect(0, 0, 200, 200)
            layout.addLayoutItem(m)
            m.setCrs(QgsCoordinateReferenceSystem("EPSG:32651"))
            try:
                xf = QgsCoordinateTransform(QgsCoordinateReferenceSystem("EPSG:4326"),
                                            QgsCoordinateReferenceSystem("EPSG:32651"), proj)
                bnd = list(proj.mapLayersByName("{}界".format(ctx["boundary_name"])))[0]
                g = QgsGeometry(list(bnd.getFeatures())[0].geometry())
                g.transform(xf)
                r = g.boundingBox()
                r.grow(max(r.width(), r.height()) * 0.04)
                m.setExtent(r)
            except Exception:  # noqa: BLE001
                pass
            m.attemptMove(QgsLayoutPoint(15, 42, mm))
            m.attemptResize(QgsLayoutSize(200, 300, mm))
            m.setFrameEnabled(True)
            grid = m.grid()
            grid.setCrs(QgsCoordinateReferenceSystem("EPSG:4326"))
            grid.setIntervalX(graticule)
            grid.setIntervalY(graticule)
            grid.setAnnotationEnabled(True)
            grid.setGridLineColor(QColor(255, 255, 255, 110))
            grid.setAnnotationFont(QFont("Helvetica", 6))
            t = QgsLayoutItemLabel(layout)
            t.setText(title)
            tf = QFont("PingFang SC", 22)
            tf.setBold(True)
            t.setFont(tf)
            layout.addLayoutItem(t)
            t.attemptMove(QgsLayoutPoint(15, 10, mm))
            t.attemptResize(QgsLayoutSize(267, 14, mm))
            st = QgsLayoutItemLabel(layout)
            st.setText("Terrain Map · 山影叠加 · 等高线距 {} 米 · 配色 {}".format(contour_iv, palette))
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
                sb.setUnitsPerSegment(10 if city_req else 25)
                sb.setNumberOfSegments(4)
            except Exception:  # noqa: BLE001
                pass
            layout.addLayoutItem(sb)
            sb.attemptMove(QgsLayoutPoint(15, 350, mm))
            try:
                north = QgsLayoutItemPicture(layout)
                from qgis.core import QgsApplication
                north.setPicturePath(os.path.join(QgsApplication.pkgDataPath(),
                                                  "svg", "arrows", "NorthArrow_02.svg"))
                layout.addLayoutItem(north)
                north.attemptMove(QgsLayoutPoint(262, 352, mm))
                north.attemptResize(QgsLayoutSize(16, 16, mm))
            except Exception:  # noqa: BLE001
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
            ctx["layout"] = layout
            return "A3 竖版版面完成（经纬网 {}°）".format(graticule)

        # ---------- 步骤 8：导出 ----------
        def s8_export(ctx):
            os.makedirs(out_dir, exist_ok=True)
            exporter = QgsLayoutExporter(ctx["layout"])
            pdf_path = os.path.join(out_dir, "{}.pdf".format(title))
            ps = QgsLayoutExporter.PdfExportSettings()
            ps.dpi = 300
            if exporter.exportToPdf(pdf_path, ps) != QgsLayoutExporter.Success:
                raise RuntimeError("PDF 导出失败")
            png_path = os.path.join(out_dir, "{}.png".format(title))
            ims = QgsLayoutExporter.ImageExportSettings()
            ims.dpi = 200
            if exporter.exportToImage(png_path, ims) != QgsLayoutExporter.Success:
                png_path = ""
            qgz = os.path.join(out_dir, "{}.qgz".format(title))
            QgsProject.instance().write(qgz)
            ctx["outputs"] = [p for p in (pdf_path, png_path, qgz) if p]
            return "已导出：{}".format("、".join(os.path.basename(p) for p in ctx["outputs"]))

        steps = [
            ("下载行政边界（DataV）", s1_boundary),
            ("下载并合成 DEM 地形瓦片", s2_dem),
            ("按行政界裁剪 DEM", s3_clip),
            ("生成山影", s4_hill),
            ("生成等高线", s5_contour),
            ("加载图层与地貌配色", s6_layers),
            ("A3 竖版精排", s7_layout),
            ("导出 PDF/PNG 与保存工程", s8_export),
        ]
        ctx0 = {"log": log, "outputs": []}
        return steps, ctx0
