from typing import List, Literal, Optional
from pydantic import BaseModel, Field, field_validator

ConfidenceLevel = Literal["high", "medium", "low"]
FlagCategory = Literal[
    "unreadable_text",
    "uncertain_arrow",
    "missing_connection",
    "potentially_incorrect",
]
FlagSeverity = Literal["high", "medium", "low"]
FlagSource = Literal["model", "validation"]
VerificationStatus = Literal["pending", "verified", "needs_correction"]

DEFAULT_CONFIDENCE_DISCLAIMER = (
    "Model-reported confidence is a heuristic self-assessment, not a calibrated "
    "probability. Review flagged items and confirm with human verification."
)

_CATEGORY_ALIASES = {
    "unreadable": "unreadable_text",
    "illegible_text": "unreadable_text",
    "blurry_text": "unreadable_text",
    "unclear_text": "unreadable_text",
    "uncertain_arrows": "uncertain_arrow",
    "unclear_arrow": "uncertain_arrow",
    "ambiguous_arrow": "uncertain_arrow",
    "missing_connections": "missing_connection",
    "disconnected": "missing_connection",
    "orphan_node": "missing_connection",
    "incorrect_interpretation": "potentially_incorrect",
    "potentially_incorrect_interpretation": "potentially_incorrect",
    "hallucination": "potentially_incorrect",
    "low_confidence": "potentially_incorrect",
}


def _normalize_level(value: object, default: str = "medium") -> str:
    if isinstance(value, str):
        cleaned = value.strip().lower()
        if cleaned in {"high", "medium", "low"}:
            return cleaned
    return default


class Component(BaseModel):
    id: str = Field(description="Unique identifier such as node_1")
    label: str = Field(description="Visible label, or [unreadable] if unclear")
    type: str = Field(description="Shape/object type, e.g. process, decision, arrow, text, database")
    description: Optional[str] = None
    confidence: ConfidenceLevel = "medium"

    @field_validator("confidence", mode="before")
    @classmethod
    def normalize_confidence(cls, value: object) -> str:
        return _normalize_level(value, "medium")


class Relationship(BaseModel):
    source: str
    target: str
    type: str = Field(description="e.g. directed, contains, connected_to, sequence")
    label: Optional[str] = None
    confidence: ConfidenceLevel = "medium"

    @field_validator("confidence", mode="before")
    @classmethod
    def normalize_confidence(cls, value: object) -> str:
        return _normalize_level(value, "medium")


class DetectionFlag(BaseModel):
    category: FlagCategory
    severity: FlagSeverity = "medium"
    source: FlagSource = "model"
    target_id: Optional[str] = None
    message: str

    @field_validator("category", mode="before")
    @classmethod
    def normalize_category(cls, value: object) -> str:
        if isinstance(value, str):
            cleaned = value.strip().lower().replace(" ", "_").replace("-", "_")
            if cleaned in {
                "unreadable_text",
                "uncertain_arrow",
                "missing_connection",
                "potentially_incorrect",
            }:
                return cleaned
            if cleaned in _CATEGORY_ALIASES:
                return _CATEGORY_ALIASES[cleaned]
        return "potentially_incorrect"

    @field_validator("severity", mode="before")
    @classmethod
    def normalize_severity(cls, value: object) -> str:
        return _normalize_level(value, "medium")

    @field_validator("source", mode="before")
    @classmethod
    def normalize_source(cls, value: object) -> str:
        if isinstance(value, str) and value.strip().lower() in {"model", "validation"}:
            return value.strip().lower()
        return "model"


class HumanVerification(BaseModel):
    status: VerificationStatus = "pending"
    notes: str = ""
    checked_flags: List[str] = Field(default_factory=list)
    verified_at: Optional[str] = None


class VerificationRequest(BaseModel):
    status: VerificationStatus
    notes: str = ""
    checked_flags: List[str] = Field(default_factory=list)


class AnalysisResult(BaseModel):
    image_type: str
    description: str
    components: List[Component] = Field(default_factory=list)
    relationships: List[Relationship] = Field(default_factory=list)
    steps: List[str] = Field(default_factory=list)
    observations: List[str] = Field(default_factory=list)
    uncertainties: List[str] = Field(default_factory=list)
    limitations: List[str] = Field(default_factory=list)
    flags: List[DetectionFlag] = Field(default_factory=list)
    confidence_disclaimer: str = DEFAULT_CONFIDENCE_DISCLAIMER
