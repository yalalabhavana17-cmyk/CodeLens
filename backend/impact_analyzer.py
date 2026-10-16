
from collections import deque


def analyze_change_impact(dependencies, target_function):
    """Trace direct and indirect callers of a target function."""

    definitions = dependencies.get("definitions", {})
    calls = dependencies.get("function_calls", [])

    targets = definitions.get(target_function, [])

    if not targets:
        return {
            "target_function": target_function,
            "found": False,
            "message": "Function or class not found.",
            "affected_components": [],
        }

    # Use file and line to distinguish definitions with the same name.
    visited = {
        (item["file"], item["line"])
        for item in targets
    }

    queue = deque(
        (item, 0) for item in targets
    )

    affected = []

    while queue:
        current, depth = queue.popleft()

        for call in calls:
            if (
                call["definition_file"] != current["file"]
                or call["definition_line"] != current["line"]
            ):
                continue

            caller = call.get("caller_function")

            if caller is None:
                # The call is at module level, not inside a function.
                key = (call["caller_file"], 0)
                caller_name = "<module>"
                caller_line = 0
            else:
                key = (call["caller_file"], caller["line"])
                caller_name = caller["name"]
                caller_line = caller["line"]

            if key in visited:
                continue

            visited.add(key)

            relationship = (
                "direct_caller" if depth == 0 else "indirect_caller"
            )

            affected.append({
                "function": caller_name,
                "file": call["caller_file"],
                "definition_line": caller_line,
                "call_line": call["call_line"],
                "relationship": relationship,
                "reason": (
                    f"{caller_name} calls {current.get('name', target_function)}."
                ),
            })

            if caller is not None:
                next_definition = {
                    "name": caller_name,
                    "file": call["caller_file"],
                    "line": caller_line,
                    "type": "function",
                }

                # Include its name for a clear explanation at the next level.
                queue.append((next_definition, depth + 1))

    return {
        "target_function": target_function,
        "found": True,
        "target_definitions": targets,
        "affected_count": len(affected),
        "affected_components": affected,
    }