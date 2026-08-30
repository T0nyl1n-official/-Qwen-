# 地震断层识别 Demo

该文件夹包含模型权重、示例图片和独立推理代码，可以直接作为一个完整 Demo 发送给其他人。

## 文件说明

```text
demo/
├── best.pt              最佳模型权重
├── model.py             UNet 模型结构
├── run_demo.py          PyCharm 直接运行入口
├── requirements.txt     Python 依赖
├── input/example.png    示例地震剖面
└── output/              推理结果
```

## 在 PyCharm 中运行

1. 使用 PyCharm 打开 `demo` 文件夹。
2. Python 版本选择 3.10 或更高版本。
3. 安装依赖：`pip install -r requirements.txt`。
4. 打开 `run_demo.py`，右键选择“运行 run_demo”。

不填写任何参数时，程序会自动分析 `input/example.png`。

## 使用自己的图片

可以把 `run_demo.py` 顶部的 `DEFAULT_IMAGE` 改成自己的图片路径，也可以在 PyCharm 的运行配置中填写：

```text
--image D:\your_data\seismic.png
```

支持 PNG、JPG、JPEG、TIF 和 TIFF 等 Pillow 可以读取的图片格式。

## 输出结果

程序会在 `output` 文件夹生成：

- `*_mask.png`：二值断层掩膜。
- `*_probability.png`：断层概率图。
- `*_overlay.png`：断层区域叠加效果图。
- `*_result.json`：模型、阈值和断层像素统计信息。

默认阈值为 `0.70`，模型输入尺寸为 `256 x 256`。脚本会保持输出图片与原图尺寸一致。
