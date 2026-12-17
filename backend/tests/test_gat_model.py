import unittest

import torch
from torch_geometric.data import Data

from gat_model import CodeLensGATv2


class TestCodeLensGATv2(unittest.TestCase):

    def _data(self, with_edges=True):
        x = torch.rand(4, 12)
        if with_edges:
            edge_index = torch.tensor(
                [[0, 1, 2, 3], [1, 2, 3, 0]], dtype=torch.long
            )
            edge_type = torch.tensor([0, 0, 1, 1], dtype=torch.long)
        else:
            edge_index = torch.empty((2, 0), dtype=torch.long)
            edge_type = torch.empty((0,), dtype=torch.long)
        return Data(x=x, edge_index=edge_index, edge_type=edge_type)

    def test_forward_returns_expected_shapes(self):
        model = CodeLensGATv2(input_dim=12, hidden_channels=16, heads=4)
        model.eval()
        output = model(self._data(), target_index=0, candidate_indices=[1, 2, 3])

        self.assertEqual(tuple(output["node_embeddings"].shape), (4, 16))
        self.assertEqual(tuple(output["pair_embeddings"].shape), (3, 16))
        self.assertEqual(tuple(output["impact_logits"].shape), (3, 2))
        self.assertEqual(tuple(output["risk_logits"].shape), (3, 3))

    def test_forward_supports_graph_without_edges(self):
        model = CodeLensGATv2()
        model.eval()
        output = model(self._data(with_edges=False), 0, [1])
        self.assertEqual(tuple(output["impact_logits"].shape), (1, 2))

    def test_gradients_flow_through_model(self):
        model = CodeLensGATv2()
        model.train()
        output = model(self._data(), 0, [1, 2])
        loss = output["impact_logits"].sum() + output["risk_logits"].sum()
        loss.backward()
        self.assertIsNotNone(model.conv1.lin_l.weight.grad)
        self.assertIsNotNone(model.impact_head.weight.grad)
        self.assertIsNotNone(model.risk_head.weight.grad)

    def test_invalid_feature_width_is_rejected(self):
        model = CodeLensGATv2(input_dim=12)
        data = Data(
            x=torch.rand(4, 10),
            edge_index=torch.empty((2, 0), dtype=torch.long),
            edge_type=torch.empty((0,), dtype=torch.long),
        )
        with self.assertRaisesRegex(ValueError, "Expected x"):
            model(data, 0, [1])

    def test_invalid_candidate_index_is_rejected(self):
        model = CodeLensGATv2()
        model.eval()
        with self.assertRaisesRegex(IndexError, "candidate_indices"):
            model(self._data(), 0, [8])


if __name__ == "__main__":
    unittest.main()
