"""EfficientNet model factory for Oxford breed classification."""

from __future__ import annotations

from torch import nn
from torchvision.models import (
    EfficientNet_B0_Weights,
    EfficientNet_B3_Weights,
    efficientnet_b0,
    efficientnet_b3,
)


SUPPORTED_MODELS = ("efficientnet_b0", "efficientnet_b3")


def build_model(
    model_name: str,
    num_classes: int,
    pretrained: bool = True,
    freeze_backbone: bool = True,
):
    if model_name == "efficientnet_b0":
        weights = EfficientNet_B0_Weights.DEFAULT if pretrained else None
        model = efficientnet_b0(weights=weights)
    elif model_name == "efficientnet_b3":
        weights = EfficientNet_B3_Weights.DEFAULT if pretrained else None
        model = efficientnet_b3(weights=weights)
    else:
        raise ValueError(f"Unsupported model {model_name!r}; choose from {SUPPORTED_MODELS}")

    if freeze_backbone:
        for parameter in model.features.parameters():
            parameter.requires_grad = False

    in_features = model.classifier[-1].in_features
    model.classifier[-1] = nn.Linear(in_features, num_classes)
    return model
