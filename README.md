# 论文地图制作（academic-map-cartography）

面向国内中文核心期刊投稿、硕博学位论文（知网收录）与英文 SCI/SSCI 论文的**地图审图号合规审查与研究区「2,1」三联图出版级制图技能（Agent Skill）**。

## 核心能力

1. **审图号与国家版图合规手册**（[`references/map-approval-compliance.md`](references/map-approval-compliance.md)）
   - 自然资源部标准地图服务系统与省级平台底图获取路径
   - “底图无修改”免审条件与必须送审的红线界定
   - 台湾省、南海诸岛、钓鱼岛/赤尾屿、藏南/阿克赛钦等高频退稿避坑自查清单
2. **中英文论文标准图注库与校验器**（[`references/caption-templates.md`](references/caption-templates.md) + [`scripts/validate_map_compliance.py`](scripts/validate_map_compliance.py)）
   - 自动校验 `GS(YYYY)XXXX`（国家级）与 `<省简称>S(YYYY)XXX`（省级）审图号格式
   - 一键生成中文期刊、硕博学位论文双语、英文 SCI 期刊标准图注（支持三联图与港澳台暂缺说明）
   - 声明底图边界被修改时自动触发合规阻断告警
3. **「2,1」研究区三联图出版级绘制脚本**（[`scripts/render_triptych_map.py`](scripts/render_triptych_map.py)）
   - 左上 `(a)` 宏观位置图 + 左下 `(b)` 研究区 DEM 高程图 + 右侧 `(c)` 专题数据/站点分级气泡图，外框上下精确齐平
   - 严格控制 `zorder` 与 `clip_path` 实现国界内外双层晕边，彻底解决内层晕边被陆地/栅格遮挡问题
   - 支持 GeoJSON/SHP 矢量底图、DEM / 地表温度 `.tif` 栅格与站点 CSV
   - 支持半栏（`8.0 cm`）/ 通栏（`16.5 cm`）、宋体 + Times New Roman，一键导出 `PNG / PDF / SVG / PPTX`（SVG 保留可编辑 `<text>` 文本供 Adobe Illustrator 直接改字）
4. **单文件离线 HTML 交互式出图工作台**（[`assets/offline-map-studio.html`](assets/offline-map-studio.html)）
   - 零外部依赖、双击打开、纯本地运行、不联网、不上传科研数据
   - 支持拖入 GeoJSON 与 CSV、调节图层顺序、双层晕边、分级气泡、经纬网、字体与半栏/通栏版式，导出 300 DPI PNG 与可编辑 SVG

## 快速开始

### 1. 校验审图号并生成标准图注
```bash
python scripts/validate_map_compliance.py \
  --gs "GS(2024)0650" \
  --title "研究区地理位置与采样站点分布" \
  --fig-num "1" \
  --scene cn_journal \
  --triptych
```

### 2. 运行三联图演示模式（四格式一键导出）
```bash
python scripts/render_triptych_map.py \
  --demo \
  --layout full \
  --out-prefix ./out/fig1_triptych \
  --formats png pdf svg pptx
```

### 3. 打开离线交互式工作台
直接用浏览器双击打开 `assets/offline-map-studio.html`。

## 目录结构

```text
academic-map-cartography/
├── SKILL.md
├── README.md
├── references/
│   ├── map-approval-compliance.md
│   ├── caption-templates.md
│   └── triptych-cartography-spec.md
├── scripts/
│   ├── validate_map_compliance.py
│   └── render_triptych_map.py
├── assets/
│   └── offline-map-studio.html
└── evals/
    └── evals.json
```
