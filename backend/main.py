
from fastapi import FastAPI, UploadFile, File, HTTPException
import ast
import json
import time
import io
import zipfile
from pathlib import Path, PurePosixPath
from impact_analyzer import analyze_change_impact
from graph_builder import build_function_graph
from feature_extractor import extract_node_features
from graph_tensor_adapter import build_gat_inputs, to_pyg_data
from dependency_analyzer import analyze_dependencies
from codebase_qa import answer_codebase_question
from impact_ai import generate_ai_impact_report
from fastapi.middleware.cors import CORSMiddleware
from agent import run_code_agent
from rag_retriever import build_retrieval_index, retrieve_from_index
from gemini_client import generate_content_with_retry, get_model_name
from gemini_client import GeminiError, sanitize_error_text
import logging
import os
from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parent / ".env", override=False)

from auth import router as auth_router, AuthMiddleware

logger = logging.getLogger(__name__)
app = FastAPI(
    title="CodeLens API",
    description=(
        "An Agentic RAG system for codebase understanding "
        "and change impact analysis"
    ),
    version="0.3.0",
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[origin.strip() for origin in os.getenv("FRONTEND_ORIGIN", "http://localhost:5173").split(",") if origin.strip()],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.include_router(auth_router)
app.add_middleware(AuthMiddleware)

MAX_UPLOAD_SIZE = 10 * 1024 * 1024  # 10 MB ZIP upload
MAX_SOURCE_SIZE = 5 * 1024 * 1024   # 5 MB Python source total
MAX_FILES = 500


@app.get("/")
def home():
    return {
        "message": "Welcome to CodeLens",
        "status": "running",
    }


@app.get("/health")
def health_check():
    return {
        "status": "healthy",
        "service": "CodeLens Backend",
    }


def analyze_python_file(file_path, source_code):
    """Extract code structure without executing the source code."""

    try:
        tree = ast.parse(source_code)
    except SyntaxError as error:
        return {
            "file": file_path,
            "error": (
                f"Syntax error at line {error.lineno}: "
                f"{error.msg}"
            ),
            "functions": [],
            "classes": [],
            "imports": [],
        }

    functions = []
    classes = []
    imports = []

    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            functions.append({
                "name": node.name,
                "line": node.lineno,
                "end_line": node.end_lineno,
                "parameters": [
                    arg.arg for arg in node.args.args
                ],
                "is_async": isinstance(node, ast.AsyncFunctionDef),
            })

        elif isinstance(node, ast.ClassDef):
            classes.append({
                "name": node.name,
                "line": node.lineno,
                "end_line": node.end_lineno,
                "methods": [
                    item.name
                    for item in node.body
                    if isinstance(
                        item,
                        (ast.FunctionDef, ast.AsyncFunctionDef),
                    )
                ],
            })

        elif isinstance(node, ast.Import):
            for alias in node.names:
                imports.append({
                    "module": alias.name,
                    "line": node.lineno,
                })

        elif isinstance(node, ast.ImportFrom):
            imports.append({
                "module": node.module or "",
                "line": node.lineno,
            })

    return {
        "file": file_path,
        "functions": sorted(
            functions, key=lambda item: item["line"]
        ),
        "classes": sorted(
            classes, key=lambda item: item["line"]
        ),
        "imports": sorted(
            imports, key=lambda item: item["line"]
        ),
    }


@app.post("/analyze-repository")
async def analyze_repository(file: UploadFile = File(...)):
    """Analyze Python files in a ZIP without executing them."""

    if (
        not file.filename
        or not file.filename.lower().endswith(".zip")
    ):
        raise HTTPException(
            status_code=400,
            detail="Please upload a ZIP file.",
        )

    archive_bytes = await file.read(MAX_UPLOAD_SIZE + 1)

    if len(archive_bytes) > MAX_UPLOAD_SIZE:
        raise HTTPException(
            status_code=413,
            detail="ZIP file exceeds the 10 MB upload limit.",
        )

    file_sources = {}
    results = []
    total_source_size = 0
    skipped_files = 0

    ignored_directories = {
        ".git",
        ".venv",
        "venv",
        "__pycache__",
        "node_modules",
        "build",
        "dist",
    }

    try:
        with zipfile.ZipFile(io.BytesIO(archive_bytes)) as archive:
            entries = [
                info for info in archive.infolist()
                if not info.is_dir()
            ]

            if len(entries) > MAX_FILES:
                raise HTTPException(
                    status_code=400,
                    detail="ZIP contains too many files (maximum 500).",
                )

            for info in entries:
                path = PurePosixPath(info.filename)

                # Reject unsafe paths.
                if (
                    path.is_absolute()
                    or ".." in path.parts
                    or "\\" in info.filename
                ):
                    skipped_files += 1
                    continue

                # Ignore dependency, generated and version-control folders.
                if any(
                    part in ignored_directories
                    for part in path.parts
                ):
                    skipped_files += 1
                    continue

                # Analyze Python files only.
                if path.suffix.lower() != ".py":
                    skipped_files += 1
                    continue

                if info.file_size > MAX_SOURCE_SIZE:
                    raise HTTPException(
                        status_code=413,
                        detail=(
                            "A Python source file exceeds "
                            "the 5 MB size limit."
                        ),
                    )

                total_source_size += info.file_size

                if total_source_size > MAX_SOURCE_SIZE:
                    raise HTTPException(
                        status_code=413,
                        detail=(
                            "Total Python source exceeds "
                            "the 5 MB size limit."
                        ),
                    )

                source_bytes = archive.read(info)
                source_code = source_bytes.decode(
                    "utf-8", errors="replace"
                )

                file_sources[info.filename] = source_code

                results.append(
                    analyze_python_file(
                        info.filename,
                        source_code,
                    )
                )

    except zipfile.BadZipFile:
        raise HTTPException(
            status_code=400,
            detail="The uploaded file is not a valid ZIP archive.",
        )

    # Analyze relationships between files and function definitions.
    dependencies = analyze_dependencies(file_sources)

    return {
        "repository": file.filename,
        "python_files_analyzed": len(results),
        "skipped_files": skipped_files,
        "results": results,
        "dependencies": dependencies,
    }

@app.post("/analyze-impact")
async def analyze_impact(
    file: UploadFile = File(...),
    target_function: str = "calculate_total",
):
    """Analyze repository dependencies and estimate change impact."""

    if (
        not file.filename
        or not file.filename.lower().endswith(".zip")
    ):
        raise HTTPException(
            status_code=400,
            detail="Please upload a ZIP file.",
        )

    archive_bytes = await file.read(MAX_UPLOAD_SIZE + 1)

    if len(archive_bytes) > MAX_UPLOAD_SIZE:
        raise HTTPException(
            status_code=413,
            detail="ZIP file exceeds the 10 MB upload limit.",
        )

    file_sources = {}
    total_source_size = 0
    ignored_directories = {
        ".git", ".venv", "venv", "__pycache__",
        "node_modules", "build", "dist",
    }

    try:
        with zipfile.ZipFile(io.BytesIO(archive_bytes)) as archive:
            entries = [
                info for info in archive.infolist()
                if not info.is_dir()
            ]

            if len(entries) > MAX_FILES:
                raise HTTPException(
                    status_code=400,
                    detail="ZIP contains too many files (maximum 500).",
                )

            for info in entries:
                path = PurePosixPath(info.filename)

                if (
                    path.is_absolute()
                    or ".." in path.parts
                    or "\\" in info.filename
                ):
                    continue

                if any(
                    part in ignored_directories
                    for part in path.parts
                ):
                    continue

                if path.suffix.lower() != ".py":
                    continue

                if info.file_size > MAX_SOURCE_SIZE:
                    raise HTTPException(
                        status_code=413,
                        detail="A Python source file exceeds the size limit.",
                    )

                total_source_size += info.file_size

                if total_source_size > MAX_SOURCE_SIZE:
                    raise HTTPException(
                        status_code=413,
                        detail="Total Python source exceeds the 5 MB limit.",
                    )

                source_code = archive.read(info).decode(
                    "utf-8", errors="replace"
                )

                file_sources[info.filename] = source_code

    except zipfile.BadZipFile:
        raise HTTPException(
            status_code=400,
            detail="The uploaded file is not a valid ZIP archive.",
        )

    if not file_sources:
        raise HTTPException(
            status_code=400,
            detail="No Python source files were found in the ZIP.",
        )

    dependencies = analyze_dependencies(file_sources)

    impact = analyze_change_impact(
        dependencies,
        target_function,
    )

    return {
        "repository": file.filename,
        "target_function": target_function,
        "impact_report": impact,
    }

@app.post("/ask-codebase")
async def ask_codebase(
    question: str,
    file: UploadFile = File(...),
):
    if not file.filename or not file.filename.lower().endswith(".zip"):
        raise HTTPException(
            status_code=400,
            detail="Please upload a ZIP file.",
        )

    contents = await file.read()

    if len(contents) > 10 * 1024 * 1024:
        raise HTTPException(
            status_code=413,
            detail="ZIP file exceeds the 10 MB limit.",
        )

    file_sources = {}

    ignored_directories = {
        ".git",
        ".venv",
        "venv",
        "__pycache__",
        "node_modules",
        "dist",
        "build",
    }

    max_source_bytes = 5 * 1024 * 1024
    total_source_bytes = 0
    max_files = 500

    try:
        with zipfile.ZipFile(io.BytesIO(contents)) as archive:
            for entry in archive.infolist():
                if entry.is_dir():
                    continue

                path = PurePosixPath(entry.filename)

                # Reject absolute paths and unsafe ZIP entries.
                if path.is_absolute() or ".." in path.parts:
                    continue

                if any(
                    part.lower() in ignored_directories
                    for part in path.parts
                ):
                    continue

                if path.suffix.lower() != ".py":
                    continue

                if len(file_sources) >= max_files:
                    break

                # Avoid extracting unusually large individual files.
                if entry.file_size > max_source_bytes:
                    continue

                if total_source_bytes + entry.file_size > max_source_bytes:
                    break

                try:
                    source_code = archive.read(entry).decode("utf-8")
                except (UnicodeDecodeError, RuntimeError):
                    continue

                file_sources[entry.filename] = source_code
                total_source_bytes += entry.file_size

    except zipfile.BadZipFile:
        raise HTTPException(
            status_code=400,
            detail="The uploaded file is not a valid ZIP archive.",
        )

    if not file_sources:
        raise HTTPException(
            status_code=400,
            detail="No usable Python files were found in the ZIP.",
        )

    if not question.strip():
        raise HTTPException(
            status_code=400,
            detail="Question cannot be empty.",
        )

    try:
        answer = answer_codebase_question(
            file_sources,
            question.strip(),
        )
    except GeminiError as error:
        raise HTTPException(
            status_code=error.status_code,
            detail=error.user_message,
        ) from error
    except Exception as error:
        raise HTTPException(
            status_code=502,
            detail=f"Gemini request failed: {sanitize_error_text(error)}",
        ) from error

    return {
    "repository": file.filename,
    "question": question,
    "python_files_used": len(file_sources),
    "answer": answer["answer"],
    "retrieved_chunks": answer["retrieved_chunks"],
}

@app.post("/analyze-impact-ai")
async def analyze_impact_ai(
    target_function: str,
    file: UploadFile = File(...),
):
    if not file.filename or not file.filename.lower().endswith(".zip"):
        raise HTTPException(
            status_code=400,
            detail="Please upload a ZIP file.",
        )

    contents = await file.read()

    if len(contents) > 10 * 1024 * 1024:
        raise HTTPException(
            status_code=413,
            detail="ZIP file exceeds the 10 MB limit.",
        )

    file_sources = {}
    ignored_directories = {
        ".git", ".venv", "venv", "__pycache__",
        "node_modules", "dist", "build",
    }
    max_source_bytes = 5 * 1024 * 1024
    total_source_bytes = 0

    try:
        with zipfile.ZipFile(io.BytesIO(contents)) as archive:
            for entry in archive.infolist():
                if entry.is_dir():
                    continue

                path = PurePosixPath(entry.filename)

                if path.is_absolute() or ".." in path.parts:
                    continue

                if any(
                    part.lower() in ignored_directories
                    for part in path.parts
                ):
                    continue

                if path.suffix.lower() != ".py":
                    continue

                if len(file_sources) >= 500:
                    break

                if entry.file_size > max_source_bytes:
                    continue

                if total_source_bytes + entry.file_size > max_source_bytes:
                    break

                try:
                    source_code = archive.read(entry).decode("utf-8")
                except (UnicodeDecodeError, RuntimeError):
                    continue

                file_sources[entry.filename] = source_code
                total_source_bytes += entry.file_size

    except zipfile.BadZipFile:
        raise HTTPException(
            status_code=400,
            detail="The uploaded file is not a valid ZIP archive.",
        )

    if not file_sources:
        raise HTTPException(
            status_code=400,
            detail="No usable Python files were found in the ZIP.",
        )

    dependencies = analyze_dependencies(file_sources)

    static_report = analyze_change_impact(
        dependencies,
        target_function,
    )

    
    try:
        ai_report = generate_ai_impact_report(
            file_sources,
            target_function,
            static_report,
        )
    except GeminiError as error:
        raise HTTPException(
            status_code=error.status_code,
            detail=error.user_message,
        ) from error
    except Exception as error:
        logger.warning(
            "AI impact analysis error: %s: %s",
            type(error).__name__,
            sanitize_error_text(error),
        )
        raise HTTPException(
            status_code=502,
            detail=(
                f"AI impact analysis failed: "
                f"{type(error).__name__}: {sanitize_error_text(error)}"
            ),
        ) from error

    return {
        "repository": file.filename,
        "target_function": target_function,
        "impact_report": ai_report,
    }

@app.post("/quick-analyze")
async def quick_analyze(
    request: str,
    file: UploadFile = File(...),
):
    """Run fast, deterministic change-impact analysis without a Gemini call."""
    started = time.perf_counter()

    if not file.filename or not file.filename.lower().endswith(".zip"):
        raise HTTPException(status_code=400, detail="Please upload a ZIP file.")

    contents = await file.read(MAX_UPLOAD_SIZE + 1)
    if len(contents) > MAX_UPLOAD_SIZE:
        raise HTTPException(status_code=413, detail="ZIP file exceeds the 10 MB upload limit.")

    file_sources = {}
    total_source_size = 0
    ignored_directories = {
        ".git", ".venv", "venv", "__pycache__",
        "node_modules", "build", "dist",
    }

    try:
        with zipfile.ZipFile(io.BytesIO(contents)) as archive:
            entries = [info for info in archive.infolist() if not info.is_dir()]
            if len(entries) > MAX_FILES:
                raise HTTPException(status_code=400, detail="ZIP contains too many files (maximum 500).")

            for info in entries:
                path = PurePosixPath(info.filename)
                if path.is_absolute() or ".." in path.parts or "\\" in info.filename:
                    continue
                if any(part.lower() in ignored_directories for part in path.parts):
                    continue
                if path.suffix.lower() != ".py":
                    continue
                if info.file_size > MAX_SOURCE_SIZE:
                    raise HTTPException(status_code=413, detail="A Python source file exceeds the size limit.")
                total_source_size += info.file_size
                if total_source_size > MAX_SOURCE_SIZE:
                    raise HTTPException(status_code=413, detail="Total Python source exceeds the 5 MB limit.")
                file_sources[info.filename] = archive.read(info).decode("utf-8", errors="replace")
    except zipfile.BadZipFile:
        raise HTTPException(status_code=400, detail="The uploaded file is not a valid ZIP archive.")

    if not file_sources:
        raise HTTPException(status_code=400, detail="No Python source files were found in the ZIP.")
    if not request or not request.strip():
        raise HTTPException(status_code=400, detail="Please provide an analysis request.")

    static_started = time.perf_counter()
    dependencies = analyze_dependencies(file_sources)

    request_lower = request.lower()
    candidates = []
    for name, entries in dependencies.get("definitions", {}).items():
        for item in entries:
            if item.get("type") != "function":
                continue
            for candidate_name in (name, item.get("qualified_name", "")):
                if candidate_name and candidate_name.lower() in request_lower:
                    candidates.append(candidate_name)

    target_function = max(set(candidates), key=len) if candidates else None
    if not target_function:
        raise HTTPException(
            status_code=400,
            detail="Quick Analysis needs a specific function or method name. Include its name in your request.",
        )

    static_report = analyze_change_impact(dependencies, target_function)
    static_seconds = round(time.perf_counter() - static_started, 4)

    target_definitions = static_report.get("target_definitions", [])
    target = target_definitions[0] if target_definitions else {}
    affected = static_report.get("affected_components", [])
    direct_callers = [
        item for item in affected
        if item.get("relationship") == "direct_caller"
    ]
    indirect_callers = [
        item for item in affected
        if item.get("relationship") == "indirect_caller"
    ]

    if static_report.get("found"):
        target_file = target.get("file", "Unknown file")
        target_line = target.get("line")
        target_parameters = target.get("parameters", [])
        signature = f"{target.get('name', target_function)}({', '.join(target_parameters)})"
        summary = (
            f"Modifying {target_function} may affect {len(direct_callers)} direct "
            f"caller(s) and {len(indirect_callers)} indirect caller(s) across "
            f"{len({item.get('file') for item in affected})} file(s). "
            "Review the listed call sites and verify behavior at each affected caller."
        )
        target_details = {
            "name": target.get("name", target_function),
            "qualified_name": target.get("qualified_name", target_function),
            "file": target_file,
            "line": target_line,
            "end_line": target.get("end_line"),
            "signature": signature,
            "parameters": target_parameters,
        }
    else:
        summary = f"The function {target_function} was not found in the uploaded repository."
        target_details = {
            "name": target_function,
            "file": None,
            "line": None,
            "signature": None,
            "parameters": [],
        }

    dependency_edges = [
        {
            "caller": item.get("qualified_name") or item.get("function"),
            "caller_file": item.get("file"),
            "call_line": item.get("call_line"),
            "callee": item.get("reason", "").rsplit(" calls ", 1)[-1].rstrip("."),
            "relationship": item.get("relationship"),
        }
        for item in affected
    ]

    quick_report = {
        "target": target_details,
        "summary": summary,
        "direct_callers": direct_callers,
        "indirect_callers": indirect_callers,
        "dependency_edges": dependency_edges,
        "affected_count": len(affected),
        "risk_indicators": [
            "A changed function contract can break its direct callers.",
            "Behavior changes can propagate through the listed indirect callers.",
            "Validate call arguments, return values, and error handling at the evidenced call sites.",
        ] if affected else [],
        "limitations": [
            f"{len(static_report.get('unresolved_calls', []))} call(s) in the repository could not be resolved statically."
        ] if static_report.get("unresolved_calls") else [],
        "unresolved_call_count": len(static_report.get("unresolved_calls", [])),
        "static_impact": static_report,
    }

    total_seconds = round(time.perf_counter() - started, 4)
    return {
        "mode": "quick",
        "repository": file.filename,
        "python_files_used": len(file_sources),
        "request": request,
        "target_function": target_function,
        "agent_answer": summary,
        "tools_used": ["static_dependency_analysis"],
        "tool_call_limit": 1,
        "performance": {
            "static_analysis_seconds": static_seconds,
            "total_seconds": total_seconds,
        },
        "impact_report": quick_report,
    }


@app.post("/agent/analyze")
async def agent_analyze(
    request: str,
    file: UploadFile = File(...),
):
    """Run the CodeLens agent on an uploaded Python repository ZIP."""

    if not file.filename or not file.filename.lower().endswith(".zip"):
        raise HTTPException(
            status_code=400,
            detail="Please upload a ZIP file.",
        )

    contents = await file.read(MAX_UPLOAD_SIZE + 1)

    if len(contents) > MAX_UPLOAD_SIZE:
        raise HTTPException(
            status_code=413,
            detail="ZIP file exceeds the 10 MB upload limit.",
        )

    file_sources = {}
    total_source_size = 0

    ignored_directories = {
        ".git", ".venv", "venv", "__pycache__",
        "node_modules", "build", "dist",
    }

    try:
        with zipfile.ZipFile(io.BytesIO(contents)) as archive:
            entries = [
                info for info in archive.infolist()
                if not info.is_dir()
            ]

            if len(entries) > MAX_FILES:
                raise HTTPException(
                    status_code=400,
                    detail="ZIP contains too many files (maximum 500).",
                )

            for info in entries:
                path = PurePosixPath(info.filename)

                if (
                    path.is_absolute()
                    or ".." in path.parts
                    or "\\" in info.filename
                ):
                    continue

                if any(
                    part.lower() in ignored_directories
                    for part in path.parts
                ):
                    continue

                if path.suffix.lower() != ".py":
                    continue

                if info.file_size > MAX_SOURCE_SIZE:
                    raise HTTPException(
                        status_code=413,
                        detail="A Python source file exceeds the size limit.",
                    )

                total_source_size += info.file_size

                if total_source_size > MAX_SOURCE_SIZE:
                    raise HTTPException(
                        status_code=413,
                        detail="Total Python source exceeds the 5 MB limit.",
                    )

                source_code = archive.read(info).decode(
                    "utf-8", errors="replace"
                )
                file_sources[info.filename] = source_code

    except zipfile.BadZipFile:
        raise HTTPException(
            status_code=400,
            detail="The uploaded file is not a valid ZIP archive.",
        )

    if not file_sources:
        raise HTTPException(
            status_code=400,
            detail="No Python source files were found in the ZIP.",
        )

    try:
        result = run_code_agent(file_sources, request)
    except GeminiError as error:
        raise HTTPException(
            status_code=error.status_code,
            detail=error.user_message,
        ) from error
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error))
    except Exception as error:
        logger.error(
            "CodeLens agent request failed: %s: %s",
            type(error).__name__,
            sanitize_error_text(error),
        )
        raise HTTPException(
            status_code=502,
            detail=f"Agent analysis failed: {type(error).__name__}: {sanitize_error_text(error)}",
        ) from error

    return {
        "repository": file.filename,
        "python_files_used": len(file_sources),
        **result,
    }



@app.post("/analyze-gatv2-preview")
async def analyze_gatv2_preview(
    target_function: str,
    file: UploadFile = File(...),
):
    """Run an explicitly untrained GATv2 forward-pass demonstration.

    This endpoint demonstrates the graph -> features -> PyG -> GATv2
    integration. It intentionally does not present random, untrained logits
    as impact predictions.
    """
    if not file.filename or not file.filename.lower().endswith(".zip"):
        raise HTTPException(status_code=400, detail="Please upload a ZIP file.")

    contents = await file.read(MAX_UPLOAD_SIZE + 1)
    if len(contents) > MAX_UPLOAD_SIZE:
        raise HTTPException(status_code=413, detail="ZIP file exceeds the 10 MB upload limit.")

    file_sources = {}
    total_source_size = 0
    ignored_directories = {
        ".git", ".venv", "venv", "__pycache__",
        "node_modules", "build", "dist",
    }

    try:
        with zipfile.ZipFile(io.BytesIO(contents)) as archive:
            entries = [info for info in archive.infolist() if not info.is_dir()]
            if len(entries) > MAX_FILES:
                raise HTTPException(status_code=400, detail="ZIP contains too many files (maximum 500).")

            for info in entries:
                path = PurePosixPath(info.filename)
                if path.is_absolute() or ".." in path.parts or "\\" in info.filename:
                    continue
                if any(part.lower() in ignored_directories for part in path.parts):
                    continue
                if path.suffix.lower() != ".py":
                    continue
                if info.file_size > MAX_SOURCE_SIZE:
                    raise HTTPException(status_code=413, detail="A Python source file exceeds the size limit.")
                total_source_size += info.file_size
                if total_source_size > MAX_SOURCE_SIZE:
                    raise HTTPException(status_code=413, detail="Total Python source exceeds the 5 MB limit.")
                file_sources[info.filename] = archive.read(info).decode("utf-8", errors="replace")
    except zipfile.BadZipFile:
        raise HTTPException(status_code=400, detail="The uploaded file is not a valid ZIP archive.")

    if not file_sources:
        raise HTTPException(status_code=400, detail="No Python source files were found in the ZIP.")

    dependencies = analyze_dependencies(file_sources)
    graph = build_function_graph(dependencies)
    if not graph.get("nodes"):
        raise HTTPException(status_code=422, detail="No function nodes were found to build a GATv2 graph.")

    feature_result = extract_node_features(graph, file_sources)
    gat_inputs = build_gat_inputs(graph, feature_result)

    target_matches = [
        node for node in graph["nodes"]
        if target_function in {
            node.get("name"),
            node.get("qualified_name"),
            node.get("id"),
        }
    ]
    if not target_matches:
        raise HTTPException(
            status_code=404,
            detail=f"Target function '{target_function}' was not found in the function graph. Use its function or qualified name.",
        )
    if len(target_matches) > 1:
        choices = [node["qualified_name"] for node in target_matches]
        raise HTTPException(
            status_code=409,
            detail={"message": "Target name is ambiguous; use a qualified function name.", "matches": choices},
        )

    target_node = target_matches[0]
    target_index = graph["node_index"][target_node["id"]]
    candidate_indices = [
        index for index, node in enumerate(graph["nodes"])
        if index != target_index
    ]

    try:
        import torch
        from gat_model import CodeLensGATv2

        data = to_pyg_data(gat_inputs)
        model = CodeLensGATv2(input_dim=len(gat_inputs["feature_names"]))
        model.eval()
        with torch.no_grad():
            output = model(data, target_index, candidate_indices)
    except ImportError as error:
        raise HTTPException(
            status_code=503,
            detail="GATv2 preview requires compatible PyTorch and PyTorch Geometric installations.",
        ) from error
    except Exception as error:
        logger.exception("GATv2 preview failed")
        raise HTTPException(
            status_code=500,
            detail=f"GATv2 preview failed: {type(error).__name__}: {error}",
        ) from error

    return {
        "mode": "gatv2_forward_pass_preview",
        "repository": file.filename,
        "target": {
            "name": target_node["name"],
            "qualified_name": target_node["qualified_name"],
            "file": target_node["file"],
            "line": target_node["line"],
            "node_index": target_index,
            "node_id": target_node["id"],
        },
        "graph": {
            **graph["statistics"],
            **gat_inputs["statistics"],
            "nodes": [
                {
                    "id": node["id"],
                    "name": node["name"],
                    "qualified_name": node["qualified_name"],
                    "file": node["file"],
                    "line": node["line"],
                    "fan_in": node["fan_in"],
                    "fan_out": node["fan_out"],
                }
                for node in graph["nodes"]
            ],
            "edges": [
                {
                    "source": edge["source"],
                    "target": edge["target"],
                    "evidence": edge["evidence"],
                }
                for edge in graph["call_edges"]
            ],
        },
        "features": {
            "names": gat_inputs["feature_names"],
            "count": len(gat_inputs["feature_names"]),
            "source_available_nodes": feature_result["statistics"]["nodes_with_source"],
        },
        "model": {
            "architecture": "GATv2Conv",
            "input_features": len(gat_inputs["feature_names"]),
            "hidden_channels": model.hidden_channels,
            "attention_heads": model.conv1.heads,
            "embedding_dimension": int(output["node_embeddings"].shape[1]),
            "candidate_pairs_processed": len(candidate_indices),
            "forward_pass_completed": True,
            "training_status": "untrained",
            "prediction_status": "not_available",
            "notice": (
                "This is an integration preview using freshly initialized weights. "
                "Its logits are not impact predictions and must not be interpreted "
                "as model accuracy or evidence."
            ),
        },
    }
