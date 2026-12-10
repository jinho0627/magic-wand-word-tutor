"""전문가 모델: IMU 6축 시계열 → 알파벳 분류 1D-CNN."""
import torch
import torch.nn as nn


class GestureCNN(nn.Module):
    def __init__(self, n_classes, n_ch=6):
        super().__init__()

        def block(cin, cout):
            return nn.Sequential(nn.Conv1d(cin, cout, 5, padding=2), nn.BatchNorm1d(cout), nn.ReLU(), nn.MaxPool1d(2))

        self.features = nn.Sequential(block(n_ch, 32), block(32, 64), block(64, 96))  # 64 -> 8
        self.head = nn.Sequential(nn.AdaptiveAvgPool1d(1), nn.Flatten(), nn.Dropout(0.3), nn.Linear(96, n_classes))

    def forward(self, x):  # x: (B, 6, T)
        return self.head(self.features(x))
