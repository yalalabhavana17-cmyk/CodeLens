"""Optional GATv2 model for CodeLens impact discovery and risk prediction.

This module defines trainable heads only. It does not provide meaningful
predictions until trained on independently collected, behavior-based labels.
Static BFS results remain the source of confirmed dependency evidence.
"""

import torch
from torch import nn
from torch.nn import functional as F
from torch_geometric.nn import GATv2Conv


class CodeLensGATv2(nn.Module):
    """Encode a function graph and score target/candidate function pairs.

    Expected Data fields:
      * x: float tensor [num_nodes, num_features]
      * edge_index: long tensor [2, num_edges]
      * edge_type: long tensor [num_edges], 0=calls, 1=called_by

    The impact head is binary (not impacted / potentially impacted).
    The risk head has three configurable classes (low / medium / high by
    convention); class semantics must be fixed in the training dataset.
    """

    EDGE_TYPE_COUNT = 2

    def __init__(
        self,
        input_dim=12,
        hidden_channels=32,
        heads=4,
        dropout=0.3,
        risk_classes=3,
    ):
        super().__init__()
        if input_dim <= 0 or hidden_channels <= 0 or heads <= 0:
            raise ValueError("input_dim, hidden_channels, and heads must be positive.")
        if risk_classes < 2:
            raise ValueError("risk_classes must be at least 2.")

        self.input_dim = input_dim
        self.hidden_channels = hidden_channels
        self.dropout = dropout
        self.risk_classes = risk_classes

        self.conv1 = GATv2Conv(
            input_dim,
            hidden_channels,
            heads=heads,
            concat=True,
            dropout=dropout,
            edge_dim=self.EDGE_TYPE_COUNT,
        )
        encoded_dim = hidden_channels * heads
        self.conv2 = GATv2Conv(
            encoded_dim,
            hidden_channels,
            heads=heads,
            concat=False,
            dropout=dropout,
            edge_dim=self.EDGE_TYPE_COUNT,
        )

        # [target, candidate, |target-candidate|, target*candidate]
        pair_dim = hidden_channels * 4
        self.pair_projection = nn.Sequential(
            nn.Linear(pair_dim, hidden_channels),
            nn.ReLU(),
            nn.Dropout(dropout),
        )
        self.impact_head = nn.Linear(hidden_channels, 2)
        self.risk_head = nn.Linear(hidden_channels, risk_classes)

    def encode(self, data):
        """Return one learned embedding per function node."""
        x = data.x
        edge_index = data.edge_index

        if x.ndim != 2 or x.shape[1] != self.input_dim:
            raise ValueError(
                f"Expected x with shape [num_nodes, {self.input_dim}], "
                f"received {tuple(x.shape)}."
            )
        if edge_index.ndim != 2 or edge_index.shape[0] != 2:
            raise ValueError("edge_index must have shape [2, num_edges].")

        edge_type = getattr(data, "edge_type", None)
        if edge_type is None:
            edge_type = torch.zeros(
                edge_index.shape[1], dtype=torch.long, device=edge_index.device
            )
        if edge_type.ndim != 1 or edge_type.numel() != edge_index.shape[1]:
            raise ValueError("edge_type must contain one value per edge.")
        if edge_type.numel() and (
            torch.any(edge_type < 0) or torch.any(edge_type >= self.EDGE_TYPE_COUNT)
        ):
            raise ValueError("edge_type values must be 0 (calls) or 1 (called_by).")

        edge_attr = F.one_hot(
            edge_type.to(torch.long), num_classes=self.EDGE_TYPE_COUNT
        ).to(dtype=x.dtype)

        x = F.dropout(x, p=self.dropout, training=self.training)
        x = self.conv1(x, edge_index, edge_attr=edge_attr)
        x = F.elu(x)
        x = F.dropout(x, p=self.dropout, training=self.training)
        x = self.conv2(x, edge_index, edge_attr=edge_attr)
        return x

    def forward(self, data, target_index, candidate_indices):
        """Score candidates relative to one changed target function.

        Returns raw logits, not probabilities. Apply softmax only after a
        trained checkpoint is loaded and its calibration is evaluated.
        """
        embeddings = self.encode(data)
        candidates = torch.as_tensor(
            candidate_indices, dtype=torch.long, device=embeddings.device
        ).reshape(-1)
        target = torch.as_tensor(
            target_index, dtype=torch.long, device=embeddings.device
        ).reshape(())

        if embeddings.shape[0] == 0:
            raise ValueError("Cannot score pairs for an empty function graph.")
        if target.item() < 0 or target.item() >= embeddings.shape[0]:
            raise IndexError("target_index is outside the graph node range.")
        if candidates.numel() and (
            torch.any(candidates < 0) or torch.any(candidates >= embeddings.shape[0])
        ):
            raise IndexError("candidate_indices contains an invalid graph node index.")

        target_embedding = embeddings[target].expand(candidates.numel(), -1)
        candidate_embeddings = embeddings[candidates]
        pair_features = torch.cat(
            (
                target_embedding,
                candidate_embeddings,
                torch.abs(target_embedding - candidate_embeddings),
                target_embedding * candidate_embeddings,
            ),
            dim=-1,
        )
        pair_embedding = self.pair_projection(pair_features)

        return {
            "node_embeddings": embeddings,
            "pair_embeddings": pair_embedding,
            "impact_logits": self.impact_head(pair_embedding),
            "risk_logits": self.risk_head(pair_embedding),
        }
