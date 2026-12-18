import re
from typing import List, Set, Tuple
from backend.schemas import (
    AnalysisResult,
    DEFAULT_CONFIDENCE_DISCLAIMER,
    DetectionFlag,
)

_UNREADABLE_PATTERNS = re.compile(
    r"(\[unreadable\]|\bunreadable\b|\billegible\b|\bblurry\b|\bindecipherable\b|\?\?\?)",
    re.IGNORECASE,
)
_UNCERTAIN_PATTERNS = re.compile(
    r"(\buncertain\b|\bambiguous\b|\bunclear\b|\bguess(?:ed|ing)?\b|\bmaybe\b|\bprobably\b|\bpossibly\b|\bassumed\b|\?)",
    re.IGNORECASE,
)
_ARROW_UNCERTAIN_TYPES = {
    "unknown",
    "unclear",
    "ambiguous",
    "undirected",
    "uncertain",
    "dashed_uncertain",
}
_NON_CONNECTED_TYPES = {
    "text",
    "title",
    "header",
    "caption",
    "legend",
    "label",
    "note",
    "annotation",
}


def _has_text_match(pattern: re.Pattern, *values: object) -> bool:
    return any(bool(v and pattern.search(str(v))) for v in values)


def apply_validation_rules(result: AnalysisResult) -> AnalysisResult:
    """Run deterministic validation rules to detect errors and confidence mismatches."""
    flags: List[DetectionFlag] = list(result.flags)
    seen: Set[Tuple[str, str, str]] = {
        (f.category, f.target_id or "", f.message.strip().lower()) for f in flags
    }

    def add_flag(
        category: str,
        message: str,
        severity: str = "medium",
        target_id: str | None = None,
    ) -> None:
        key = (category, target_id or "", message.strip().lower())
        if key in seen:
            return
        seen.add(key)
        flags.append(
            DetectionFlag(
                category=category,
                severity=severity,
                source="validation",
                target_id=target_id,
                message=message,
            )
        )

    component_ids = [c.id for c in result.components]
    component_id_set = set(component_ids)

    # Check duplicate component IDs
    seen_ids: Set[str] = set()
    for comp in result.components:
        if comp.id in seen_ids:
            add_flag(
                "potentially_incorrect",
                f"Duplicate component ID '{comp.id}' detected; relationships may map to the wrong node.",
                severity="high",
                target_id=comp.id,
            )
        seen_ids.add(comp.id)

    # Validate individual components
    for comp in result.components:
        is_unreadable = (
            not comp.label.strip()
            or _has_text_match(_UNREADABLE_PATTERNS, comp.label, comp.description)
        )
        if is_unreadable:
            add_flag(
                "unreadable_text",
                f"Component '{comp.id}' ({comp.label or 'empty label'}) contains unreadable or unclear text.",
                severity="high",
                target_id=comp.id,
            )
            if comp.confidence == "high":
                add_flag(
                    "potentially_incorrect",
                    f"Component '{comp.id}' is marked unreadable/unclear but has high model confidence; verify manually.",
                    severity="high",
                    target_id=comp.id,
                )
        elif comp.confidence == "high" and _has_text_match(
            _UNCERTAIN_PATTERNS, comp.label, comp.description
        ):
            add_flag(
                "potentially_incorrect",
                f"Component '{comp.id}' description/label expresses uncertainty despite high confidence.",
                severity="medium",
                target_id=comp.id,
            )

        if comp.confidence == "low":
            add_flag(
                "potentially_incorrect",
                f"Component '{comp.id}' ({comp.label}) has low model confidence and may be misinterpreted.",
                severity="high",
                target_id=comp.id,
            )

    # Validate relationships (uncertain arrows, unreadable labels, dangling refs)
    connected_ids: Set[str] = set()
    for rel in result.relationships:
        rel_id = f"{rel.source} -> {rel.target}"
        connected_ids.add(rel.source)
        connected_ids.add(rel.target)

        if rel.source not in component_id_set:
            add_flag(
                "missing_connection",
                f"Relationship '{rel_id}' references missing source component '{rel.source}'.",
                severity="high",
                target_id=rel_id,
            )
            add_flag(
                "potentially_incorrect",
                f"Relationship '{rel_id}' uses an undefined source ID '{rel.source}'.",
                severity="high",
                target_id=rel_id,
            )
        if rel.target not in component_id_set:
            add_flag(
                "missing_connection",
                f"Relationship '{rel_id}' references missing target component '{rel.target}'.",
                severity="high",
                target_id=rel_id,
            )
            add_flag(
                "potentially_incorrect",
                f"Relationship '{rel_id}' uses an undefined target ID '{rel.target}'.",
                severity="high",
                target_id=rel_id,
            )

        if _has_text_match(_UNREADABLE_PATTERNS, rel.label):
            add_flag(
                "unreadable_text",
                f"Relationship '{rel_id}' has an unreadable or unclear label ({rel.label}).",
                severity="high",
                target_id=rel_id,
            )

        rel_type_lower = rel.type.strip().lower()
        is_uncertain_arrow = (
            rel.confidence == "low"
            or rel_type_lower in _ARROW_UNCERTAIN_TYPES
            or _has_text_match(_UNCERTAIN_PATTERNS, rel.type, rel.label)
        )
        if is_uncertain_arrow:
            add_flag(
                "uncertain_arrow",
                f"Connection '{rel_id}' ({rel.type}) has {rel.confidence} confidence or uncertain direction/label.",
                severity="high" if rel.confidence == "low" else "medium",
                target_id=rel_id,
            )
        elif rel.confidence == "medium":
            add_flag(
                "uncertain_arrow",
                f"Connection '{rel_id}' ({rel.type}) has medium confidence; verify arrow direction and endpoints.",
                severity="low",
                target_id=rel_id,
            )

    # Detect disconnected components / missing connections
    connectable_components = [
        c for c in result.components if c.type.strip().lower() not in _NON_CONNECTED_TYPES
    ]
    if len(connectable_components) >= 2 and not result.relationships:
        add_flag(
            "missing_connection",
            "Multiple components were detected, but no relationships were extracted; check for missed arrows or links.",
            severity="high",
        )
    elif len(connectable_components) >= 2:
        for comp in connectable_components:
            if comp.id not in connected_ids:
                add_flag(
                    "missing_connection",
                    f"Component '{comp.id}' ({comp.label}) is disconnected (no incoming or outgoing edges).",
                    severity="medium",
                    target_id=comp.id,
                )

    # Detect suspiciously uniform high confidence when uncertainties are listed
    all_high = (
        bool(result.components or result.relationships)
        and all(c.confidence == "high" for c in result.components)
        and all(r.confidence == "high" for r in result.relationships)
    )
    if all_high and result.uncertainties:
        add_flag(
            "potentially_incorrect",
            "All components and relationships were marked high confidence despite reported uncertainties.",
            severity="medium",
        )

    # Mirror textual uncertainty notes that were not explicitly flagged yet
    for item in result.uncertainties:
        if _has_text_match(_UNREADABLE_PATTERNS, item) and not any(
            f.category == "unreadable_text" for f in flags
        ):
            add_flag("unreadable_text", item, severity="medium")
        elif re.search(r"\b(missing|disconnected|no connection|broken)\b", item, re.IGNORECASE) and not any(
            f.category == "missing_connection" for f in flags
        ):
            add_flag("missing_connection", item, severity="medium")
        elif re.search(r"\b(arrow|direction|connector|edge)\b", item, re.IGNORECASE) and not any(
            f.category == "uncertain_arrow" for f in flags
        ):
            add_flag("uncertain_arrow", item, severity="medium")

    if not result.components:
        add_flag(
            "potentially_incorrect",
            "No components were extracted from the image; the interpretation may be incomplete or incorrect.",
            severity="high",
        )

    return result.model_copy(
        update={
            "flags": flags,
            "confidence_disclaimer": DEFAULT_CONFIDENCE_DISCLAIMER,
        }
    )
