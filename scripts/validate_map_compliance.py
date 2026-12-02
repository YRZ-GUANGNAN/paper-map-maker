#!/usr/bin/env python3
"""
学术论文地图审图号合规校验与标准图注生成器。

用法示例:
  python validate_map_compliance.py --gs "GS(2024)0650" --title "研究区地理位置与站点分布" --fig-num "1" --scene cn_journal
  python validate_map_compliance.py --gs "浙S(2023)015" --title "典型流域地形图" --scene thesis --triptych
  python validate_map_compliance.py --gs "GS(2024)0650" --title "Location of the study area" --scene en_journal --missing-hmt
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import asdict, dataclass
from typing import List, Optional

PROVINCE_PREFIXES = (
    "京津沪渝冀豫云辽黑湘皖鲁新苏浙赣鄂桂甘晋蒙陕吉闽贵粤青藏川宁琼"
)

NATIONAL_GS_PATTERN = re.compile(r"^GS\((\d{4})\)(\d{3,5})$")
PROVINCIAL_GS_PATTERN = re.compile(
    rf"^([{PROVINCE_PREFIXES}])S\((\d{{4}})\)(\d{{2,5}})$"
)


@dataclass
class ValidationResult:
    raw_input: str
    normalized_code: str
    valid: bool
    level: str  # national | provincial | unknown
    year: Optional[int]
    warnings: List[str]
    errors: List[str]
    caption_cn: str
    caption_en: str
    checklist: List[str]


def normalize_gs_code(raw: str) -> str:
    """规范化审图号字符串：全角转半角、去首尾空白与末尾'号'字。"""
    s = raw.strip()
    s = s.replace("（", "(").replace("）", ")")
    s = re.sub(r"\s+", "", s)
    if s.endswith("号"):
        s = s[:-1]
    # 统一将开头 gs/s 转为大写
    if s[:2].lower() == "gs":
        s = "GS" + s[2:]
    elif len(s) >= 2 and s[0] in PROVINCE_PREFIXES and s[1].lower() == "s":
        s = s[0] + "S" + s[2:]
    return s


def validate_and_generate(
    raw_gs: str,
    title: str,
    fig_num: str = "1",
    scene: str = "cn_journal",
    source_org: Optional[str] = None,
    missing_hmt: bool = False,
    triptych: bool = False,
    boundary_modified: bool = False,
    title_en: Optional[str] = None,
) -> ValidationResult:
    normalized = normalize_gs_code(raw_gs)
    warnings: List[str] = []
    errors: List[str] = []
    level = "unknown"
    year: Optional[int] = None

    if raw_gs.strip() != normalized and raw_gs.strip() != f"{normalized}号":
        warnings.append(
            f"输入审图号 '{raw_gs}' 含全角括号、空格或大小写不规范，已自动规范化为 '{normalized}'。"
        )

    m_nat = NATIONAL_GS_PATTERN.match(normalized)
    m_prov = PROVINCIAL_GS_PATTERN.match(normalized)

    if m_nat:
        level = "national"
        year = int(m_nat.group(1))
    elif m_prov:
        level = "provincial"
        year = int(m_prov.group(2))
    else:
        errors.append(
            f"审图号 '{normalized}' 格式不合法。国家级应为 GS(YYYY)XXXX（如 GS(2024)0650），"
            f"省级应为 <省简称>S(YYYY)XXX（如 浙S(2023)015）。"
        )

    if year is not None:
        if year < 2016:
            warnings.append(
                f"审图号年份为 {year}，版本较早，建议前往自然资源部/省级标准地图服务网站核实是否有更新版本。"
            )
        elif year > 2026:
            warnings.append(f"审图号年份 {year} 超出当前常规年份范围，请核对原图编号。")

    if boundary_modified:
        errors.append(
            "检测到声明【底图边界已修改】：根据《地图管理条例》，修改标准地图国界/行政边界后"
            "严禁直接套用原审图号，必须恢复未修改标准底图或向自然资源主管部门送审获取新审图号。"
        )

    valid = len(errors) == 0

    # 确定数据来源机构名称
    if source_org:
        org_cn = source_org
    elif level == "national":
        org_cn = "自然资源部标准地图服务网站"
    elif level == "provincial":
        org_cn = f"{normalized[0]}自然资源厅标准地图服务系统"
    else:
        org_cn = "自然资源部标准地图服务网站"

    panel_prefix_cn = "图（a）" if triptych else "该图"
    triptych_desc_cn = (
        "。（a）研究区在中国的地理位置；（b）研究区高程（DEM）；（c）研究区专题数据分布"
        if triptych
        else ""
    )
    hmt_cn = "；港澳台数据暂缺" if missing_hmt else ""

    en_triptych = (
        " (a) Location of the study area in China; (b) Digital Elevation Model (DEM); "
        "(c) Spatial distribution of thematic data."
        if triptych
        else ""
    )

    if boundary_modified:
        note_cn = "【合规阻断】底图边界已被修改，禁止直接沿用原审图号，请更换未修改标准底图或完成官方送审后再生成图注。"
        note_en = "[COMPLIANCE BLOCKED] Base map boundaries were modified; original approval number cannot be reused."
    else:
        note_cn = (
            f"注：{panel_prefix_cn}基于{org_cn}下载的审图号为 {normalized} 号的标准地图制作，"
            f"底图边界无修改{hmt_cn}。"
        )
        en_hmt = (
            " Data for Hong Kong, Macao, and Taiwan are not included in this analysis."
            if missing_hmt
            else ""
        )
        note_en = (
            f"Note: The base map is sourced from the Standard Map Service of the Ministry of Natural Resources of China "
            f"(Approval No. {normalized}), with no modifications to the boundaries.{en_hmt}"
        )

    en_title_text = title_en or title
    if scene == "thesis":
        caption_cn = (
            f"图 {fig_num}  {title}{triptych_desc_cn}\n"
            f"Fig. {fig_num}  {en_title_text}\n"
            f"{note_cn}"
        )
        caption_en = f"Fig. {fig_num}  {en_title_text}.{en_triptych} {note_en}"
    elif scene == "en_journal":
        caption_cn = f"图 {fig_num}  {title}{triptych_desc_cn}\n{note_cn}"
        caption_en = f"Fig. {fig_num} {en_title_text}.{en_triptych} {note_en}"
    else:  # cn_journal
        caption_cn = f"图 {fig_num}  {title}{triptych_desc_cn}\n{note_cn}"
        caption_en = f"Fig. {fig_num} {en_title_text}.{en_triptych} {note_en}"

    checklist = [
        "[ ] 审图号与实际下载使用的标准地图原件编号完全一致（禁止张冠李戴）",
        "[ ] 台湾省、海南岛、钓鱼岛、赤尾屿完整呈现，台湾省陆地底色与大陆一致",
        "[ ] 中国全图包含完整南海诸岛及断续线（九段线/十段线）附图，陆地色与主图一致",
        "[ ] 国界线（含藏南、阿克赛钦）及海岸线未做编辑、平滑或非等比例拉伸",
        "[ ] 采样点、图例、比例尺、指北针与文字注记未压盖国界线及重要岛屿",
        "[ ] 矢量导出（SVG/PDF）保留可编辑文本字体（宋体 + Times New Roman），分辨率 >= 300 DPI",
    ]

    return ValidationResult(
        raw_input=raw_gs,
        normalized_code=normalized,
        valid=valid,
        level=level,
        year=year,
        warnings=warnings,
        errors=errors,
        caption_cn=caption_cn,
        caption_en=caption_en,
        checklist=checklist,
    )


def main() -> int:
    parser = argparse.ArgumentParser(
        description="学术论文地图审图号合规校验与标准图注生成器"
    )
    parser.add_argument("--gs", required=True, help="审图号，如 GS(2024)0650 或 浙S(2023)015")
    parser.add_argument("--title", default="研究区地理位置与专题分布图", help="中文图题")
    parser.add_argument("--title-en", default=None, help="英文图题（硕博双语/英文期刊可选）")
    parser.add_argument("--fig-num", default="1", help="图号，如 1 或 2-1")
    parser.add_argument(
        "--scene",
        choices=["cn_journal", "thesis", "en_journal"],
        default="cn_journal",
        help="目标场景：cn_journal（中文期刊）、thesis（硕博论文）、en_journal（英文期刊）",
    )
    parser.add_argument("--source-org", default=None, help="自定义底图发布机构名称")
    parser.add_argument("--missing-hmt", action="store_true", help="标注港澳台数据暂缺")
    parser.add_argument("--triptych", action="store_true", help="启用三联图 (a)(b)(c) 图注模板")
    parser.add_argument(
        "--boundary-modified",
        action="store_true",
        help="声明底图边界已被修改（将触发合规阻断提示）",
    )
    parser.add_argument("--json", action="store_true", help="以 JSON 格式输出结果")
    args = parser.parse_args()

    result = validate_and_generate(
        raw_gs=args.gs,
        title=args.title,
        fig_num=args.fig_num,
        scene=args.scene,
        source_org=args.source_org,
        missing_hmt=args.missing_hmt,
        triptych=args.triptych,
        boundary_modified=args.boundary_modified,
        title_en=args.title_en,
    )

    if args.json:
        print(json.dumps(asdict(result), ensure_ascii=False, indent=2))
        return 0 if result.valid else 2

    status = "PASS（格式合规）" if result.valid else "FAIL（存在合规阻断）"
    print(f"=== 审图号校验结果: {status} ===")
    print(f"规范审图号: {result.normalized_code} | 级别: {result.level} | 年份: {result.year}")

    if result.errors:
        print("\n[错误 / 阻断项]")
        for e in result.errors:
            print(f"  - {e}")

    if result.warnings:
        print("\n[提示 / 警告]")
        for w in result.warnings:
            print(f"  - {w}")

    print("\n[推荐图注]")
    if args.scene == "en_journal":
        print(result.caption_en)
    else:
        print(result.caption_cn)

    print("\n[投稿/上知网前红线自查表]")
    for item in result.checklist:
        print(f"  {item}")

    return 0 if result.valid else 2


if __name__ == "__main__":
    sys.exit(main())
