---
name: academic-map-cartography
description: >-
  学术论文地图审图号合规审查、标准图注生成、研究区「2,1」三联图出版级绘制与离线交互式制图工作台。
  当用户提到论文地图、审图号（GS/省S）、自然资源部标准地图、研究区概况图、区位图、三联图、
  2,1拼版、国界晕边、DEM/地表温度tif叠加、站点分级气泡图、期刊半栏/通栏版式、矢量导出（SVG/PDF/PPT）
  或准备国内期刊投稿、硕博学位论文上知网前核查地图合规性时，务必触发本技能。
---

# 学术论文地图审图号合规与研究区三联图绘制（Academic Map Cartography）

本技能覆盖中文期刊投稿、硕博学位论文（知网收录）及英文 SCI/SSCI 期刊中**研究区概况图与专题地图**的全链路：从**国家版图与审图号合规红线**、**标准图注生成**，到**「2,1」研究区三联图脚本化出版级出图**与**离线 HTML 交互式出图工作台**。

---

## 一、核心工作流（4 步法）

在协助用户制作或核查论文地图时，按以下顺序执行：

### Step 1：确认底图来源与审图号合规性
1. **核验底图来源**：涉及中国全图、分省图、流域图或世界地图时，必须采用**自然资源部标准地图服务系统**（`http://bzdt.ch.mnr.gov.cn/`）或**省级自然资源厅**发布的标准地图。严禁使用来源不明的网图、未核实开源 GeoJSON（如漏绘南海诸岛、藏南、阿克赛钦、钓鱼岛、赤尾屿的底图）。
2. **判断“免审”还是“送审”**：
   - 直接使用标准地图底图、仅叠加研究区红框/采样点/柱状图等专题要素且**未改动任何国界线/省界线/海岸线/重要岛屿** → 可免送审，但**必须**在图注中完整标注审图号与“底图边界无修改”声明。
   - 若对国界/行政边界进行了编辑、非等比例缩放变形、裁切漏绘南海诸岛或台湾省 → 违反“底图无修改”原则，**禁止**套用原审图号，必须重新绘制或按规定送审。
3. 详细规则与退稿避坑清单见 [`references/map-approval-compliance.md`](references/map-approval-compliance.md)。

### Step 2：生成与校验规范图注（含审图号）
使用 [`scripts/validate_map_compliance.py`](scripts/validate_map_compliance.py) 校验审图号格式（如 `GS(2024)0650号`、`京S(2023)123号`）并生成符合目标场景（国内中文期刊 / 硕博学位论文 / 英文 SCI 期刊）的标准图注。
更多已发表论文实景图注范例见 [`references/caption-templates.md`](references/caption-templates.md)。

```bash
python scripts/validate_map_compliance.py \
  --gs "GS(2024)0650" \
  --title "研究区地理位置与采样站点分布" \
  --fig-num "1" \
  --scene cn_journal
```

### Step 3：选择出图方式（脚本化三联图 vs 离线交互式网页）
根据用户需求和数据形态选择：

- **方案 A：Python 脚本化出版级「2,1」三联图**（推荐用于可复现论文绘图、DEM/地表温度 `.tif` 栅格叠加、精确版心尺寸控制与多格式批量导出）
  - 布局结构：左侧上下两图（`(a)` 全国位置图 + `(b)` 研究区地形 DEM）+ 右侧大图（`(c)` 专题数据/地表温度/站点分布图），通过 `GridSpec` 实现**「2,1」自动拼版与图框上下精确齐平**。
  - 关键制图细节：国界内外双层晕边（严格控制 `zorder` 防止内层晕边被陆地多边形遮挡）、经纬网、线段比例尺、指北针、宋体 + Times New Roman 混排、半栏（`8.0 cm`）/ 通栏（`16.5 cm`）切换。
  - 一键导出：`PNG`（300/600 DPI）、`PDF`（TrueType 字体嵌入）、`SVG`（`fonttype=none`，可直接拖入 Adobe Illustrator 编辑文字）、`PPTX`（含图件与可编辑图注框）。
  - 详见 [`references/triptych-cartography-spec.md`](references/triptych-cartography-spec.md) 与 [`scripts/render_triptych_map.py`](scripts/render_triptych_map.py)。

- **方案 B：单文件离线 HTML 交互式出图工作台**（适合快速拖拽站点 CSV 与标准底图 GeoJSON、实时微调视觉参数）
  - 打开 [`assets/offline-map-studio.html`](assets/offline-map-studio.html)（纯本地运行，不联网、不上传任何科研数据）。
  - 支持拖入底图文件与站点 CSV、调整国界内外双层晕边与图层顺序、分级配色与气泡大小、经纬网密度、宋体 / Times New Roman、半栏 / 通栏预设，并直接导出高清 PNG 与可编辑 SVG。

### Step 4：交付前红线复核
在将最终图件交给用户或插入论文前，逐项核对：
1. **版图完整**：台湾省、海南岛、南海诸岛（九段线/十段线附图）、钓鱼岛、赤尾屿完整无缺，南海诸岛附图陆地底色与主图一致。
2. **图层顺序**：国界线与内/外晕边未被栅格或陆地填充层遮挡；专题要素未压盖国界线和重要岛屿。
3. **字体与尺寸**：中文宋体、英文/数字 Times New Roman（或期刊指定的 Arial），水体名用斜体；印刷字号落在 6 pt–9 pt 区间，半栏 7–8.5 cm、通栏 14–17.5 cm。
4. **矢量可编辑**：导出 SVG/PDF 后文字未转曲（Illustrator 可直接双击修改字号与注记位置）。
5. **图注一致**：图注中的审图号与所下载标准底图原件**完全一致**，且明确写出“底图边界无修改”。

---

## 二、目录与按需阅读索引

| 文件 | 用途 | 何时读取 |
| :--- | :--- | :--- |
| `references/map-approval-compliance.md` | 自然资源部/省级标准地图获取、免审与送审界定、高频退稿红线 | 审图号答疑、合规审查、底图选型时 |
| `references/caption-templates.md` | 中文期刊、硕博论文、英文 SCI/SSCI 标准图注与审图号位置范例 | 撰写或修改论文图题与图注时 |
| `references/triptych-cartography-spec.md` | 「2,1」三联图排版几何、国界晕边图层顺序、DEM/TIF 色带、字体与导出规范 | 设计三联图布局、排查图层遮挡或调配色时 |
| `scripts/validate_map_compliance.py` | 审图号正则校验、红线自检清单、中英文规范图注生成器 | 需要校验审图号或自动输出标准图注时 |
| `scripts/render_triptych_map.py` | 出版级「2,1」三联图生成脚本（支持 GeoJSON/SHP + `.tif` + CSV，导出 PNG/PDF/SVG/PPTX） | 需要自动化生成或复现论文三联图时 |
| `assets/offline-map-studio.html` | 零依赖单文件离线网页出图工具（双击即用，不上传数据） | 需要交互式拖拽调图并导出 SVG/PNG 时 |
