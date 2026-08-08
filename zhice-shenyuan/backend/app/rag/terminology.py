"""油气勘探术语表。

提供领域术语定义，用于：
1. 文本实体识别与标注
2. 为 LLM 提供领域知识上下文
3. 验证假设中术语使用的准确性
4. 构建术语-向量映射辅助检索
"""

from typing import Any


# 术语分类
CATEGORY_GEOLOGY = "地质"
CATEGORY_RESERVOIR = "储层"
CATEGORY_SOURCE_ROCK = "烃源岩"
CATEGORY_SEAL = "盖层"
CATEGORY_TRAP = "圈闭"
CATEGORY_MIGRATION = "运移"
CATEGORY_SEISMIC = "地震勘探"
CATEGORY_WELL_LOG = "测井"
CATEGORY_SWEET_SPOT = "甜点区"
CATEGORY_PETROPHYSICS = "岩石物理"


TERMINOLOGY: dict[str, dict[str, Any]] = {
    # ===== 地质基础 =====
    "盆地": {
        "category": CATEGORY_GEOLOGY,
        "definition": "地壳上长期沉降、接受沉积的构造单元，是油气生成和聚集的基本地质单元。",
        "synonyms": ["沉积盆地"],
    },
    "层系": {
        "category": CATEGORY_GEOLOGY,
        "definition": "盆地中某一时代或层段的岩石组合，是油气勘探的基本目标层段。",
        "synonyms": ["地层", "层组"],
    },
    "岩性": {
        "category": CATEGORY_GEOLOGY,
        "definition": "岩石的物理和化学性质，包括矿物成分、结构、构造等。",
        "synonyms": ["岩石类型"],
    },
    "构造": {
        "category": CATEGORY_GEOLOGY,
        "definition": "岩层在地应力作用下发生的变形和变位，包括褶皱、断层等。",
        "synonyms": ["地质构造"],
    },
    "断层": {
        "category": CATEGORY_GEOLOGY,
        "definition": "岩层沿破裂面发生明显相对位移的构造现象，可作为油气运移通道或遮挡条件。",
        "synonyms": ["断裂"],
    },
    "裂缝": {
        "category": CATEGORY_GEOLOGY,
        "definition": "岩石中未发生明显位移的破裂面，是碳酸盐岩等储层的重要储渗空间。",
        "synonyms": ["微裂缝", "裂缝带"],
    },
    "碳酸盐岩": {
        "category": CATEGORY_GEOLOGY,
        "definition": "由碳酸盐矿物（方解石、白云石）组成的沉积岩，是重要的储层类型。",
        "synonyms": ["灰岩", "白云岩"],
    },
    "碎屑岩": {
        "category": CATEGORY_GEOLOGY,
        "definition": "由碎屑物质经搬运、沉积、成岩形成的沉积岩，如砂岩、粉砂岩。",
        "synonyms": ["砂岩", "粉砂岩"],
    },

    # ===== 储层 =====
    "储层": {
        "category": CATEGORY_RESERVOIR,
        "definition": "具有储集空间和渗流能力、能够储存和产出油气的岩层。",
        "synonyms": ["储集层", "储油层"],
    },
    "孔隙度": {
        "category": CATEGORY_RESERVOIR,
        "definition": "岩石中孔隙体积占总体积的百分比，衡量储层储集能力的关键参数。",
        "synonyms": ["孔隙率", "POR"],
    },
    "渗透率": {
        "category": CATEGORY_RESERVOIR,
        "definition": "岩石允许流体通过能力的度量，单位为毫达西(mD)，衡量储层渗流能力。",
        "synonyms": ["PERM", "渗透系数"],
    },
    "有效厚度": {
        "category": CATEGORY_RESERVOIR,
        "definition": "储层中具有工业产能的厚度，用于储量计算。",
        "synonyms": ["净厚度", "净产层"],
    },
    "溶蚀作用": {
        "category": CATEGORY_RESERVOIR,
        "definition": "地下水溶解岩石矿物形成次生孔隙的地质过程，是碳酸盐岩储层发育的重要机制。",
        "synonyms": ["溶蚀改造", "溶解作用"],
    },
    "热液流体": {
        "category": CATEGORY_RESERVOIR,
        "definition": "来自深部高温含矿物质的流体，可改造储层物性，形成溶蚀孔隙。",
        "synonyms": ["热液", "深部流体"],
    },

    # ===== 烃源岩 =====
    "烃源岩": {
        "category": CATEGORY_SOURCE_ROCK,
        "definition": "能够生成并排出油气的富含有机质的岩石，是油气成藏的物质基础。",
        "synonyms": ["生油岩", "源岩"],
    },
    "有机碳": {
        "category": CATEGORY_SOURCE_ROCK,
        "definition": "岩石中有机碳的含量(TOC)，是评价烃源岩生烃能力的重要指标。",
        "synonyms": ["TOC", "总有机碳"],
    },
    "成熟度": {
        "category": CATEGORY_SOURCE_ROCK,
        "definition": "烃源岩中有机质热演化程度，Ro(镜质体反射率)是常用指标。",
        "synonyms": ["热演化程度", "Ro"],
    },

    # ===== 盖层 =====
    "盖层": {
        "category": CATEGORY_SEAL,
        "definition": "覆盖在储层之上、能够阻止油气向上逸散的低渗透岩层。",
        "synonyms": ["封闭层", "盖岩"],
    },
    "保存条件": {
        "category": CATEGORY_SEAL,
        "definition": "盖层封盖能力、断层封闭性等因素的综合，决定油气能否长期保存。",
        "synonyms": ["封盖条件"],
    },

    # ===== 圈闭 =====
    "圈闭": {
        "category": CATEGORY_TRAP,
        "definition": "适合油气聚集的地质空间，由储层、盖层和遮挡条件组成。",
        "synonyms": ["油气圈闭"],
    },
    "岩性圈闭": {
        "category": CATEGORY_TRAP,
        "definition": "由岩性变化形成的圈闭，如砂岩透镜体、上倾尖灭等。",
        "synonyms": ["地层圈闭"],
    },
    "构造圈闭": {
        "category": CATEGORY_TRAP,
        "definition": "由构造变形（褶皱、断层）形成的圈闭。",
        "synonyms": [],
    },

    # ===== 运移 =====
    "运移": {
        "category": CATEGORY_MIGRATION,
        "definition": "油气从烃源岩向储层移动的过程，包括初次运移和二次运移。",
        "synonyms": ["油气运移"],
    },
    "充注": {
        "category": CATEGORY_MIGRATION,
        "definition": "油气进入储层并充填孔隙空间的过程。",
        "synonyms": ["油气充注"],
    },

    # ===== 地震勘探 =====
    "地震属性": {
        "category": CATEGORY_SEISMIC,
        "definition": "从地震数据中提取的几何、动力学、运动学特征参数，用于预测储层和流体。",
        "synonyms": ["地震属性分析"],
    },
    "地震剖面": {
        "category": CATEGORY_SEISMIC,
        "definition": "地震反射波的二维显示图，反映地下地质结构。",
        "synonyms": ["地震剖面图"],
    },
    "振幅": {
        "category": CATEGORY_SEISMIC,
        "definition": "地震波振动的最大幅度，与岩性、流体含量相关。",
        "synonyms": ["地震振幅"],
    },
    "频率": {
        "category": CATEGORY_SEISMIC,
        "definition": "地震波的振动频率，可用于识别岩性和流体类型。",
        "synonyms": ["主频"],
    },
    "相干体": {
        "category": CATEGORY_SEISMIC,
        "definition": "反映地震道之间相似性的属性体，用于识别断层和裂缝带。",
        "synonyms": ["相干分析"],
    },

    # ===== 测井 =====
    "伽马值": {
        "category": CATEGORY_WELL_LOG,
        "definition": "自然伽马测井值，反映岩石中放射性元素含量，用于识别岩性和泥质含量。",
        "synonyms": ["GR", "自然伽马"],
    },
    "电阻率": {
        "category": CATEGORY_WELL_LOG,
        "definition": "岩石导电能力的度量，用于判断含油气性，含油气层电阻率通常较高。",
        "synonyms": ["RT", "深电阻率"],
    },
    "声波时差": {
        "category": CATEGORY_WELL_LOG,
        "definition": "声波在岩石中传播单位距离所需时间，与孔隙度和岩性相关。",
        "synonyms": ["AC", "声波"],
    },
    "密度": {
        "category": CATEGORY_WELL_LOG,
        "definition": "岩石体积密度测井值，用于计算孔隙度和识别岩性。",
        "synonyms": ["DEN", "体积密度"],
    },
    "中子孔隙度": {
        "category": CATEGORY_WELL_LOG,
        "definition": "基于中子测井的孔隙度测量值，与密度孔隙度交会可识别气层。",
        "synonyms": ["CNL", "中子"],
    },

    # ===== 甜点区 =====
    "甜点区": {
        "category": CATEGORY_SWEET_SPOT,
        "definition": "储层中物性最好、含油气性最高的区域，是勘探开发的首选目标。",
        "synonyms": ["甜点", "有利区"],
    },
    "甜点区预测": {
        "category": CATEGORY_SWEET_SPOT,
        "definition": "利用多源数据综合预测甜点区空间分布的技术。",
        "synonyms": ["有利区预测"],
    },

    # ===== 岩石物理 =====
    "含油气饱和度": {
        "category": CATEGORY_PETROPHYSICS,
        "definition": "岩石孔隙中油气体积占孔隙流体总体积的百分比。",
        "synonyms": ["含油饱和度", "Sw"],
    },
    "束缚水饱和度": {
        "category": CATEGORY_PETROPHYSICS,
        "definition": "岩石孔隙中不可流动的水所占体积百分比，影响储层有效渗透率。",
        "synonyms": ["Swirr"],
    },
}


def get_terms_by_category(category: str) -> list[dict[str, Any]]:
    """获取指定分类下的所有术语。

    Args:
        category: 术语分类名称

    Returns:
        该分类下的术语列表 [{term, definition, synonyms}]
    """
    return [
        {"term": term, "definition": info["definition"], "synonyms": info.get("synonyms", [])}
        for term, info in TERMINOLOGY.items()
        if info["category"] == category
    ]


def extract_terms(text: str) -> list[str]:
    """从文本中提取出现的术语。

    Args:
        text: 输入文本

    Returns:
        匹配到的术语列表
    """
    matched: list[str] = []
    for term, info in TERMINOLOGY.items():
        if term in text:
            matched.append(term)
            continue
        # 检查同义词
        for syn in info.get("synonyms", []):
            if syn and syn in text:
                matched.append(term)
                break
    return matched


def build_terminology_context(max_terms: int = 30) -> str:
    """构建术语表上下文字符串，供 LLM prompt 使用。

    Args:
        max_terms: 最多包含的术语数

    Returns:
        格式化的术语表文本
    """
    lines = ["【油气勘探核心术语表】"]
    for i, (term, info) in enumerate(TERMINOLOGY.items()):
        if i >= max_terms:
            break
        syns = "、".join(info.get("synonyms", []))
        syn_str = f"（同义：{syns}）" if syns else ""
        lines.append(f"- {term}[{info['category']}]: {info['definition']}{syn_str}")
    return "\n".join(lines)
