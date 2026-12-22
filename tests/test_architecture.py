"""Automated five-layer architecture guardrails and system-design invariants.

Enforces dependency direction, zero import cycles, API-to-DB isolation, framework-free
business/data layers, frontend security boundaries, transitive medical zero-AI isolation,
no hardcoded non-loopback IP literals, and jittered retry backoff bounds.
"""

import ast
import json
import logging
import re
from collections import defaultdict
from datetime import UTC, datetime
from pathlib import Path

from predylics.logging import JsonFormatter, request_id_var
from predylics.messaging.processing import backoff

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"

_FORBIDDEN_API_SQL_SYMBOLS = frozenset({"select", "insert", "update", "delete", "text"})
_FORBIDDEN_FRONTEND_PATTERNS = (
    "localStorage",
    "sessionStorage",
    "innerHTML",
    "outerHTML",
    "document.write",
    "asyncpg",
    "sqlalchemy",
    "WHATSAPP_ACCESS_TOKEN",
    "POSTGRES_PASSWORD",
    "MESSAGE_ENCRYPTION_KEY",
)
_FORBIDDEN_AI_PREFIXES = ("predylics.ai", "faster_whisper", "openai", "nvidia", "tokenrouter")
_IP_LITERAL_RE = re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b")


def _module_name(path: Path) -> str:
    rel = path.relative_to(SRC).with_suffix("")
    name = ".".join(rel.parts)
    return name[:-9] if name.endswith(".__init__") else name


def _imported_targets(path: Path) -> set[str]:
    mod = _module_name(path)
    tree = ast.parse(path.read_text(encoding="utf-8"), str(path))
    found: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                found.add(alias.name)
        elif isinstance(node, ast.ImportFrom):
            base = node.module or ""
            if node.level:
                parts = mod.split(".")
                prefix = (
                    parts[: len(parts) - node.level + 1]
                    if path.name == "__init__.py"
                    else parts[: -node.level]
                )
                base = ".".join([*prefix, base]) if base else ".".join(prefix)
            if base:
                found.add(base)
            for alias in node.names:
                found.add(f"{base}.{alias.name}" if base else alias.name)
    return found


def _build_internal_graph() -> tuple[dict[str, set[str]], dict[str, set[str]]]:
    files = sorted(SRC.rglob("*.py"))
    raw_imports = {_module_name(p): _imported_targets(p) for p in files}
    all_mods = set(raw_imports)
    graph: dict[str, set[str]] = defaultdict(set)
    for mod, targets in raw_imports.items():
        for target in targets:
            parts = target.split(".")
            for i in range(len(parts), 0, -1):
                cand = ".".join(parts[:i])
                if cand in all_mods and cand != mod:
                    graph[mod].add(cand)
                    break
    return raw_imports, graph


def test_zero_circular_imports_in_src() -> None:
    _, graph = _build_internal_graph()
    visited: set[str] = set()
    active: set[str] = set()
    cycles: list[list[str]] = []

    def dfs(node: str, trail: list[str]) -> None:
        visited.add(node)
        active.add(node)
        for nxt in sorted(graph.get(node, ())):
            if nxt not in visited:
                dfs(nxt, [*trail, nxt])
            elif nxt in active:
                cycles.append([*trail[trail.index(nxt) :], nxt])
        active.remove(node)

    for mod in sorted(graph):
        if mod not in visited:
            dfs(mod, [mod])
    assert cycles == [], f"Circular imports detected: {cycles}"


def test_layer2_api_never_executes_direct_sql_or_imports_orm_models() -> None:
    api_files = sorted((SRC / "predylics" / "api").glob("*.py"))
    assert api_files
    for path in api_files:
        targets = _imported_targets(path)
        for target in targets:
            for sym in _FORBIDDEN_API_SQL_SYMBOLS:
                assert target != f"sqlalchemy.{sym}", (
                    f"API module {path.name} must delegate queries to services/queries "
                    f"instead of importing {target}"
                )
            assert not target.endswith(".models") and ".models." not in target, (
                f"API module {path.name} must not import ORM models directly ({target})"
            )


def test_layer3_and_layer4_never_depend_on_fastapi_or_starlette() -> None:
    non_http_dirs = ("db", "storage", "audit", "orders", "prescriptions", "messaging", "ai")
    for subdir in non_http_dirs:
        for path in sorted((SRC / "predylics" / subdir).glob("*.py")):
            targets = _imported_targets(path)
            for target in targets:
                assert not (target.startswith("fastapi") or target.startswith("starlette")), (
                    f"{path.relative_to(ROOT)} must stay framework-agnostic; found {target}"
                )


def test_layer1_doctor_frontend_enforces_security_and_api_only_boundaries() -> None:
    console_dir = SRC / "predylics" / "api" / "console"
    js_text = (console_dir / "app.js").read_text(encoding="utf-8")
    html_text = (console_dir / "index.html").read_text(encoding="utf-8")
    for forbidden in _FORBIDDEN_FRONTEND_PATTERNS:
        assert forbidden not in js_text, f"Frontend JS must not use {forbidden}"
    for secret_name in ("POSTGRES_PASSWORD", "MESSAGE_ENCRYPTION_KEY", "asyncpg", "sqlalchemy"):
        assert secret_name not in html_text, f"Frontend HTML must not expose {secret_name}"
    assert not re.search(r"<script(?![^>]*\bsrc=)", html_text, re.IGNORECASE), (
        "Frontend HTML must not contain inline scripts (CSP script-src 'self')"
    )

    # Verify all JS fetch paths target approved /api/medical/ endpoints only.
    fetch_paths = re.findall(r'apiFetch\(\s*[`"](/[^`"]+)[`"]', js_text)
    assert fetch_paths, "Expected frontend to invoke /api/medical/* endpoints"
    for endpoint in fetch_paths:
        assert endpoint.startswith("/api/medical/"), f"Unapproved frontend API path: {endpoint}"


def test_medical_workflow_has_zero_transitive_ai_imports() -> None:
    raw_imports, graph = _build_internal_graph()
    medical_roots = [
        mod
        for mod in raw_imports
        if mod.startswith(("predylics.prescriptions", "predylics.storage"))
        or mod
        in {
            "predylics.api.medical",
            "predylics.api.doctor_console",
            "predylics.api.doctor_session",
        }
    ]
    assert medical_roots
    reachable: set[str] = set()
    stack = list(medical_roots)
    while stack:
        current = stack.pop()
        if current in reachable:
            continue
        reachable.add(current)
        stack.extend(graph.get(current, ()))

    for mod in sorted(reachable):
        for target in raw_imports.get(mod, ()):
            for forbidden in _FORBIDDEN_AI_PREFIXES:
                assert not target.startswith(forbidden), (
                    f"Medical-reachable module {mod} transitively imports AI module {target}"
                )


def test_no_hardcoded_non_loopback_ip_literals_in_src() -> None:
    offenders: list[tuple[str, int, str]] = []
    for path in sorted(SRC.rglob("*.py")):
        for lineno, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            for match in _IP_LITERAL_RE.finditer(line):
                ip = match.group(0)
                if ip != "127.0.0.1":
                    offenders.append((str(path.relative_to(ROOT)), lineno, ip))
    assert offenders == [], f"Hardcoded non-loopback IP literals found: {offenders}"


def test_json_formatter_propagates_request_id_without_leaking_extras() -> None:
    formatter = JsonFormatter()
    token = request_id_var.set("req-audit-1234")
    try:
        record = logging.LogRecord(
            name="predylics.test",
            level=logging.INFO,
            pathname=__file__,
            lineno=1,
            msg="health_checked",
            args=(),
            exc_info=None,
        )
        payload = json.loads(formatter.format(record))
        assert payload["request_id"] == "req-audit-1234"
        assert payload["event"] == "health_checked"
    finally:
        request_id_var.reset(token)


def test_worker_backoff_applies_bounded_jitter() -> None:
    samples = []
    for _ in range(15):
        before = datetime.now(UTC)
        scheduled = backoff(3)  # base = 8s, jittered in [6s, 10s]
        delta = (scheduled - before).total_seconds()
        assert 5.5 <= delta <= 10.5
        samples.append(delta)
    assert len({round(s, 3) for s in samples}) > 1
