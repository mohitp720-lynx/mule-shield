"""
model.py
--------
Graph Neural Network model definitions for AML mule detection.

Provides two architectures:
  - AMLGraphSAGE  : GraphSAGE with mean aggregation (fast, robust)
  - AMLGATNet     : Graph Attention Network (more expressive, slower)

Both output a per-node risk score in [0, 1].
"""

import torch
import torch.nn as nn
import torch.nn.functional as F

from torch_geometric.nn import SAGEConv, GATConv, BatchNorm


# ── GraphSAGE model ───────────────────────────────────────────────────────────

class AMLGraphSAGE(nn.Module):
    """
    3-layer GraphSAGE for node-level binary classification (mule detection).

    Architecture
    ------------
    Input (8 node features)
      → Linear(8 → 64) + ReLU + Dropout
      → SAGEConv(64 → 128) + BatchNorm + ReLU + Dropout
      → SAGEConv(128 → 64) + BatchNorm + ReLU + Dropout
      → SAGEConv(64 → 32)  + BatchNorm + ReLU
      → Linear(32 → 1) + Sigmoid
    """

    def __init__(self, in_channels: int = 8, dropout: float = 0.3):
        super().__init__()
        self.dropout = dropout

        # Input projection
        self.input_proj = nn.Sequential(
            nn.Linear(in_channels, 64),
            nn.ReLU(),
            nn.Dropout(dropout),
        )

        # GNN layers
        self.conv1 = SAGEConv(64, 128)
        self.bn1   = BatchNorm(128)

        self.conv2 = SAGEConv(128, 64)
        self.bn2   = BatchNorm(64)

        self.conv3 = SAGEConv(64, 32)
        self.bn3   = BatchNorm(32)

        # Classifier head
        self.classifier = nn.Sequential(
            nn.Linear(32, 16),
            nn.ReLU(),
            nn.Dropout(dropout),
            nn.Linear(16, 1),
            nn.Sigmoid(),
        )

    def forward(self, x: torch.Tensor, edge_index: torch.Tensor) -> torch.Tensor:
        x = self.input_proj(x)

        x = self.conv1(x, edge_index)
        x = self.bn1(x)
        x = F.relu(x)
        x = F.dropout(x, p=self.dropout, training=self.training)

        x = self.conv2(x, edge_index)
        x = self.bn2(x)
        x = F.relu(x)
        x = F.dropout(x, p=self.dropout, training=self.training)

        x = self.conv3(x, edge_index)
        x = self.bn3(x)
        x = F.relu(x)

        return self.classifier(x).squeeze(-1)   # shape: [N]

    def embed(self, x: torch.Tensor, edge_index: torch.Tensor) -> torch.Tensor:
        """Return 32-dim node embeddings (before classifier head)."""
        x = self.input_proj(x)
        x = F.relu(self.bn1(self.conv1(x, edge_index)))
        x = F.relu(self.bn2(self.conv2(x, edge_index)))
        x = F.relu(self.bn3(self.conv3(x, edge_index)))
        return x


# ── GAT model ────────────────────────────────────────────────────────────────

class AMLGATNet(nn.Module):
    """
    3-layer Graph Attention Network alternative.
    Uses multi-head attention for more expressive neighbor aggregation.
    """

    def __init__(self, in_channels: int = 8, heads: int = 4, dropout: float = 0.3):
        super().__init__()
        self.dropout = dropout

        self.input_proj = nn.Sequential(
            nn.Linear(in_channels, 64),
            nn.ELU(),
            nn.Dropout(dropout),
        )

        self.conv1 = GATConv(64,  32, heads=heads, dropout=dropout)
        self.conv2 = GATConv(32 * heads, 32, heads=heads, dropout=dropout)
        self.conv3 = GATConv(32 * heads, 16, heads=1, concat=False, dropout=dropout)

        self.classifier = nn.Sequential(
            nn.Linear(16, 1),
            nn.Sigmoid(),
        )

    def forward(self, x: torch.Tensor, edge_index: torch.Tensor) -> torch.Tensor:
        x = self.input_proj(x)
        x = F.elu(self.conv1(x, edge_index))
        x = F.dropout(x, p=self.dropout, training=self.training)
        x = F.elu(self.conv2(x, edge_index))
        x = F.dropout(x, p=self.dropout, training=self.training)
        x = self.conv3(x, edge_index)
        return self.classifier(x).squeeze(-1)


# ── factory ──────────────────────────────────────────────────────────────────

def build_model(arch: str = "sage", **kwargs) -> nn.Module:
    """
    Factory function.

    Parameters
    ----------
    arch : 'sage' | 'gat'
    """
    arch = arch.lower()
    if arch == "sage":
        return AMLGraphSAGE(**kwargs)
    elif arch == "gat":
        return AMLGATNet(**kwargs)
    else:
        raise ValueError(f"Unknown architecture '{arch}'. Choose 'sage' or 'gat'.")
