
import ast
from pathlib import PurePosixPath


def analyze_dependencies(file_sources):
    """Extract definitions, imports, and function-call relationships."""

    parsed_files = {}
    definitions = {}
    imports_by_file = {}
    calls_by_file = {}

    # Parse files and record definitions.
    for file_path, source_code in file_sources.items():
        try:
            tree = ast.parse(source_code)
        except SyntaxError:
            continue

        parsed_files[file_path] = tree

        for node in ast.walk(tree):
            if isinstance(
                node,
                (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef),
            ):
                definition_type = (
                    "class" if isinstance(node, ast.ClassDef) else "function"
                )

                definitions.setdefault(node.name, []).append({
                    "file": file_path,
                    "line": node.lineno,
                    "end_line": node.end_lineno,
                    "type": definition_type,
                })

    # Collect imports and calls.
    for file_path, tree in parsed_files.items():
        imports = []
        calls = []

        def visit(node, enclosing_function=None):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                current_function = {
                    "name": node.name,
                    "line": node.lineno,
                }
            else:
                current_function = enclosing_function

            if isinstance(node, ast.Import):
                for alias in node.names:
                    imports.append({
                        "module": alias.name,
                        "asname": alias.asname,
                        "line": node.lineno,
                        "type": "module",
                    })

            elif isinstance(node, ast.ImportFrom):
                imports.append({
                    "module": node.module or "",
                    "names": [alias.name for alias in node.names],
                    "aliases": [
                        {
                            "name": alias.name,
                            "asname": alias.asname,
                        }
                        for alias in node.names
                    ],
                    "line": node.lineno,
                    "type": "from",
                })

            elif isinstance(node, ast.Call):
                call_name = None
                module_alias = None

                if isinstance(node.func, ast.Name):
                    call_name = node.func.id

                elif isinstance(node.func, ast.Attribute):
                    call_name = node.func.attr

                    if isinstance(node.func.value, ast.Name):
                        module_alias = node.func.value.id

                if call_name:
                    calls.append({
                        "name": call_name,
                        "module_alias": module_alias,
                        "line": node.lineno,
                        "caller_function": current_function,
                    })

            for child in ast.iter_child_nodes(node):
                visit(child, current_function)

        visit(tree)

        imports_by_file[file_path] = imports
        calls_by_file[file_path] = calls

    # Resolve module paths against the supplied project files.
    def matching_module_files(module):
        if not module:
            return []

        module_path = str(PurePosixPath(module.replace(".", "/")))
        matches = []

        for candidate in parsed_files:
            candidate_path = str(PurePosixPath(candidate))

            if (
                candidate_path == module_path + ".py"
                or candidate_path.endswith("/" + module_path + ".py")
            ):
                matches.append(candidate)

        return matches

    # Resolve function calls.
    resolved_calls = []

    for file_path, calls in calls_by_file.items():
        imports = imports_by_file.get(file_path, [])

        for call in calls:
            call_name = call["name"]
            module_alias = call["module_alias"]
            candidates = definitions.get(call_name, [])
            imported_candidates = []

            # Case 1: module alias, e.g. calc.calculate_total().
            if module_alias:
                for imported in imports:
                    if imported.get("type") != "module":
                        continue

                    module = imported["module"]
                    local_module_name = imported["asname"] or module.split(".")[0]

                    # "import calculator" binds calculator.
                    # "import calculator as calc" binds calc.
                    if module_alias != local_module_name:
                        continue

                    module_files = matching_module_files(module)

                    for definition in candidates:
                        if definition["file"] in module_files:
                            imported_candidates.append(definition)

            # Case 2: from module import function [as alias].
            else:
                for imported in imports:
                    if imported.get("type") != "from":
                        continue

                    module_files = matching_module_files(imported["module"])

                    for alias in imported.get("aliases", []):
                        original_name = alias["name"]
                        local_name = alias["asname"] or original_name

                        if call_name != local_name:
                            continue

                        for definition in definitions.get(original_name, []):
                            if definition["file"] in module_files:
                                imported_candidates.append(definition)

            # Prefer an explicit import resolution.
            if imported_candidates:
                selected_definitions = imported_candidates

            else:
                # Otherwise, prefer definitions in the calling file.
                same_file_candidates = [
                    definition
                    for definition in candidates
                    if definition["file"] == file_path
                ]

                if same_file_candidates:
                    selected_definitions = same_file_candidates
                elif len(candidates) == 1:
                    selected_definitions = candidates
                else:
                    # Do not guess between multiple definitions.
                    selected_definitions = []

            for definition in selected_definitions:
                resolved_calls.append({
                    "caller_file": file_path,
                    "caller_function": call["caller_function"],
                    "called_name": call_name,
                    "call_line": call["line"],
                    "definition_file": definition["file"],
                    "definition_line": definition["line"],
                    "definition_type": definition["type"],
                })

    # Record module-level import dependencies.
    import_dependencies = []

    for file_path, imports in imports_by_file.items():
        for imported in imports:
            module = imported["module"]

            for candidate in matching_module_files(module):
                import_dependencies.append({
                    "source_file": file_path,
                    "depends_on": candidate,
                    "import_line": imported["line"],
                })

    return {
        "definitions": definitions,
        "import_dependencies": import_dependencies,
        "function_calls": resolved_calls,
    }
