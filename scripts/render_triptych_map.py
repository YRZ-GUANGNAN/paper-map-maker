#!/usr/bin/env python3
"""
学术论文「2,1」研究区三联图出版级绘制脚本。

核心特性:
1. 「2,1」精确自动拼版：左上 (a) 全国/区域位置图 + 左下 (b) 研究区地形 DEM + 右侧 (c) 专题数据/站点图，
   左右列外框顶边与底边严格齐平。
2. 国界内外双层晕边（严格控制 zorder，内层晕边通过 clip_path 裁切并置于陆地与栅格之上，杜绝内层晕边被遮挡）。
3. 支持读取标准底图矢量（GeoJSON/SHP）、高程/地表温度 GeoTIFF（.tif，优先 rasterio，自动回退 PIL）、站点 CSV。
4. 出版级字体与尺寸：宋体（SimSun）+ Times New Roman、半栏（8.0 cm）/ 通栏（16.5 cm）一键切换。
5. 多格式矢量导出：PNG（300/600 DPI）、PDF（TrueType 嵌入）、SVG（svg.fonttype='none' 可在 Illustrator 直接改字）、
   PPTX（含图件与可编辑规范图注框）。

用法示例:
  # 一键运行内置演示模式（零外部数据，立即验证排版与四格式导出）
  python render_triptych_map.py --demo --out-prefix ./out/study_area --formats png pdf svg pptx

  # 使用真实研究区数据出图
  python render_triptych_map.py \
    --china-vector china_standard.geojson \
    --study-vector study_area.geojson \
    --dem-tif dem.tif \
    --thematic-tif lst_summer.tif \
    --stations-csv stations.csv \
    --gs "GS(2024)0650" \
    --layout full \
    --out-prefix ./out/fig1_triptych \
    --formats png pdf svg pptx
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path
from typing import List, Optional, Tuple

import matplotlib
matplotlib.use("Agg")

import matplotlib.gridspec as gridspec
import matplotlib.patheffects as pe
import matplotlib.pyplot as plt
from matplotlib.colors import LightSource, LinearSegmentedColormap
from matplotlib.patches import FancyBboxPatch, Polygon as MplPolygon, Rectangle
import numpy as np
import pandas as pd

try:
    import geopandas as gpd
    from shapely.geometry import Polygon, box
    HAS_GEO = True
except Exception:
    HAS_GEO = False

try:
    import rasterio
    HAS_RASTERIO = True
except Exception:
    HAS_RASTERIO = False

try:
    from PIL import Image
    HAS_PIL = True
except Exception:
    HAS_PIL = False

try:
    from pptx import Presentation
    from pptx.util import Cm, Pt
    HAS_PPTX = True
except Exception:
    HAS_PPTX = False


CM_TO_INCH = 1.0 / 2.54


def configure_publication_style(layout: str = "full") -> dict:
    """配置中文宋体 + 英文 Times New Roman 与矢量可编辑导出参数。"""
    base_fs = 7.5 if layout == "full" else 6.5
    plt.rcParams.update(
        {
            "font.family": "sans-serif",
            # SimSun 置于首位确保 PNG/PDF/SVG 中文零缺字，英文刻度与编号单独指定 Times New Roman
            "font.sans-serif": ["SimSun", "Microsoft YaHei", "Songti SC", "Times New Roman", "DejaVu Sans"],
            "axes.unicode_minus": False,
            "font.size": base_fs,
            "axes.titlesize": base_fs + 1.0,
            "axes.labelsize": base_fs,
            "xtick.labelsize": base_fs - 0.5,
            "ytick.labelsize": base_fs - 0.5,
            "legend.fontsize": base_fs - 0.5,
            "axes.linewidth": 0.8 if layout == "full" else 0.7,
            "xtick.major.width": 0.65,
            "ytick.major.width": 0.65,
            "xtick.major.size": 2.6,
            "ytick.major.size": 2.6,
            "xtick.direction": "out",
            "ytick.direction": "out",
            # 关键：保留可编辑字体，拖入 Adobe Illustrator 可直接修改文字
            "svg.fonttype": "none",
            "pdf.fonttype": 42,
            "ps.fonttype": 42,
        }
    )
    width_cm = 16.5 if layout == "full" else 8.0
    height_cm = 10.6 if layout == "full" else 6.2
    return {
        "width_cm": width_cm,
        "height_cm": height_cm,
        "base_fs": base_fs,
        "panel_fs": base_fs + 2.0,
    }


def make_hypsometric_cmap() -> LinearSegmentedColormap:
    """自然地形高程色带（避免刺眼彩虹色）。"""
    colors = [
        (0.00, "#2E7D5B"),
        (0.18, "#6BB16D"),
        (0.38, "#C7DF8B"),
        (0.58, "#EFE4A2"),
        (0.76, "#D69A5E"),
        (0.90, "#A3603B"),
        (1.00, "#F5F4F0"),
    ]
    return LinearSegmentedColormap.from_list("hypsometric_academic", colors)


def load_raster(
    tif_path: str,
    fallback_extent: Tuple[float, float, float, float],
) -> Tuple[np.ndarray, Tuple[float, float, float, float]]:
    """读取 GeoTIFF 栅格（优先 rasterio，缺失时降级使用 PIL）。"""
    if HAS_RASTERIO:
        with rasterio.open(tif_path) as src:
            arr = src.read(1).astype(float)
            if src.nodata is not None:
                arr[arr == src.nodata] = np.nan
            b = src.bounds
            extent = (b.left, b.right, b.bottom, b.top)
            return arr, extent
    if HAS_PIL:
        img = Image.open(tif_path)
        arr = np.array(img, dtype=float)
        if arr.ndim == 3:
            arr = arr[:, :, 0]
        return arr, fallback_extent
    raise RuntimeError("读取 .tif 文件需要安装 rasterio 或 Pillow。")


def build_demo_data() -> dict:
    """生成仅用于排版与制图流程验证的演示数据（非真实国界，实图请使用自然资源部标准底图）。"""
    rng = np.random.default_rng(42)

    # 演示用区域外轮廓（仅示意「2,1」布局与双层晕边技术效果）
    macro_coords = np.array(
        [
            [96.0, 24.5], [100.5, 22.8], [106.2, 22.5], [112.0, 23.2],
            [117.8, 25.5], [121.2, 30.2], [120.5, 35.4], [118.2, 40.0],
            [112.5, 42.2], [105.0, 41.5], [98.5, 39.2], [94.8, 34.0],
            [94.5, 28.8], [96.0, 24.5],
        ]
    )
    study_coords = np.array(
        [
            [106.2, 29.0], [107.6, 28.8], [109.1, 29.2], [109.6, 30.3],
            [109.2, 31.4], [107.8, 31.8], [106.4, 31.3], [105.8, 30.2],
            [106.2, 29.0],
        ]
    )

    xmin, xmax = 105.5, 109.9
    ymin, ymax = 28.5, 32.1
    gx = np.linspace(xmin, xmax, 240)
    gy = np.linspace(ymin, ymax, 200)
    XX, YY = np.meshgrid(gx, gy)

    # 模拟 DEM 高程（单位 m）
    dem = (
        650
        + 920 * np.exp(-((XX - 108.6) ** 2 / 1.4 + (YY - 31.1) ** 2 / 0.9))
        + 580 * np.exp(-((XX - 106.5) ** 2 / 1.2 + (YY - 29.4) ** 2 / 0.8))
        + 180 * np.sin((XX - xmin) * 2.2) * np.cos((YY - ymin) * 2.4)
        + rng.normal(0, 18, XX.shape)
    )
    dem = np.clip(dem, 120, 2450)

    # 模拟地表温度 LST（单位 °C，与高程呈合理负相关 + 局部热岛）
    lst = (
        34.5
        - 0.0055 * dem
        + 2.8 * np.exp(-((XX - 107.4) ** 2 / 0.6 + (YY - 30.2) ** 2 / 0.5))
        + rng.normal(0, 0.35, XX.shape)
    )

    # 构造研究区多边形掩膜
    from matplotlib.path import Path as MplPath
    poly_path = MplPath(study_coords)
    pts = np.column_stack([XX.ravel(), YY.ravel()])
    mask = poly_path.contains_points(pts).reshape(XX.shape)
    dem_masked = np.where(mask, dem, np.nan)
    lst_masked = np.where(mask, lst, np.nan)

    # 模拟 14 个观测站点
    st_lons, st_lats, st_vals, st_names = [], [], [], []
    idx = 1
    while len(st_lons) < 14:
        lx = float(rng.uniform(106.0, 109.4))
        ly = float(rng.uniform(29.0, 31.6))
        if poly_path.contains_point((lx, ly)):
            st_lons.append(lx)
            st_lats.append(ly)
            st_vals.append(float(rng.uniform(18.0, 42.0)))
            st_names.append(f"S{idx:02d}")
            idx += 1

    stations = pd.DataFrame(
        {"lon": st_lons, "lat": st_lats, "value": st_vals, "name": st_names}
    )

    return {
        "macro_coords": macro_coords,
        "study_coords": study_coords,
        "extent": (xmin, xmax, ymin, ymax),
        "dem": dem_masked,
        "lst": lst_masked,
        "stations": stations,
    }


def draw_dual_halo_polygon(
    ax: plt.Axes,
    coords: np.ndarray,
    land_facecolor: str = "#F5F4EE",
    outer_halo_color: str = "#B2CBE0",
    inner_halo_color: str = "#7EA5C7",
    border_color: str = "#2C3845",
    outer_lw: float = 5.0,
    inner_lw: float = 2.6,
    border_lw: float = 1.0,
    draw_land_fill: bool = True,
) -> MplPolygon:
    """
    绘制国界/研究区内外双层晕边，严格控制 zorder 防止内层晕边被陆地或栅格遮挡：
      - 外层晕边: zorder=2
      - 陆地填充: zorder=3
      - 栅格图层: zorder=4（由调用方绘制）
      - 内层晕边: zorder=5（绑定 clip_path 仅显示在边界内侧）
      - 主边界线: zorder=7
    """
    # 1. 外层晕边
    ax.plot(
        coords[:, 0],
        coords[:, 1],
        color=outer_halo_color,
        linewidth=outer_lw,
        alpha=0.45,
        solid_joinstyle="round",
        zorder=2,
    )

    # 2. 陆地多边形（同时作为内层晕边的裁切模板）
    clip_poly = MplPolygon(
        coords,
        closed=True,
        facecolor=land_facecolor if draw_land_fill else "none",
        edgecolor="none",
        zorder=3,
    )
    ax.add_patch(clip_poly)

    # 3. 内层晕边（位于陆地填充与栅格层之上，仅在多边形内部可见）
    inner_line, = ax.plot(
        coords[:, 0],
        coords[:, 1],
        color=inner_halo_color,
        linewidth=inner_lw * 2.0,
        alpha=0.38,
        solid_joinstyle="round",
        zorder=5,
    )
    inner_line.set_clip_path(clip_poly)

    # 4. 主边界线
    ax.plot(
        coords[:, 0],
        coords[:, 1],
        color=border_color,
        linewidth=border_lw,
        solid_joinstyle="round",
        zorder=7,
    )
    return clip_poly


def add_panel_label(ax: plt.Axes, label: str, fontsize: float) -> None:
    ax.text(
        0.025,
        0.955,
        label,
        transform=ax.transAxes,
        fontname="Times New Roman",
        fontsize=fontsize,
        fontweight="bold",
        va="top",
        ha="left",
        zorder=10,
        bbox=dict(
            boxstyle="round,pad=0.18",
            facecolor="white",
            edgecolor="#D0D7DE",
            linewidth=0.5,
            alpha=0.88,
        ),
    )


def add_north_arrow(ax: plt.Axes, x: float = 0.91, y: float = 0.87, size: float = 0.08) -> None:
    """在子图右上角绘制简洁出版级指北针。"""
    ax.annotate(
        "",
        xy=(x, y + size),
        xytext=(x, y),
        xycoords="axes fraction",
        textcoords="axes fraction",
        arrowprops=dict(arrowstyle="-|>", color="#1F2933", lw=1.1, mutation_scale=10),
        zorder=10,
    )
    ax.text(
        x,
        y + size + 0.015,
        "N",
        transform=ax.transAxes,
        fontname="Times New Roman",
        ha="center",
        va="bottom",
        fontsize=7.5,
        fontweight="bold",
        color="#1F2933",
        zorder=10,
    )


def add_scale_bar(
    ax: plt.Axes,
    length_deg: float,
    label_km: str,
    x_frac: float = 0.06,
    y_frac: float = 0.07,
) -> None:
    """在子图左下角绘制黑白交替线段比例尺。"""
    x0, x1 = ax.get_xlim()
    y0, y1 = ax.get_ylim()
    sx = x0 + (x1 - x0) * x_frac
    sy = y0 + (y1 - y0) * y_frac
    bar_h = (y1 - y0) * 0.016

    half = length_deg / 2.0
    ax.add_patch(
        Rectangle((sx, sy), half, bar_h, facecolor="#1F2933", edgecolor="#1F2933", lw=0.6, zorder=10)
    )
    ax.add_patch(
        Rectangle((sx + half, sy), half, bar_h, facecolor="#FFFFFF", edgecolor="#1F2933", lw=0.6, zorder=10)
    )
    ax.text(sx, sy + bar_h * 1.45, "0", fontsize=6.2, ha="center", va="bottom", zorder=10)
    ax.text(
        sx + length_deg,
        sy + bar_h * 1.45,
        label_km,
        fontsize=6.2,
        ha="center",
        va="bottom",
        zorder=10,
    )


def format_lonlat_ticks(ax: plt.Axes, nx: int = 3, ny: int = 3) -> None:
    x0, x1 = ax.get_xlim()
    y0, y1 = ax.get_ylim()
    xticks = np.linspace(x0 + (x1 - x0) * 0.14, x1 - (x1 - x0) * 0.14, nx)
    yticks = np.linspace(y0 + (y1 - y0) * 0.14, y1 - (y1 - y0) * 0.14, ny)
    ax.set_xticks(xticks)
    ax.set_yticks(yticks)
    ax.set_xticklabels([f"{v:.1f}°E" for v in xticks])
    ax.set_yticklabels([f"{v:.1f}°N" for v in yticks])
    ax.grid(True, linestyle="--", linewidth=0.4, color="#9AA8B6", alpha=0.45, zorder=6)


def extract_largest_exterior(vector_path: str) -> np.ndarray:
    """从 GeoJSON/SHP 提取主要轮廓外环坐标（用于晕边与演示渲染）。"""
    if not HAS_GEO:
        raise RuntimeError("读取矢量文件需要安装 geopandas 与 shapely。")
    gdf = gpd.read_file(vector_path)
    if gdf.crs is not None and gdf.crs.to_epsg() != 4326:
        gdf = gdf.to_crs(epsg=4326)
    geom = gdf.geometry.unary_union
    if geom.geom_type == "MultiPolygon":
        geom = max(geom.geoms, key=lambda g: g.area)
    return np.asarray(geom.exterior.coords)


def render_triptych(args: argparse.Namespace) -> List[Path]:
    style = configure_publication_style(args.layout)
    demo = build_demo_data()

    # 1. 加载矢量底图与研究区边界
    if args.china_vector:
        macro_coords = extract_largest_exterior(args.china_vector)
    else:
        macro_coords = demo["macro_coords"]

    if args.study_vector:
        study_coords = extract_largest_exterior(args.study_vector)
        xmin, ymin = study_coords.min(axis=0)
        xmax, ymax = study_coords.max(axis=0)
        pad_x = (xmax - xmin) * 0.08
        pad_y = (ymax - ymin) * 0.08
        extent = (xmin - pad_x, xmax + pad_x, ymin - pad_y, ymax + pad_y)
    else:
        study_coords = demo["study_coords"]
        extent = demo["extent"]

    # 2. 加载栅格数据（DEM / 专题 TIF）
    if args.dem_tif:
        dem_arr, dem_extent = load_raster(args.dem_tif, extent)
    else:
        dem_arr, dem_extent = demo["dem"], extent

    if args.thematic_tif:
        thm_arr, thm_extent = load_raster(args.thematic_tif, extent)
    else:
        thm_arr, thm_extent = demo["lst"], extent

    # 3. 加载站点 CSV
    if args.stations_csv:
        stations = pd.read_csv(args.stations_csv)
    else:
        stations = demo["stations"]

    # 4. 构建「2,1」精确拼版网格（左侧两图上下高度之和与右侧大图完全齐平）
    fig = plt.figure(
        figsize=(style["width_cm"] * CM_TO_INCH, style["height_cm"] * CM_TO_INCH),
        dpi=args.dpi,
        facecolor="white",
    )
    gs = gridspec.GridSpec(
        nrows=2,
        ncols=2,
        figure=fig,
        width_ratios=[1.0, 1.32],
        height_ratios=[1.0, 1.0],
        wspace=0.42,
        hspace=0.26,
        left=0.075,
        right=0.915,
        top=0.945,
        bottom=0.115,
    )

    ax_a = fig.add_subplot(gs[0, 0])
    ax_b = fig.add_subplot(gs[1, 0])
    ax_c = fig.add_subplot(gs[:, 1])

    # ==================== 子图 (a): 宏观区位图 ====================
    ax_a.set_facecolor("#EEF5FB")
    draw_dual_halo_polygon(
        ax_a,
        macro_coords,
        land_facecolor="#F6F5EF",
        outer_halo_color="#B2CBE0",
        inner_halo_color="#89AECB",
        border_color="#2D3A46",
        outer_lw=4.2,
        inner_lw=2.0,
        border_lw=0.9,
    )
    # 若提供了真实全国标准底图，叠加完整矢量行政区边界
    if args.china_vector and HAS_GEO:
        gdf_cn = gpd.read_file(args.china_vector)
        if gdf_cn.crs is not None and gdf_cn.crs.to_epsg() != 4326:
            gdf_cn = gdf_cn.to_crs(epsg=4326)
        gdf_cn.boundary.plot(ax=ax_a, color="#6C7A89", linewidth=0.45, zorder=6)

    # 高亮研究区位置与红色方框
    ax_a.fill(
        study_coords[:, 0],
        study_coords[:, 1],
        facecolor="#D94A3D",
        edgecolor="#9E2A22",
        linewidth=0.8,
        alpha=0.72,
        zorder=8,
    )
    s_xmin, s_ymin = study_coords.min(axis=0)
    s_xmax, s_ymax = study_coords.max(axis=0)
    ax_a.add_patch(
        Rectangle(
            (s_xmin - 0.5, s_ymin - 0.5),
            (s_xmax - s_xmin) + 1.0,
            (s_ymax - s_ymin) + 1.0,
            facecolor="none",
            edgecolor="#B82924",
            linewidth=1.1,
            zorder=9,
        )
    )
    ax_a.text(
        (s_xmin + s_xmax) / 2.0,
        s_ymin - 1.4,
        "研究区 / Study Area",
        ha="center",
        va="top",
        fontsize=style["base_fs"] - 0.6,
        color="#9E2A22",
        fontweight="bold",
        path_effects=[pe.withStroke(linewidth=1.8, foreground="white")],
        zorder=10,
    )
    mx0, my0 = macro_coords.min(axis=0)
    mx1, my1 = macro_coords.max(axis=0)
    ax_a.set_xlim(mx0 - 2.0, mx1 + 2.0)
    ax_a.set_ylim(my0 - 2.0, my1 + 2.0)
    format_lonlat_ticks(ax_a, nx=3, ny=3)
    add_panel_label(ax_a, "(a)", style["panel_fs"])
    add_north_arrow(ax_a, x=0.91, y=0.76, size=0.11)

    # ==================== 子图 (b): 研究区地形 DEM ====================
    ax_b.set_facecolor("#FFFFFF")
    clip_b = draw_dual_halo_polygon(
        ax_b,
        study_coords,
        land_facecolor="#F7F6F0",
        outer_halo_color="#C7D7C5",
        inner_halo_color="#5B8F6B",
        border_color="#2D3A46",
        outer_lw=4.5,
        inner_lw=2.2,
        border_lw=0.95,
    )
    hypso_cmap = make_hypsometric_cmap()
    im_dem = ax_b.imshow(
        dem_arr,
        extent=dem_extent,
        origin="lower",
        cmap=hypso_cmap,
        interpolation="bilinear",
        aspect="auto",
        zorder=4,
    )
    # 叠加轻微山体阴影增强立体感
    dem_filled = np.nan_to_num(dem_arr, nan=np.nanmedian(dem_arr))
    ls = LightSource(azdeg=315, altdeg=45)
    hs = ls.hillshade(dem_filled, vert_exag=0.05)
    hs_masked = np.where(np.isnan(dem_arr), np.nan, hs)
    ax_b.imshow(
        hs_masked,
        extent=dem_extent,
        origin="lower",
        cmap="gray",
        alpha=0.20,
        aspect="auto",
        zorder=4.2,
    )
    im_dem.set_clip_path(clip_b)

    ax_b.set_xlim(extent[0], extent[1])
    ax_b.set_ylim(extent[2], extent[3])
    format_lonlat_ticks(ax_b, nx=3, ny=3)
    add_panel_label(ax_b, "(b)", style["panel_fs"])
    add_scale_bar(ax_b, length_deg=1.0, label_km="100 km", x_frac=0.06, y_frac=0.07)

    cbar_b = fig.colorbar(im_dem, ax=ax_b, fraction=0.048, pad=0.025, aspect=16)
    cbar_b.set_label("高程 / DEM (m)", fontsize=style["base_fs"] - 0.5)
    cbar_b.ax.tick_params(labelsize=style["base_fs"] - 1.0)

    # ==================== 子图 (c): 右侧专题数据 + 站点分级气泡 ====================
    ax_c.set_facecolor("#FFFFFF")
    clip_c = draw_dual_halo_polygon(
        ax_c,
        study_coords,
        land_facecolor="#FAFAFA",
        outer_halo_color="#E5C5BC",
        inner_halo_color="#C96D5B",
        border_color="#25313C",
        outer_lw=5.2,
        inner_lw=2.5,
        border_lw=1.1,
    )
    im_thm = ax_c.imshow(
        thm_arr,
        extent=thm_extent,
        origin="lower",
        cmap=args.thematic_cmap,
        interpolation="bilinear",
        alpha=0.92,
        aspect="auto",
        zorder=4,
    )
    im_thm.set_clip_path(clip_c)

    # 叠加观测站点分级气泡
    if {"lon", "lat", "value"}.issubset(stations.columns):
        vals = stations["value"].astype(float).to_numpy()
        vmin, vmax = float(np.nanmin(vals)), float(np.nanmax(vals))
        span = max(vmax - vmin, 1e-6)
        sizes = 28.0 + 110.0 * ((vals - vmin) / span)
        sc = ax_c.scatter(
            stations["lon"],
            stations["lat"],
            s=sizes,
            c=vals,
            cmap="viridis",
            edgecolors="#FFFFFF",
            linewidths=0.9,
            alpha=0.95,
            zorder=8,
            label="监测站点",
        )
        if "name" in stations.columns:
            for _, row in stations.iterrows():
                ax_c.text(
                    float(row["lon"]) + 0.06,
                    float(row["lat"]) + 0.04,
                    str(row["name"]),
                    fontsize=style["base_fs"] - 1.3,
                    color="#1A242F",
                    path_effects=[pe.withStroke(linewidth=1.5, foreground="white")],
                    zorder=9,
                )

        # 气泡大小图例（3 级）
        q_vals = np.quantile(vals, [0.15, 0.50, 0.85])
        handles = []
        for qv in q_vals:
            qs = 28.0 + 110.0 * ((qv - vmin) / span)
            handles.append(
                ax_c.scatter(
                    [],
                    [],
                    s=qs,
                    facecolor="#3B6E8C",
                    edgecolor="#FFFFFF",
                    linewidth=0.8,
                    label=f"{qv:.1f}",
                )
            )
        leg = ax_c.legend(
            handles=handles,
            title="站点观测值",
            loc="lower right",
            frameon=True,
            facecolor="white",
            edgecolor="#CBD2D9",
            framealpha=0.92,
            labelspacing=0.6,
            borderpad=0.5,
        )
        leg.set_zorder(10)
        leg.get_title().set_fontsize(style["base_fs"] - 0.7)

    ax_c.set_xlim(extent[0], extent[1])
    ax_c.set_ylim(extent[2], extent[3])
    format_lonlat_ticks(ax_c, nx=4, ny=4)
    add_panel_label(ax_c, "(c)", style["panel_fs"])
    add_north_arrow(ax_c, x=0.93, y=0.84, size=0.09)
    add_scale_bar(ax_c, length_deg=1.0, label_km="100 km", x_frac=0.05, y_frac=0.05)

    cbar_c = fig.colorbar(im_thm, ax=ax_c, fraction=0.036, pad=0.025, aspect=26)
    cbar_c.set_label(args.thematic_label, fontsize=style["base_fs"] - 0.3)
    cbar_c.ax.tick_params(labelsize=style["base_fs"] - 0.8)

    # 底部审图号小注（可选印于图幅底部）
    if args.gs:
        note_text = (
            f"注：底图基于自然资源部标准地图服务网站审图号为 {args.gs} 号的标准地图制作，底图边界无修改。"
            if not args.demo
            else f"演示图件（排版验证用）| 实图请替换为自然资源部标准底图并核对审图号：{args.gs}"
        )
        fig.text(
            0.075,
            0.022,
            note_text,
            ha="left",
            va="bottom",
            fontsize=style["base_fs"] - 1.1,
            color="#4A5568",
        )

    # 5. 多格式导出
    out_prefix = Path(args.out_prefix)
    out_prefix.parent.mkdir(parents=True, exist_ok=True)
    exported: List[Path] = []
    png_for_pptx: Optional[Path] = None

    for fmt in args.formats:
        fmt_lower = fmt.lower()
        if fmt_lower in {"png", "pdf", "svg"}:
            target = out_prefix.with_suffix(f".{fmt_lower}")
            fig.savefig(target, format=fmt_lower, dpi=args.dpi, facecolor="white")
            exported.append(target)
            if fmt_lower == "png":
                png_for_pptx = target

    if "pptx" in [f.lower() for f in args.formats]:
        if not HAS_PPTX:
            print("[警告] 未安装 python-pptx，已跳过 PPTX 导出。", file=sys.stderr)
        else:
            if png_for_pptx is None:
                png_for_pptx = out_prefix.with_suffix(".png")
                fig.savefig(png_for_pptx, format="png", dpi=args.dpi, facecolor="white")
            prs = Presentation()
            prs.slide_width = Cm(25.4)
            prs.slide_height = Cm(14.29)
            slide = prs.slides.add_slide(prs.slide_layouts[6])
            pic_w = Cm(min(style["width_cm"] * 1.15, 22.0))
            slide.shapes.add_picture(str(png_for_pptx), Cm(1.7), Cm(0.8), width=pic_w)
            tx = slide.shapes.add_textbox(Cm(1.7), Cm(12.2), Cm(22.0), Cm(1.6))
            tf = tx.text_frame
            tf.word_wrap = True
            p = tf.paragraphs[0]
            p.text = (
                f"图 1  研究区概况三联图。（a）研究区位置；（b）研究区高程 DEM；（c）{args.thematic_label}。"
                + (f" 注：基于审图号 {args.gs} 标准地图制作，底图边界无修改。" if args.gs else "")
            )
            p.font.size = Pt(10.5)
            pptx_path = out_prefix.with_suffix(".pptx")
            prs.save(str(pptx_path))
            exported.append(pptx_path)

    plt.close(fig)
    return exported


def main() -> int:
    parser = argparse.ArgumentParser(
        description="学术论文「2,1」研究区三联图出版级绘制脚本"
    )
    parser.add_argument("--demo", action="store_true", help="使用内置演示数据生成三联图（验证排版与导出）")
    parser.add_argument("--china-vector", default=None, help="全国/宏观标准底图矢量文件（GeoJSON/SHP）")
    parser.add_argument("--study-vector", default=None, help="研究区边界矢量文件（GeoJSON/SHP）")
    parser.add_argument("--dem-tif", default=None, help="研究区高程 DEM 栅格（.tif）")
    parser.add_argument("--thematic-tif", default=None, help="研究区专题栅格（如地表温度 LST .tif）")
    parser.add_argument("--stations-csv", default=None, help="采样站点 CSV（需包含 lon, lat, value 列，可选 name 列）")
    parser.add_argument("--thematic-label", default="地表温度 / LST (°C)", help="右侧专题图色条标签")
    parser.add_argument("--thematic-cmap", default="RdYlBu_r", help="右侧专题图 Matplotlib 色带名称")
    parser.add_argument("--gs", default="GS(2024)0650", help="底图审图号")
    parser.add_argument("--layout", choices=["full", "half"], default="full", help="版式：full（通栏16.5cm）或 half（半栏8.0cm）")
    parser.add_argument("--dpi", type=int, default=300, help="导出分辨率（建议 300 或 600）")
    parser.add_argument("--out-prefix", default="./triptych_map", help="输出文件路径前缀（不含后缀）")
    parser.add_argument(
        "--formats",
        nargs="+",
        default=["png", "pdf", "svg", "pptx"],
        choices=["png", "pdf", "svg", "pptx"],
        help="导出格式列表",
    )
    args = parser.parse_args()

    if not args.demo and not (args.study_vector or args.dem_tif or args.thematic_tif):
        print("提示：未传入真实数据路径，自动启用 --demo 演示模式。")
        args.demo = True

    exported = render_triptych(args)
    print("三联图导出完成：")
    for p in exported:
        print(f"  - {p.resolve()}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
