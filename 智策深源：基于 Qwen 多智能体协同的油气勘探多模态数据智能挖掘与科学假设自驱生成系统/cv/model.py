"""UNet architecture used by the fault segmentation checkpoint."""

from __future__ import annotations

import torch
from torch import nn


class ConvBlock(nn.Sequential):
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
    def __init__(self, in_channels: int = 1, base_channels: int = 32) -> None:
        super().__init__()
        channels = [base_channels * (2**index) for index in range(4)]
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
