import unittest

from dependency_analyzer import analyze_dependencies
from feature_extractor import extract_node_features
from graph_builder import build_function_graph
from graph_tensor_adapter import build_gat_inputs, to_pyg_data


class TestGraphTensorAdapter(unittest.TestCase):

    def _inputs(self, sources=None):
        sources = sources or {
            "a.py": "def alpha():\n    return beta()\n\ndef beta():\n    return 1\n",
            "b.py": "def isolated():\n    return 0\n",
        }
        dependencies = analyze_dependencies(sources)
        graph = build_function_graph(dependencies)
        features = extract_node_features(graph, sources)
        return graph, build_gat_inputs(graph, features)

    def test_node_features_follow_graph_node_order(self):
        graph, inputs = self._inputs()
        self.assertEqual(inputs["node_ids"], [node["id"] for node in graph["nodes"]])
        self.assertEqual(len(inputs["x"]), len(graph["nodes"]))
        self.assertEqual(len(inputs["x"][0]), len(inputs["feature_names"]))
        self.assertEqual(len(inputs["source_mask"]), len(graph["nodes"]))

    def test_call_and_reverse_edges_are_encoded(self):
        graph, inputs = self._inputs()
        self.assertEqual(inputs["statistics"]["directed_edge_count"], 2)
        self.assertEqual(inputs["statistics"]["calls_edge_count"], 1)
        self.assertEqual(inputs["statistics"]["called_by_edge_count"], 1)
        self.assertEqual(len(inputs["edge_index"]), 2)
        self.assertEqual(len(inputs["edge_index"][0]), 2)

        call = graph["call_edges"][0]
        reverse = graph["reverse_edges"][0]
        self.assertEqual(
            inputs["edge_index"][0][0],
            graph["node_index"][call["source"]],
        )
        self.assertEqual(
            inputs["edge_index"][1][0],
            graph["node_index"][call["target"]],
        )
        self.assertEqual(
            inputs["edge_index"][0][1],
            graph["node_index"][reverse["source"]],
        )
        self.assertEqual(
            inputs["edge_index"][1][1],
            graph["node_index"][reverse["target"]],
        )

    def test_empty_graph_has_correct_edge_shape(self):
        graph, inputs = self._inputs({"empty.py": "VALUE = 3\n"})
        self.assertEqual(inputs["x"], [])
        self.assertEqual(inputs["edge_index"], [[], []])
        self.assertEqual(inputs["edge_type"], [])

    def test_pyg_conversion_gives_clear_optional_dependency_error(self):
        _, inputs = self._inputs()
        try:
            import torch
            import torch_geometric
        except ImportError:
            with self.assertRaisesRegex(RuntimeError, "PyTorch and PyTorch Geometric"):
                to_pyg_data(inputs)
        else:
            data = to_pyg_data(inputs)
            self.assertEqual(tuple(data.edge_index.shape), (2, 2))
            self.assertEqual(data.x.shape[0], len(inputs["node_ids"]))


if __name__ == "__main__":
    unittest.main()
