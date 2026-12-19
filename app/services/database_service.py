
from datetime import datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import AnalysisRun, Dataset


def create_dataset(
    session: Session,
    *,
    original_filename: str,
    file_type: str,
    file_size_bytes: int,
    row_count: int | None = None,
    column_count: int | None = None,
) -> Dataset:
    """Add a dataset record within the caller's transaction."""
    if not original_filename.strip():
        raise ValueError("Filename cannot be empty.")

    if file_type not in {"csv", "xlsx"}:
        raise ValueError("File type must be csv or xlsx.")

    if file_size_bytes <= 0:
        raise ValueError("File size must be greater than zero.")

    if row_count is not None and row_count < 0:
        raise ValueError("Row count cannot be negative.")

    if column_count is not None and column_count < 0:
        raise ValueError("Column count cannot be negative.")

    dataset = Dataset(
        original_filename=original_filename.strip(),
        file_type=file_type,
        file_size_bytes=file_size_bytes,
        row_count=row_count,
        column_count=column_count,
    )

    session.add(dataset)
    session.flush()

    return dataset


def get_dataset(
    session: Session,
    dataset_id: int,
) -> Dataset | None:
    """Retrieve a dataset by its database ID."""
    return session.get(Dataset, dataset_id)


def create_analysis_run(
    session: Session,
    *,
    dataset_id: int,
    status: str = "pending",
    profile: dict[str, Any] | None = None,
    insights: dict[str, Any] | None = None,
    error_message: str | None = None,
    completed_at: datetime | None = None,
) -> AnalysisRun:
    """Create an analysis record linked to an existing dataset."""
    allowed_statuses = {"pending", "running", "completed", "failed"}

    if status not in allowed_statuses:
        raise ValueError("Invalid analysis status.")

    dataset = session.get(Dataset, dataset_id)
    if dataset is None:
        raise ValueError("Dataset does not exist.")

    if status == "completed" and completed_at is None:
        completed_at = datetime.now()

    if status != "completed" and completed_at is not None:
        raise ValueError(
            "Only completed analysis runs may have completed_at set."
        )

    analysis_run = AnalysisRun(
        dataset_id=dataset_id,
        status=status,
        profile_json=profile,
        insights_json=insights,
        error_message=error_message,
        completed_at=completed_at,
    )

    session.add(analysis_run)
    session.flush()

    return analysis_run


def list_analysis_runs(
    session: Session,
    dataset_id: int,
) -> list[AnalysisRun]:
    """Return analysis history for a dataset, newest first."""
    statement = (
        select(AnalysisRun)
        .where(AnalysisRun.dataset_id == dataset_id)
        .order_by(AnalysisRun.created_at.desc(), AnalysisRun.id.desc())
    )

    return list(session.scalars(statement).all())
