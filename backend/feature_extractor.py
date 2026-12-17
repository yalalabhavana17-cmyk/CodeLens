"""Extract numeric, static-analysis-safe features for function graph nodes.

Features are derived from Python AST and the graph built by graph_builder.
No uploaded source code is executed.
"""

import ast
from collections import Counter, defaultdict


FEATURE_NAMES = [
    "loc",
    "cyclomatic_complexity",
    "fan_in",
    "fan_out",
    "parameter_count",
    "return_count",
    "exception_handler_count",
    "is_method",
    "is_async",
    "cross_file_calls_out",
    "cross_file_calls_in",
    "is_api_endpoint",
]


class _FunctionBodyMetrics(ast.NodeVisitor):
    """Count metrics in one function body, excluding nested scopes."""

    def __init__(self):
        self.return_count = 0
        self.exception_handler_count = 0
        self.complexity = 1

    def visit_FunctionDef(self, node):
        # The root function is visited manually; nested functions are separate nodes.
        return

    visit_AsyncFunctionDef = visit_FunctionDef

    def visit_Lambda(self, node):
        return

    def visit_ClassDef(self, node):
        return

    def visit_Return(self, node):
        self.return_count += 1
        self.generic_visit(node)

    def visit_If(self, node):
        self.complexity += 1
        self.generic_visit(node)

    def visit_For(self, node):
        self.complexity += 1
        self.generic_visit(node)

    visit_AsyncFor = visit_For

    def visit_While(self, node):
        self.complexity += 1
        self.generic_visit(node)

    def visit_IfExp(self, node):
        self.complexity += 1
        self.generic_visit(node)

    def visit_BoolOp(self, node):
        self.complexity += max(0, len(node.values) - 1)
        self.generic_visit(node)

    def visit_ExceptHandler(self, node):
        self.exception_handler_count += 1
        self.complexity += 1
        self.generic_visit(node)

    def visit_comprehension(self, node):
        self.complexity += 1 + len(node.ifs)
        self.generic_visit(node)

    def visit_Assert(self, node):
        self.complexity += 1
        self.generic_visit(node)

    def visit_Match(self, node):
        # Each non-default case introduces another possible path.
        self.complexity += sum(
            1 for case in node.cases
            if not isinstance(case.pattern, ast.MatchAs)
            or case.pattern.name is not None
        )
        self.generic_visit(node)


def _function_nodes_by_line(source):
    """Map function definition line to its AST node."""
    try:
        tree = ast.parse(source)
    except (SyntaxError, TypeError, ValueError):
        return {}

    result = {}
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            result[node.lineno] = node
    return result


def _parameter_count(node):
    args = node.args
    names = (
        list(args.posonlyargs)
        + list(args.args)
        + list(args.kwonlyargs)
    )
    count = sum(1 for arg in names if arg.arg not in {"self", "cls"})
    if args.vararg and args.vararg.arg not in {"self", "cls"}:
        count += 1
    if args.kwarg and args.kwarg.arg not in {"self", "cls"}:
        count += 1
    return count


def _is_api_endpoint(node):
    """Recognize common route decorators without importing frameworks."""
    for decorator in node.decorator_list:
        current = decorator.func if isinstance(decorator, ast.Call) else decorator
        if isinstance(current, ast.Attribute) and current.attr.lower() in {
            "get", "post", "put", "patch", "delete", "route", "api_route",
            "websocket",
        }:
            return 1
    return 0


def _metrics_for_function(node):
    metrics = _FunctionBodyMetrics()
    for statement in node.body:
        metrics.visit(statement)

    end_line = getattr(node, "end_lineno", None) or node.lineno
    loc = max(1, end_line - node.lineno + 1)

    return {
        "loc": loc,
        "cyclomatic_complexity": metrics.complexity,
        "parameter_count": _parameter_count(node),
        "return_count": metrics.return_count,
        "exception_handler_count": metrics.exception_handler_count,
        "is_async": int(isinstance(node, ast.AsyncFunctionDef)),
        "is_api_endpoint": _is_api_endpoint(node),
    }


def extract_node_features(graph, file_sources):
    """Attach and return a fixed-order numeric feature vector per graph node.

    Args:
        graph: Output from build_function_graph().
        file_sources: Mapping of relative Python file paths to source strings.

    Returns:
        A JSON-serializable dict with feature_names and per-node feature rows.
        Nodes missing/invalid source receive conservative AST defaults and a
        source_available=0 metadata flag; no invented code metrics are used.
    """
    nodes = graph.get("nodes", [])
    edges = graph.get("call_edges", [])
    index = graph.get("node_index", {})

    outgoing_cross_file = Counter()
    incoming_cross_file = Counter()
    for edge in edges:
        source_id = edge["source"]
        target_id = edge["target"]
        source_node = nodes[index[source_id]]
        target_node = nodes[index[target_id]]
        if source_node["file"] != target_node["file"]:
            outgoing_cross_file[source_id] += 1
            incoming_cross_file[target_id] += 1

    parsed_by_file = {
        path: _function_nodes_by_line(source)
        for path, source in file_sources.items()
    }

    rows = []
    for node in nodes:
        ast_node = parsed_by_file.get(node["file"], {}).get(node["line"])
        if ast_node is not None:
            measured = _metrics_for_function(ast_node)
            source_available = 1
        else:
            measured = {
                "loc": (
                    max(1, node["end_line"] - node["line"] + 1)
                    if node.get("end_line") is not None else 0
                ),
                "cyclomatic_complexity": 0,
                "parameter_count": len(node.get("parameters", [])),
                "return_count": 0,
                "exception_handler_count": 0,
                "is_async": 0,
                "is_api_endpoint": 0,
            }
            source_available = 0

        features = {
            "loc": measured["loc"],
            "cyclomatic_complexity": measured["cyclomatic_complexity"],
            "fan_in": node.get("fan_in", 0),
            "fan_out": node.get("fan_out", 0),
            "parameter_count": measured["parameter_count"],
            "return_count": measured["return_count"],
            "exception_handler_count": measured["exception_handler_count"],
            "is_method": int(bool(node.get("class_name"))),
            "is_async": measured["is_async"],
            "cross_file_calls_out": outgoing_cross_file[node["id"]],
            "cross_file_calls_in": incoming_cross_file[node["id"]],
            "is_api_endpoint": measured["is_api_endpoint"],
        }
        node["features"] = features
        node["source_available"] = source_available
        rows.append({
            "node_id": node["id"],
            "values": [features[name] for name in FEATURE_NAMES],
            "features": features,
            "source_available": source_available,
        })

    return {
        "feature_names": list(FEATURE_NAMES),
        "nodes": rows,
        "statistics": {
            "node_count": len(rows),
            "nodes_with_source": sum(row["source_available"] for row in rows),
            "nodes_without_source": sum(
                1 for row in rows if not row["source_available"]
            ),
            "feature_count": len(FEATURE_NAMES),
        },
    }
