"""PyCharm-friendly demo for seismic fault segmentation."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import torch
from PIL import Image

from model import UNet


DEMO_DIR = Path(__file__).resolve().parent
DEFAULT_IMAGE = DEMO_DIR / "input" / "example.png"
DEFAULT_MODEL = DEMO_DIR / "best.pt"
DEFAULT_OUTPUT = DEMO_DIR / "output"
DEFAULT_THRESHOLD = 0.70


def load_model(model_path: Path, device: torch.device) -> tuple[UNet, int, dict]:
    checkpoint = torch.load(model_path, map_location=device, weights_only=False)
    if checkpoint.get("model_name") != "unet":
        raise ValueError(f"Unsupported model type: {checkpoint.get('model_name')}")

    model_kwargs = checkpoint.get("model_kwargs", {})
    model = UNet(
        in_channels=int(model_kwargs.get("in_channels", 1)),
        base_channels=int(model_kwargs.get("base_channels", 32)),
    ).to(device)
    model.load_state_dict(checkpoint["state_dict"])
    model.eval()
    return model, int(checkpoint.get("image_size", 256)), checkpoint


def prepare_image(image: Image.Image, image_size: int) -> torch.Tensor:
    resized = image.convert("L").resize((image_size, image_size), Image.Resampling.BILINEAR)
    values = np.asarray(resized, dtype=np.float32) / 255.0
    values = (values - values.mean()) / max(float(values.std()), 1e-6)
    return torch.from_numpy(values[None, None, ...].copy())


def predict(
    model: UNet,
    tensor: torch.Tensor,
    original_size: tuple[int, int],
    device: torch.device,
) -> np.ndarray:
    with torch.inference_mode():
        probabilities = torch.sigmoid(model(tensor.to(device)))
        probabilities = torch.nn.functional.interpolate(
            probabilities,
            size=(original_size[1], original_size[0]),
            mode="bilinear",
            align_corners=False,
        )
    return probabilities[0, 0].cpu().numpy()


def save_results(
    image: Image.Image,
    probabilities: np.ndarray,
    output_dir: Path,
    sample_id: str,
    threshold: float,
    device: torch.device,
    checkpoint: dict,
) -> dict:
    output_dir.mkdir(parents=True, exist_ok=True)
    binary_mask = probabilities >= threshold

    mask_path = output_dir / f"{sample_id}_mask.png"
    probability_path = output_dir / f"{sample_id}_probability.png"
    overlay_path = output_dir / f"{sample_id}_overlay.png"
    result_path = output_dir / f"{sample_id}_result.json"

    Image.fromarray(binary_mask.astype(np.uint8) * 255).save(mask_path)
    Image.fromarray((probabilities * 255).clip(0, 255).astype(np.uint8)).save(probability_path)

    base = image.convert("RGB")
    red_layer = Image.new("RGB", base.size, color=(235, 55, 45))
    highlighted = Image.blend(base, red_layer, alpha=0.58)
    mask_image = Image.fromarray(binary_mask.astype(np.uint8) * 255)
    Image.composite(highlighted, base, mask_image).save(overlay_path)

    fault_pixels = int(binary_mask.sum())
    total_pixels = int(binary_mask.size)
    result = {
        "sample_id": sample_id,
        "model": checkpoint.get("model_version", "unet-fault-v1"),
        "device": str(device),
        "threshold": threshold,
        "image_width": image.width,
        "image_height": image.height,
        "fault_pixels": fault_pixels,
        "fault_pixel_ratio": round(fault_pixels / total_pixels, 6),
        "outputs": {
            "mask": str(mask_path),
            "probability": str(probability_path),
            "overlay": str(overlay_path),
        },
    }
    result_path.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    return result


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Run seismic fault segmentation")
    parser.add_argument("--image", type=Path, default=DEFAULT_IMAGE)
    parser.add_argument("--model", type=Path, default=DEFAULT_MODEL)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--threshold", type=float, default=DEFAULT_THRESHOLD)
    parser.add_argument("--device", choices=["auto", "cpu", "cuda"], default="auto")
    return parser


def main() -> None:
    args = build_parser().parse_args()
    if not args.image.is_file():
        raise FileNotFoundError(f"Input image not found: {args.image}")
    if not args.model.is_file():
        raise FileNotFoundError(f"Model checkpoint not found: {args.model}")
    if not 0.0 < args.threshold < 1.0:
        raise ValueError("Threshold must be between 0 and 1")

    device_name = args.device
    if device_name == "auto":
        device_name = "cuda" if torch.cuda.is_available() else "cpu"
    if device_name == "cuda" and not torch.cuda.is_available():
        raise RuntimeError("CUDA was requested but is not available")
    device = torch.device(device_name)

    image = Image.open(args.image)
    model, image_size, checkpoint = load_model(args.model, device)
    tensor = prepare_image(image, image_size)
    probabilities = predict(model, tensor, image.size, device)
    result = save_results(
        image,
        probabilities,
        args.output,
        args.image.stem,
        args.threshold,
        device,
        checkpoint,
    )

    print("Inference finished")
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
