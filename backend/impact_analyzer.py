
from collections import deque


def analyze_change_impact(dependencies, target_function):
    """Trace direct and indirect callers of a function or method."""

    definitions = dependencies.get("definitions", {})
    calls = dependencies.get("function_calls", [])

    if "." in target_function:
        targets = [
            definition
            for entries in definitions.values()
            for definition in entries
            if definition.get("qualified_name") == target_function
            and definition.get("type") == "function"
        ]
    else:
        targets = [
            item
            for item in definitions.get(target_function, [])
            if item.get("type") == "function"
        ]

    if not targets:
        return {
            "target_function": target_function,
            "found": False,
            "message": "Function or method not found.",
            "affected_count": 0,
            "affected_components": [],
            "unresolved_calls": [],
        }

    visited = {
        (item["file"], item["line"])
        for item in targets
    }

    queue = deque((item, 0) for item in targets)
    affected = []

    while queue:
        current, depth = queue.popleft()

        for call in calls:
            if (
                call.get("definition_file") != current["file"]
                or call.get("definition_line") != current["line"]
            ):
                continue

            caller = call.get("caller_function")

            if caller is None:
                key = (call["caller_file"], 0)
                caller_name = "<module>"
                caller_line = 0
                caller_qualified_name = "<module>"
            else:
                caller_name = caller["name"]
                caller_line = caller["line"]
                caller_qualified_name = caller.get(
                    "qualified_name", caller_name
                )
                key = (call["caller_file"], caller_line)

            if key in visited:
                continue

            visited.add(key)

            callee_name = (
                call.get("definition_qualified_name")
                or current.get("qualified_name")
                or current.get("name")
                or target_function
            )

            affected.append({
                "function": caller_name,
                "qualified_name": caller_qualified_name,
                "file": call["caller_file"],
                "definition_line": caller_line,
                "call_line": call["call_line"],
                "relationship": (
                    "direct_caller" if depth == 0
                    else "indirect_caller"
                ),
                "reason": (
                    f"{caller_qualified_name} calls {callee_name}."
                ),
            })

            if caller is not None:
                next_definition = {
                    "name": caller_name,
                    "qualified_name": caller_qualified_name,
                    "class_name": caller.get("class_name"),
                    "file": call["caller_file"],
                    "line": caller_line,
                    "type": "function",
                }

                queue.append((next_definition, depth + 1))

    # Preserve unresolved information so callers can distinguish
    # "no impact found" from "some calls could not be resolved".
    unresolved = dependencies.get("unresolved_calls", [])

    return {
        "target_function": target_function,
        "found": True,
        "target_definitions": targets,
        "affected_count": len(affected),
        "affected_components": affected,
        "unresolved_calls": unresolved,
    }
