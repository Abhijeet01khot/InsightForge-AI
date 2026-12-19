from pydantic import BaseModel, ConfigDict, Field, StrictInt


class EvidenceSelection(BaseModel):
    model_config = ConfigDict(extra="forbid")
    findings: list[StrictInt] = Field(min_length=1, max_length=5)


def validated_interpretation(response, statements):
    """Resolve a selection only when every reference belongs to this run."""
    ids = EvidenceSelection.model_validate_json(response).findings
    if len(set(ids)) != len(ids) or any(i < 0 or i >= len(statements) for i in ids):
        raise ValueError("Invalid evidence reference")
    return "\n\n".join(statements[i] for i in ids)
