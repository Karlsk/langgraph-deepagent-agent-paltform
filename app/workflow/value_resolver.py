"""Unified value syntax: one recursive resolver for refs, templates and literals (CONTRACT §4.3).

Leaf shapes (V-01..V-03): ``{ref: [seg, ...]}`` is the only reference object
(type-faithful), any string is a template (``${a.b.c}`` interpolation with
``$${`` escaping), everything else is a literal that gets recursed into. Save
time collects every path via :func:`extract_ref_paths` into ``check_refs``.
"""

import json
import re
from collections.abc import Mapping
from typing import Any

from pydantic import JsonValue

from app.workflow.models import InvalidRefError
from app.workflow.var_pool import RefPath, VarPool

REF_KEY = "ref"
TEMPLATE_RE: re.Pattern[str] = re.compile(r"\$(\$?)\{([^}]*)\}")

__all__ = [
    "REF_KEY",
    "TEMPLATE_RE",
    "extract_ref_paths",
    "parse_ref_string",
    "render_template",
    "resolve_value",
    "rewrite_ref_paths",
]


def resolve_value(value: Any, pool: VarPool) -> Any:
    """Recursively resolve a DSL value against the pool (all node inputs share this).

    Leaves: exact ``{ref: [...]}`` dicts resolve type-faithful via ``pool.get``
    (segments must be non-empty strings, else InvalidRefError); strings go
    through :func:`render_template`; lists and dicts recurse; any other literal
    passes through unchanged.
    """
    if isinstance(value, dict) and set(value) == {REF_KEY}:
        return pool.get(_ref_segments(value))
    if isinstance(value, str):
        return render_template(value, pool)
    if isinstance(value, list):
        return [resolve_value(item, pool) for item in value]
    if isinstance(value, dict):
        return {key: resolve_value(item, pool) for key, item in value.items()}
    return value


def render_template(text: str, pool: VarPool) -> str:
    """Interpolate ``${a.b.c}`` placeholders; ``$${`` escapes to a literal ``${``.

    A placeholder that does not resolve raises MissingRefError (never blank or
    literal passthrough). Frozen stringification: str as-is, dict/list via
    ``json.dumps(..., ensure_ascii=False)``, everything else via ``str()``.
    """

    def _sub(match: re.Match[str]) -> str:
        if match.group(1):
            return match.group(0)[1:]
        return _stringify(pool.get(parse_ref_string(match.group(2))))

    return TEMPLATE_RE.sub(_sub, text)


def extract_ref_paths(value: Any) -> list[RefPath]:
    """Collect every reference path inside a value (refs plus template placeholders).

    Deduplicated, first-seen order preserved; escaped ``$${`` placeholders are
    skipped. Feeds ``check_refs`` so save time and run time share one pipeline.
    """
    found: list[RefPath] = []
    seen: set[RefPath] = set()

    def _walk(item: Any) -> None:
        if isinstance(item, dict) and set(item) == {REF_KEY}:
            _add(_ref_segments(item))
            return
        if isinstance(item, str):
            for match in TEMPLATE_RE.finditer(item):
                if match.group(1):
                    continue
                _add(parse_ref_string(match.group(2)))
            return
        if isinstance(item, list):
            for entry in item:
                _walk(entry)
            return
        if isinstance(item, dict):
            for entry in item.values():
                _walk(entry)

    def _add(path: RefPath) -> None:
        if path not in seen:
            seen.add(path)
            found.append(path)

    _walk(value)
    return found


def parse_ref_string(s: str) -> RefPath:
    """Split a dotted reference string into segments; empty segments raise InvalidRefError."""
    parts = tuple(s.split("."))
    if any(not part for part in parts):
        raise InvalidRefError(f"invalid ref string: {s!r}")
    return parts


def rewrite_ref_paths(value: Any, mapping: dict[str, str]) -> Any:
    """Rewrite every reference and template path in a value by key-rename mapping.

    The mapping renames the name directly under the root (node keys and state
    variables) for snippet copying (P6); unmapped paths are kept as-is.
    """

    def _renamed(path: RefPath) -> RefPath:
        if len(path) >= 2 and path[1] in mapping:
            return (path[0], mapping[path[1]], *path[2:])
        return path

    def _rewrite(item: Any) -> Any:
        if isinstance(item, dict) and set(item) == {REF_KEY}:
            return {REF_KEY: list(_renamed(_ref_segments(item)))}
        if isinstance(item, str):
            return TEMPLATE_RE.sub(_rewrite_placeholder, item)
        if isinstance(item, list):
            return [_rewrite(entry) for entry in item]
        if isinstance(item, dict):
            return {key: _rewrite(entry) for key, entry in item.items()}
        return item

    def _rewrite_placeholder(match: re.Match[str]) -> str:
        if match.group(1):
            return match.group(0)[1:]
        path = _renamed(parse_ref_string(match.group(2)))
        return "${" + ".".join(path) + "}"

    return _rewrite(value)


def _ref_segments(value: dict[str, Any]) -> RefPath:
    """Validate a ``{ref: [...]}`` leaf and return its segments (InvalidRefError otherwise)."""
    segments = value[REF_KEY]
    if not isinstance(segments, list) or not segments:
        raise InvalidRefError(f"ref segments must be a non-empty list: {segments!r}")
    if any(not isinstance(seg, str) or not seg for seg in segments):
        raise InvalidRefError(f"ref segments must be non-empty strings: {segments!r}")
    return tuple(segments)


def _stringify(value: Any) -> str:
    """Frozen template stringification (CONTRACT §4.3)."""
    if isinstance(value, str):
        return value
    if isinstance(value, (dict, list)):
        return json.dumps(value, ensure_ascii=False)
    return str(value)


def _rewrite_snippet_value(value: JsonValue, mapping: Mapping[RefPath, RefPath]) -> JsonValue:
    """Redirect each original full path once, preserving escaped placeholder bytes."""
    # Use the formal extractor to reject invalid leaves before conversion.
    extract_ref_paths(value)

    def placeholder(match: re.Match[str]) -> str:
        if match.group(1):
            return match.group(0)
        path = parse_ref_string(match.group(2))
        return "${" + ".".join(mapping.get(path, path)) + "}"

    def rewrite(item: JsonValue) -> JsonValue:
        if isinstance(item, dict) and set(item) == {REF_KEY}:
            path = _ref_segments(item)
            return {REF_KEY: list(mapping.get(path, path))}
        if isinstance(item, str):
            return TEMPLATE_RE.sub(placeholder, item)
        if isinstance(item, list):
            return [rewrite(child) for child in item]
        if isinstance(item, dict):
            return {key: rewrite(child) for key, child in item.items()}
        return item

    return rewrite(value)
