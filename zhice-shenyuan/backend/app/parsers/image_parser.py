"""图像解析器。

调用 Qwen-VL (qwen-vl-max) 进行图像理解，支持：
- 地震剖面图、地质图、测井曲线图、岩心照片识别
- 结构化提取：层位 (strata)、断层 (faults)、异常体 (anomalies)、岩性分界 (lithology)

Mock 模式 (USE_MOCK_LLM=true) 返回预设地质图像分析结果。
真实模式调用阿里云百炼 Qwen-VL-Max，并解析结构化 JSON 输出。
"""

import json
import re
from pathlib import Path
from typing import Any

from loguru import logger

from app.services.qwen_client import get_qwen_client


# 视觉理解提示词（要求结构化 JSON 输出）
_VISION_PROMPT = (
    "你是一位资深油气勘探地质专家。请分析这张图像（地震剖面图 / 地质图 / "
    "测井曲线 / 岩心照片 / 其他），识别并结构化输出以下要素。\n"
    "请严格返回 JSON 对象，字段如下：\n"
    "{\n"
    '  "description": "图像整体描述（图像类型、主要特征、地质意义）",\n'
    '  "strata": [{"name": "层位名称(如T1/T2/某组)", "depth": "深度或时间", "feature": "特征"}],\n'
    '  "faults": [{"name": "断层编号", "orientation": "走向/倾向", "feature": "性质与特征"}],\n'
    '  "anomalies": [{"name": "异常体名称", "type": "类型(振幅/速度/属性异常)", "location": "位置", "significance": "地质意义"}],\n'
    '  "lithology": [{"name": "界面名称", "type": "岩性分界类型", "feature": "上下岩性差异"}]\n'
    "}\n"
    "若某类要素在图像中不存在，返回空数组 []。不要输出 JSON 以外的内容。"
)


async def parse_image(
    file_path: Path, use_vision_model: bool = True
) -> dict[str, Any]:
    """解析图像文件。

    Args:
        file_path: 图像路径
        use_vision_model: 是否调用 Qwen-VL 进行视觉理解

    Returns:
        结构化解析结果：
        {
            "file_name", "width", "height", "format", "mode",
            "description", "strata": [], "faults": [],
            "anomalies": [], "lithology": [],
            "raw_response", "metadata"
        }
    """
    file_path = Path(file_path)
    if not file_path.exists():
        raise FileNotFoundError(f"图像文件不存在: {file_path}")

    logger.info(f"开始解析图像: {file_path.name}")

    result: dict[str, Any] = {
        "file_name": file_path.name,
        "width": 0,
        "height": 0,
        "format": "",
        "mode": "",
        "description": "",
        "strata": [],
        "faults": [],
        "anomalies": [],
        "lithology": [],
        "raw_response": "",
        "metadata": {},
        "fault_segmentation": None,
    }

    # ===== 提取基本元信息 =====
    try:
        from PIL import Image

        with Image.open(str(file_path)) as img:
            result["width"] = img.width
            result["height"] = img.height
            result["format"] = img.format or ""
            result["mode"] = img.mode or ""
        logger.info(
            f"图像元信息: {file_path.name} | "
            f"{result['width']}x{result['height']} | {result['format']}"
        )
    except ImportError:
        logger.warning("Pillow 未安装，跳过图像元信息提取")
        result["metadata"]["note"] = "Pillow 未安装，无法提取图像元信息"
    except Exception as e:
        logger.warning(f"图像元信息提取失败: {e}")

    # ===== 断层分割（PyTorch UNet，有权重时启用，独立于 Qwen 视觉理解） =====
    try:
        from app.services.fault_segmenter import get_segmenter

        seg_result = await get_segmenter().segment(str(file_path))
        result["fault_segmentation"] = seg_result
        if seg_result.get("available"):
            logger.info(
                f"断层分割完成: {file_path.name} | "
                f"ratio={seg_result.get('fault_pixel_ratio')}"
            )
    except Exception as e:
        logger.warning(f"断层分割调用失败: {e}")
        result["fault_segmentation"] = {"available": False, "message": str(e)}

    if not use_vision_model:
        return result

    client = get_qwen_client()

    # ===== Mock 模式：返回预设地质图像分析结果 =====
    if client.is_mock:
        preset = _mock_geological_image_result()
        result.update(preset)
        result["metadata"]["vision_model"] = "mock"
        logger.info(f"图像解析完成（Mock 预设）: {file_path.name}")
        return result

    # ===== 真实模式：调用 Qwen-VL-Max =====
    try:
        raw = await client.vision(
            prompt=_VISION_PROMPT, image_path=str(file_path)
        )
        result["raw_response"] = raw
        parsed = _extract_json(raw)
        if parsed:
            result["description"] = parsed.get("description", raw)
            result["strata"] = parsed.get("strata", []) or []
            result["faults"] = parsed.get("faults", []) or []
            result["anomalies"] = parsed.get("anomalies", []) or []
            result["lithology"] = parsed.get("lithology", []) or []
        else:
            result["description"] = raw
        result["metadata"]["vision_model"] = client.mode
        logger.info(f"图像解析完成（Qwen-VL）: {file_path.name}")
    except Exception as e:
        logger.error(f"Qwen-VL 调用失败: {e}")
        result["description"] = f"视觉理解失败: {e}"
        result["metadata"]["vision_error"] = str(e)

    return result


def _extract_json(text: str) -> dict[str, Any] | None:
    """从 Qwen-VL 文本响应中提取 JSON 对象。"""
    if not text:
        return None
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass
    m = re.search(r"```(?:json)?\s*([\s\S]*?)\s*```", text)
    if m:
        try:
            return json.loads(m.group(1))
        except json.JSONDecodeError:
            pass
    m = re.search(r"\{[\s\S]*\}", text)
    if m:
        try:
            return json.loads(m.group(0))
        except json.JSONDecodeError:
            pass
    return None


def _mock_geological_image_result() -> dict[str, Any]:
    """Mock 模式预设地质图像分析结果。"""
    return {
        "description": (
            "图像类型：地震剖面图。剖面揭示二叠系-三叠系碳酸盐岩地层，"
            "可见 5 套主要反射层（T1-T5），3 条北东-南西走向主断层，"
            "T3-T4 反射层之间发育 2 处振幅异常体，推测为有利储集相带。"
            "剖面中部可见背斜构造，幅度约 80ms。"
        ),
        "strata": [
            {"name": "T1", "depth": "约 2800ms", "feature": "连续强反射，区域性标志层"},
            {"name": "T2", "depth": "约 3100ms", "feature": "中振幅反射，岩性界面"},
            {"name": "T3", "depth": "约 3450ms", "feature": "弱反射，储层发育段顶界"},
            {"name": "T4", "depth": "约 3750ms", "feature": "中强反射，储层发育段底界"},
            {"name": "T5", "depth": "约 4100ms", "feature": "连续反射，基底界面"},
        ],
        "faults": [
            {"name": "F1", "orientation": "NE-SW 走向，SE 倾向", "feature": "正断层，断距约 60ms，活动期次早于 T2"},
            {"name": "F2", "orientation": "NE-SW 走向，NW 倾向", "feature": "正断层，断距约 40ms，控制异常体分布"},
            {"name": "F3", "orientation": "近 SN 走向", "feature": "走滑性质，切割 T3-T4 储层段"},
        ],
        "anomalies": [
            {
                "name": "A1",
                "type": "振幅异常（低幅）",
                "location": "T3-T4 之间，F1 与 F2 夹持带",
                "significance": "推测裂缝-溶蚀型储集相带，有利甜点区",
            },
            {
                "name": "A2",
                "type": "振幅异常（低幅）",
                "location": "T3-T4 之间，背斜核部",
                "significance": "推测构造裂缝发育带，高产气层对应区",
            },
        ],
        "lithology": [
            {
                "name": "T2 界面",
                "type": "岩性分界",
                "feature": "上下振幅差异显著，上覆泥岩下覆灰岩",
            },
            {
                "name": "T3-T4 段",
                "type": "储层岩性段",
                "feature": "碳酸盐岩溶蚀孔洞发育段，与异常体对应",
            },
        ],
        "raw_response": "（Mock 预设地质图像分析结果）",
    }
