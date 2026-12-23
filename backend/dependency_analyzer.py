import ast
from pathlib import PurePosixPath

import builtins

def analyze_dependencies(file_sources):
    """Extract definitions, imports, resolved calls, and unresolved calls."""

    parsed_files = {}
    definitions = {}
    imports_by_file = {}
    calls_by_file = {}
    receiver_classes = {}
    class_bases = {}

    # ---------------------------------------------------------
    # 1. Parse files and collect qualified definitions.
    # ---------------------------------------------------------
    for file_path, source_code in file_sources.items():
        try:
            tree = ast.parse(source_code)
        except SyntaxError:
            continue

        parsed_files[file_path] = tree

        class DefinitionVisitor(ast.NodeVisitor):
            def __init__(self):
                self.class_stack = []
                self.function_stack = []

            def visit_ClassDef(self, node):
                qualified_name = ".".join(
                    self.class_stack
                    + self.function_stack
                    + [node.name]
                )

                class_bases[qualified_name] = [
                    base.id if isinstance(base, ast.Name)
                    else base.attr if isinstance(base, ast.Attribute)
                    else None
                    for base in node.bases
                ]

                definitions.setdefault(node.name, []).append({
                    "name": node.name,
                    "file": file_path,
                    "line": node.lineno,
                    "end_line": node.end_lineno,
                    "type": "class",
                    "class_name": (
                        ".".join(self.class_stack)
                        if self.class_stack else None
                    ),
                    "qualified_name": qualified_name,
                })

                self.class_stack.append(node.name)
                self.generic_visit(node)
                self.class_stack.pop()

            def visit_FunctionDef(self, node):
                self.visit_function(node)

            def visit_AsyncFunctionDef(self, node):
                self.visit_function(node)

            def visit_function(self, node):
                class_name = (
                    ".".join(self.class_stack)
                    if self.class_stack else None
                )

                qualified_name = ".".join(
                    self.class_stack
                    + self.function_stack
                    + [node.name]
                )

                definitions.setdefault(node.name, []).append({
                    "name": node.name,
                    "file": file_path,
                    "line": node.lineno,
                    "end_line": node.end_lineno,
                    "type": "function",
                    "class_name": class_name,
                    "qualified_name": qualified_name,
                    "parameters": [
                        arg.arg for arg in node.args.args
                        if arg.arg not in {"self", "cls"}
                    ],
                })

                self.function_stack.append(node.name)
                self.generic_visit(node)
                self.function_stack.pop()

        DefinitionVisitor().visit(tree)

    # ---------------------------------------------------------
    # 2. Resolve repository module paths.
    # ---------------------------------------------------------
    # Normalize repository paths once and build a suffix index. The previous
    # implementation converted and scanned every parsed path for every import,
    # which became prohibitively expensive on large repositories such as Pydantic.
    module_file_index = {}
    for candidate in parsed_files:
        normalized = PurePosixPath(candidate).as_posix()
        if not normalized.endswith(".py"):
            continue
        module_stem = normalized[:-3]
        parts = module_stem.split("/")
        for start in range(len(parts)):
            suffix = "/".join(parts[start:])
            module_file_index.setdefault(suffix, []).append(candidate)

    def matching_module_files(module):
        if not module:
            return []

        module_path = PurePosixPath(
            module.replace(".", "/")
        ).as_posix()
        return module_file_index.get(module_path, [])

    # ---------------------------------------------------------
    # 3. Collect imports and calls, preserving nested context.
    # ---------------------------------------------------------
    for file_path, tree in parsed_files.items():
        imports = []
        calls = []

        class CallVisitor(ast.NodeVisitor):
            def __init__(self):
                self.class_stack = []
                self.function_stack = []

            def visit_ClassDef(self, node):
                self.class_stack.append(node.name)
                self.generic_visit(node)
                self.class_stack.pop()

            def visit_FunctionDef(self, node):
                self.visit_function(node)

            def visit_AsyncFunctionDef(self, node):
                self.visit_function(node)

            def visit_function(self, node):
                class_name = (
                    ".".join(self.class_stack)
                    if self.class_stack else None
                )

                qualified_name = ".".join(
                    self.class_stack
                    + self.function_stack
                    + [node.name]
                )

                info = {
                    "name": node.name,
                    "line": node.lineno,
                    "class_name": class_name,
                    "qualified_name": qualified_name,
                }

                self.function_stack.append(node.name)
                self.generic_visit(node)
                self.function_stack.pop()

            def visit_Import(self, node):
                for alias in node.names:
                    imports.append({
                        "module": alias.name,
                        "asname": alias.asname,
                        "line": node.lineno,
                        "type": "module",
                    })

            def visit_ImportFrom(self, node):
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

            def visit_Call(self, node):
                call_name = None
                receiver_name = None

                if isinstance(node.func, ast.Name):
                    call_name = node.func.id

                elif isinstance(node.func, ast.Attribute):
                    call_name = node.func.attr

                    if isinstance(node.func.value, ast.Name):
                        receiver_name = node.func.value.id
                    elif isinstance(node.func.value, ast.Call):
                        if isinstance(node.func.value.func, ast.Name):
                            # Example: Base().calculate() or Child().calculate().
                            receiver_name = node.func.value.func.id
                        else:
                            # Preserve the fact that this is an attribute call
                            # on an expression (e.g. value.strip().lower()).
                            receiver_name = "<expression>"
                    else:
                        # Attribute receiver is more complex than a simple name.
                        receiver_name = "<expression>"

                if call_name:
                    caller = (
                        dict(self.function_stack_info[-1])
                        if False else None
                    )

                    # The visitor tracks names separately so nested
                    # function calls retain their enclosing scope.
                    if self.function_stack:
                        caller_name = self.function_stack[-1]
                        caller = {
                            "name": caller_name,
                            "line": self.function_lines[-1],
                            "class_name": (
                                ".".join(self.class_stack)
                                if self.class_stack else None
                            ),
                            "qualified_name": ".".join(
                                self.class_stack + self.function_stack
                            ),
                        }

                    calls.append({
                        "name": call_name,
                        "receiver_name": receiver_name,
                        "caller_function": caller,
                        "line": node.lineno,
                        "argument_names": [
                            arg.id if isinstance(arg, ast.Name) else None
                            for arg in node.args
                        ],
                    })

                self.generic_visit(node)

            def __init__(self):
                self.class_stack = []
                self.function_stack = []
                self.function_lines = []
                self.function_stack_info = []

            def visit_function(self, node):
                self.function_stack.append(node.name)
                self.function_lines.append(node.lineno)
                self.function_stack_info.append({
                    "name": node.name,
                    "line": node.lineno,
                })

                self.generic_visit(node)

                self.function_stack_info.pop()
                self.function_lines.pop()
                self.function_stack.pop()

        visitor = CallVisitor()
        visitor.visit(tree)

        imports_by_file[file_path] = imports
        calls_by_file[file_path] = calls

    # ---------------------------------------------------------
    # 4. Infer simple receiver types from assignments/annotations.
    # ---------------------------------------------------------
    for file_path, tree in parsed_files.items():

        class LocalTypeVisitor(ast.NodeVisitor):
            def __init__(self):
                self.class_stack = []
                self.function_stack = []
                self.function_lines = []

            def visit_ClassDef(self, node):
                self.class_stack.append(node.name)
                self.generic_visit(node)
                self.class_stack.pop()

            def visit_FunctionDef(self, node):
                self.visit_function(node)

            def visit_AsyncFunctionDef(self, node):
                self.visit_function(node)

            def visit_function(self, node):
                self.class_stack_context = ".".join(self.class_stack)
                self.function_stack.append(node.name)
                self.function_lines.append(node.lineno)

                self.generic_visit(node)

                self.function_lines.pop()
                self.function_stack.pop()

            def scope_key(self):
                return (
                    file_path,
                    self.function_lines[-1],
                    ".".join(
                        self.class_stack + self.function_stack
                    ),
                )

            def visit_Assign(self, node):
                if (
                    self.function_stack
                    and isinstance(node.value, ast.Call)
                    and isinstance(node.value.func, ast.Name)
                ):
                    class_name = node.value.func.id
                    key = self.scope_key()

                    for target in node.targets:
                        if isinstance(target, ast.Name):
                            receiver_classes.setdefault(
                                key, {}
                            )[target.id] = class_name

                self.generic_visit(node)

            def visit_AnnAssign(self, node):
                if (
                    self.function_stack
                    and isinstance(node.target, ast.Name)
                    and isinstance(node.annotation, ast.Name)
                ):
                    receiver_classes.setdefault(
                        self.scope_key(), {}
                    )[node.target.id] = node.annotation.id

                self.generic_visit(node)

        LocalTypeVisitor().visit(tree)

    # ---------------------------------------------------------
    # 5. Resolve calls conservatively.
    # ---------------------------------------------------------
    resolved_calls = []
    unresolved_calls = []
    common_external_methods = {
        "lower", "upper", "casefold", "strip", "lstrip", "rstrip",
        "split", "rsplit", "replace", "startswith", "endswith",
        "join", "format", "format_map", "find", "rfind", "index",
        "count", "append", "extend", "insert", "remove", "pop",
        "sort", "reverse", "copy", "get", "keys", "values", "items",
        "setdefault", "update", "add", "discard", "difference",
        "intersection", "union", "encode", "decode", "read", "write",
        "close", "seek", "tell", "is_file", "exists", "mkdir",
    }

    class_definitions = [
        definition
        for entries in definitions.values()
        for definition in entries
        if definition["type"] == "class"
    ]

    for file_path, calls in calls_by_file.items():
        imports = imports_by_file.get(file_path, [])

        for call in calls:
            call_name = call["name"]
            receiver_name = call["receiver_name"]
            caller = call["caller_function"]

            candidates = definitions.get(call_name, [])
            selected = []
            resolution_reason = None

            # A. Module aliases: import calculator as calc;
            #    calc.calculate()
            if receiver_name:
                for imported in imports:
                    if imported["type"] != "module":
                        continue

                    local_name = (
                        imported["asname"]
                        or imported["module"].split(".")[0]
                    )

                    if receiver_name == local_name:
                        module_files = matching_module_files(
                            imported["module"]
                        )

                        selected = [
                            item for item in candidates
                            if item["file"] in module_files
                        ]

                        if selected:
                            resolution_reason = "module_import"
                            break

            # B. from calculator import calculate
            if not receiver_name:
                for imported in imports:
                    if imported["type"] != "from":
                        continue

                    module_files = matching_module_files(
                        imported["module"]
                    )

                    for alias in imported["aliases"]:
                        local_name = (
                            alias["asname"] or alias["name"]
                        )

                        if local_name == call_name:
                            selected.extend(
                                item
                                for item in definitions.get(
                                    alias["name"], []
                                )
                                if item["file"] in module_files
                            )

                if selected:
                    resolution_reason = "from_import"

            # C. Resolve self.method(), cls.method(), object.method(),
            #    and ClassName.method() where sufficient evidence exists.
            if not selected and receiver_name:
                receiver_class = None

                if (
                    receiver_name in {"self", "cls"}
                    and caller
                ):
                    receiver_class = caller.get("class_name")

                elif caller:
                    key = (
                        file_path,
                        caller["line"],
                        caller["qualified_name"],
                    )
                    receiver_class = receiver_classes.get(
                        key, {}
                    ).get(receiver_name)

                # A class name used directly as the receiver.
                if not receiver_class:
                    class_matches = [
                        item for item in class_definitions
                        if (
                            item["name"] == receiver_name
                            or item["qualified_name"] == receiver_name
                        )
                    ]

                    if len(class_matches) == 1:
                        receiver_class = (
                            class_matches[0]["qualified_name"]
                        )

                if receiver_class:
                    def methods_for_class(class_name, visited=None):
                        """Find a class's own method, then inherited methods."""
                        visited = set() if visited is None else visited
                        if class_name in visited:
                            return []
                        visited.add(class_name)

                        own = [
                            item for item in candidates
                            if item.get("class_name") in {
                                class_name, class_name.split(".")[-1]
                            }
                        ]
                        if own:
                            return own  # Overrides take precedence.

                        bases = class_bases.get(class_name, [])
                        matches = []
                        for base_name in bases:
                            if not base_name:
                                continue
                            base_classes = [
                                cls for cls in class_definitions
                                if cls["name"] == base_name
                                or cls["qualified_name"] == base_name
                            ]
                            if len(base_classes) == 1:
                                matches.extend(methods_for_class(
                                    base_classes[0]["qualified_name"], visited
                                ))
                        return matches

                    selected = methods_for_class(receiver_class)
                    if selected:
                        resolution_reason = "class_or_receiver"

            # D. Resolve lexically nested functions.
            if not selected and not receiver_name and caller:
                caller_scope = caller["qualified_name"]
                scope_parts = caller_scope.split(".")

                lexical_matches = []

                for candidate in candidates:
                    candidate_scope = candidate["qualified_name"]

                    # Match enclosing scopes from nearest to farthest.
                    for end in range(
                        len(scope_parts), 0, -1
                    ):
                        prefix = ".".join(scope_parts[:end])

                        if candidate_scope == (
                            prefix + "." + call_name
                        ):
                            lexical_matches.append(candidate)
                            break

                    # Recursive call.
                    if candidate_scope == caller_scope:
                        lexical_matches.append(candidate)

                # Remove duplicate definitions.
                unique_matches = {
                    (item["file"], item["line"]): item
                    for item in lexical_matches
                }

                if unique_matches:
                    selected = list(unique_matches.values())
                    resolution_reason = "lexical_scope"

            # E. Same-file module-level function.
            if not selected and not receiver_name:
                same_file = [
                    item for item in candidates
                    if (
                        item["file"] == file_path
                        and item.get("class_name") is None
                        and item["qualified_name"] == item["name"]
                    )
                ]

                if same_file:
                    selected = same_file
                    resolution_reason = "same_file"

            # F. A unique top-level definition elsewhere.
            if not selected and not receiver_name:
                top_level = [
                    item for item in candidates
                    if (
                        item.get("class_name") is None
                        and item["qualified_name"] == item["name"]
                    )
                ]

                if len(top_level) == 1:
                    selected = top_level
                    resolution_reason = "unique_top_level"

            # G. Record resolved edges or explicitly unresolved calls.
            if selected:
                for definition in selected:
                    resolved_calls.append({
                        "caller_file": file_path,
                        "caller_function": caller,
                        "called_name": call_name,
                        "receiver_name": receiver_name,
                        "call_line": call["line"],
                        "argument_names": call.get("argument_names", []),
                        "definition_file": definition["file"],
                        "definition_line": definition["line"],
                        "definition_type": definition["type"],
                        "definition_class": definition.get("class_name"),
                        "definition_qualified_name":
                            definition["qualified_name"],
                        "resolution_reason": resolution_reason,
                    })
            else:
                possible = [
                    {
                        "file": item["file"],
                        "line": item["line"],
                        "qualified_name": item["qualified_name"],
                    }
                    for item in candidates
                ]

                # Built-ins such as print() are not repository dependencies.
                # Skip them only when no project definition matches the name.
                if (
                    receiver_name is None
                    and call_name in dir(builtins)
                    and not candidates
                ):
                    continue

                if (
                    receiver_name is not None
                    and call_name in common_external_methods
                    and not candidates
                ):
                    continue

                if candidates:
                    status = "ambiguous_or_unresolved"
                    message = (
                        "Available definitions could not be "
                        "resolved confidently."
                    )
                else:
                    status = "no_matching_definition"
                    message = "No matching project definition was found."

                unresolved_calls.append({
                    "caller_file": file_path,
                    "caller_function": caller,
                    "called_name": call_name,
                    "receiver_name": receiver_name,
                    "call_line": call["line"],
                    "status": status,
                    "possible_definitions": possible,
                    "message": message,
                })

    # ---------------------------------------------------------
    # 6. Resolve simple function callbacks conservatively.
    # ---------------------------------------------------------
    # If execute(process, ...) calls callback(...) and callback is a
    # parameter of execute, connect that call to process only when a unique
    # incoming call supplies a uniquely defined project function.
    remaining_unresolved = []
    for unresolved in unresolved_calls:
        caller = unresolved.get("caller_function")
        if not caller or unresolved.get("receiver_name") is not None:
            remaining_unresolved.append(unresolved)
            continue

        caller_defs = [
            item for item in definitions.get(caller.get("name"), [])
            if item.get("file") == unresolved.get("caller_file")
            and item.get("line") == caller.get("line")
            and item.get("type") == "function"
        ]
        if len(caller_defs) != 1:
            remaining_unresolved.append(unresolved)
            continue

        params = caller_defs[0].get("parameters", [])
        if unresolved.get("called_name") not in params:
            remaining_unresolved.append(unresolved)
            continue
        param_index = params.index(unresolved["called_name"])

        incoming = [
            edge for edge in resolved_calls
            if edge.get("definition_file") == caller_defs[0]["file"]
            and edge.get("definition_line") == caller_defs[0]["line"]
            and len(edge.get("argument_names", [])) > param_index
            and edge["argument_names"][param_index]
        ]
        callback_targets = []
        for edge in incoming:
            arg_name = edge["argument_names"][param_index]
            candidates_for_arg = [
                item for item in definitions.get(arg_name, [])
                if item.get("type") == "function"
            ]
            # Only resolve when the function value is unambiguous.
            if len(candidates_for_arg) == 1:
                callback_targets.append((edge, candidates_for_arg[0]))

        unique_targets = {
            (target["file"], target["line"]): target
            for _, target in callback_targets
        }
        if len(unique_targets) != 1:
            remaining_unresolved.append(unresolved)
            continue

        target = next(iter(unique_targets.values()))
        resolved_calls.append({
            "caller_file": unresolved["caller_file"],
            "caller_function": caller,
            "called_name": unresolved["called_name"],
            "receiver_name": None,
            "call_line": unresolved["call_line"],
            "argument_names": [],
            "definition_file": target["file"],
            "definition_line": target["line"],
            "definition_type": target["type"],
            "definition_class": target.get("class_name"),
            "definition_qualified_name": target["qualified_name"],
            "resolution_reason": "callback_argument",
        })
    unresolved_calls = remaining_unresolved

    # ---------------------------------------------------------
    # 7. Record module import dependencies.
    # ---------------------------------------------------------
    import_dependencies = []

    for file_path, imports in imports_by_file.items():
        for imported in imports:
            for candidate in matching_module_files(
                imported["module"]
            ):
                import_dependencies.append({
                    "source_file": file_path,
                    "depends_on": candidate,
                    "import_line": imported["line"],
                })

    return {
        "definitions": definitions,
        "import_dependencies": import_dependencies,
        "function_calls": resolved_calls,
        "unresolved_calls": unresolved_calls,
    }
