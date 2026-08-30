"""地震断层分割服务（PyTorch UNet）。

移植自 Qwen_main/cv/model.py（UNet 定义）和 cv/run_demo.py（推理逻辑），
封装为单例服务，权重路径可配置，无权重时优雅降级。

设计要点：
- 懒加载：首次调用 segment() 时才加载权重，避免启动阻塞
- 无权重降级：fault_model_path 为 None 或文件不存在时 is_available=False，
  segment() 返回降级提示，不抛异常
- 异步接口：torch 推理是同步的，用 asyncio.to_thread 包装
- 单例模式：get_segmenter() 全局复用
"""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
from typing import Any

from loguru import logger

from app.config import get_settings


# ============================================================
# UNet 模型定义（移植自 Qwen_main/cv/model.py）
# ============================================================
try:
    import torch  # type: ignore
    from torch import nn  # type: ignore

    class ConvBlock(nn.Sequential):
        """双卷积块（Conv-BN-ReLU ×2）。"""

        def __init__(self, in_channels: int, out_channels: int) -> None:
            super().__init__(
                nn.Conv2d(in_channels, out_channels, 3, padding=1, bias=False),
                nn.BatchNorm2d(out_channels),
                nn.ReLU(inplace=True),
                nn.Conv2d(out_channels, out_channels, 3, padding=1, bias=False),
                nn.BatchNorm2d(out_channels),
                nn.ReLU(inplace=True),
            )

    class UNet(nn.Module):
        """UNet 语义分割网络（编码器-瓶颈-解码器）。"""

        def __init__(self, in_channels: int = 1, base_channels: int = 32) -> None:
            super().__init__()
            channels = [base_channels * (2**i) for i in range(4)]
            self.encoders = nn.ModuleList()
            previous = in_channels
            for channel in channels:
                self.encoders.append(ConvBlock(previous, channel))
                previous = channel

            self.pool = nn.MaxPool2d(2)
            self.bottleneck = ConvBlock(channels[-1], channels[-1] * 2)
            self.upconvs = nn.ModuleList()
            self.decoders = nn.ModuleList()
            previous = channels[-1] * 2
            for channel in reversed(channels):
                self.upconvs.append(nn.ConvTranspose2d(previous, channel, 2, stride=2))
                self.decoders.append(ConvBlock(channel * 2, channel))
                previous = channel
            self.head = nn.Conv2d(channels[0], 1, 1)

        def forward(self, inputs: torch.Tensor) -> torch.Tensor:
            skips = []
            value = inputs
            for encoder in self.encoders:
                value = encoder(value)
                skips.append(value)
                value = self.pool(value)

            value = self.bottleneck(value)
            for upconv, decoder, skip in zip(self.upconvs, self.decoders, reversed(skips)):
                value = upconv(value)
                if value.shape[-2:] != skip.shape[-2:]:
                    value = nn.functional.interpolate(
                        value, size=skip.shape[-2:], mode="bilinear", align_corners=False
                    )
                value = decoder(torch.cat([skip, value], dim=1))
            return self.head(value)

    _TORCH_AVAILABLE = True
except ImportError:
    _TORCH_AVAILABLE = False
    UNet = None  # type: ignore[assignment]
    logger.warning("[fault] torch 未安装，断层分割不可用。pip install torch")


class FaultSegmenter:
    """地震断层分割服务（单例）。

    加载 UNet 权重，对地震剖面图进行像素级断层分割，
    输出二值 mask / 概率图 / 叠加图 / 结果 JSON。
    """

    def __init__(self) -> None:
        self._settings = get_settings()
        self._initialized = False
        self._available = False
        self._model: Any = None  # UNet 实例
        self._image_size: int = 256
        self._checkpoint: dict[str, Any] = {}
        self._device: Any = None  # torch.device

    @property
    def is_available(self) -> bool:
        """是否已加载权重可用。"""
        return self._available

    def _ensure_initialized(self) -> None:
        """懒加载权重。无权重或 torch 缺失时设置 _available=False。"""
        if self._initialized:
            return
        self._initialized = True

        if not _TORCH_AVAILABLE:
            return

        model_path = self._settings.fault_model_abs
        if model_path is None or not model_path.is_file():
            if model_path is not None:
                logger.warning(f"[fault] 权重文件不存在或非文件: {model_path}")
            return

        try:
            # 设备选择
            device_name = self._settings.fault_device
            if device_name == "auto":
                device_name = "cuda" if torch.cuda.is_available() else "cpu"
            if device_name == "cuda" and not torch.cuda.is_available():
                raise RuntimeError("CUDA 不可用")
            self._device = torch.device(device_name)

            checkpoint = torch.load(model_path, map_location=self._device, weights_only=False)
            if checkpoint.get("model_name") != "unet":
                logger.warning(f"[fault] 不支持的模型类型: {checkpoint.get('model_name')}")
                return

            model_kwargs = checkpoint.get("model_kwargs", {})
            self._model = UNet(
                in_channels=int(model_kwargs.get("in_channels", 1)),
                base_channels=int(model_kwargs.get("base_channels", 32)),
            ).to(self._device)
            self._model.load_state_dict(checkpoint["state_dict"])
            self._model.eval()
            self._image_size = int(checkpoint.get("image_size", 256))
            self._checkpoint = checkpoint
            self._available = True
            logger.info(
                f"[fault] UNet 权重加载完成: {model_path} | device={device_name} | "
                f"image_size={self._image_size}"
            )
        except Exception as e:
            logger.warning(f"[fault] 权重加载失败，断层分割不可用: {e}")

    def _prepare_image(self, image_path: str) -> tuple[Any, tuple[int, int]]:
        """读取并预处理图像为模型输入张量。返回 (tensor, original_size)。"""
        from PIL import Image
        import numpy as np

        image = Image.open(image_path)
        original_size = image.size  # (width, height)
        resized = image.convert("L").resize(
            (self._image_size, self._image_size), Image.Resampling.BILINEAR
        )
        values = np.asarray(resized, dtype=np.float32) / 255.0
        values = (values - values.mean()) / max(float(values.std()), 1e-6)
        tensor = torch.from_numpy(values[None, None, ...].copy())
        return tensor, original_size, image

    def _predict(
        self, tensor: Any, original_size: tuple[int, int]
    ) -> tuple[Any, Any]:
        """执行推理，返回 (probabilities, original_image)。"""
        import numpy as np

        with torch.inference_mode():
            probabilities = torch.sigmoid(self._model(tensor.to(self._device)))
            probabilities = torch.nn.functional.interpolate(
                probabilities,
                size=(original_size[1], original_size[0]),
                mode="bilinear",
                align_corners=False,
            )
        return probabilities[0, 0].cpu().numpy()

    def _save_results(
        self,
        image: Any,
        probabilities: Any,
        output_dir: Path,
        sample_id: str,
    ) -> dict[str, Any]:
        """保存 mask / probability / overlay / result.json。"""
        import numpy as np
        from PIL import Image

        output_dir.mkdir(parents=True, exist_ok=True)
        threshold = self._settings.fault_threshold
        binary_mask = probabilities >= threshold

        mask_path = output_dir / f"{sample_id}_mask.png"
        probability_path = output_dir / f"{sample_id}_probability.png"
        overlay_path = output_dir / f"{sample_id}_overlay.png"

        Image.fromarray(binary_mask.astype(np.uint8) * 255).save(mask_path)
        Image.fromarray((probabilities * 255).clip(0, 255).astype(np.uint8)).save(
            probability_path
        )

        base = image.convert("RGB")
        red_layer = Image.new("RGB", base.size, color=(235, 55, 45))
        highlighted = Image.blend(base, red_layer, alpha=0.58)
        mask_image = Image.fromarray(binary_mask.astype(np.uint8) * 255)
        Image.composite(highlighted, base, mask_image).save(overlay_path)

        fault_pixels = int(binary_mask.sum())
        total_pixels = int(binary_mask.size)
        return {
            "available": True,
            "sample_id": sample_id,
            "model": self._checkpoint.get("model_version", "unet-fault-v1"),
            "device": str(self._device),
            "threshold": threshold,
            "image_width": image.width,
            "image_height": image.height,
            "fault_pixels": fault_pixels,
            "fault_pixel_ratio": round(fault_pixels / total_pixels, 6) if total_pixels else 0.0,
            "outputs": {
                "mask": str(mask_path),
                "probability": str(probability_path),
                "overlay": str(overlay_path),
            },
        }

    async def segment(
        self, image_path: str, output_dir: str | Path | None = None
    ) -> dict[str, Any]:
        """对地震剖面图执行断层分割。

        Args:
            image_path: 输入图像路径
            output_dir: 输出目录（None 时用 storage/parsed）

        Returns:
            分割结果字典；不可用时返回 {available: False, message: ...}
        """
        self._ensure_initialized()
        if not self._available:
            return {
                "available": False,
                "message": "未配置断层分割模型权重或权重加载失败",
            }

        path = Path(image_path)
        if not path.exists():
            return {"available": False, "message": f"图像不存在: {image_path}"}

        out_dir = Path(output_dir) if output_dir else self._settings.parsed_abs
        sample_id = path.stem

        def _run() -> dict[str, Any]:
            tensor, original_size, image = self._prepare_image(image_path)
            probabilities = self._predict(tensor, original_size)
            return self._save_results(image, probabilities, out_dir, sample_id)

        try:
            result = await asyncio.to_thread(_run)
            logger.info(
                f"[fault] 断层分割完成: {path.name} | "
                f"fault_ratio={result.get('fault_pixel_ratio')}"
            )
            return result
        except Exception as e:
            logger.warning(f"[fault] 断层分割失败: {e}")
            return {"available": False, "message": f"分割失败: {e}"}


# ===== 单例 =====
_segmenter: FaultSegmenter | None = None


def get_segmenter() -> FaultSegmenter:
    """获取全局断层分割服务单例。"""
    global _segmenter
    if _segmenter is None:
        _segmenter = FaultSegmenter()
    return _segmenter


def reset_segmenter() -> FaultSegmenter:
    """强制重新初始化断层分割服务（配置变更后调用）。"""
    global _segmenter
    _segmenter = FaultSegmenter()
    logger.info("[fault] FaultSegmenter 已重置")
    return _segmenter
