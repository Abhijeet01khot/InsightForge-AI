
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.database import Base
from app.services.database_service import (
    create_analysis_run,
    create_dataset,
    get_dataset,
    list_analysis_runs,
)


@pytest.fixture
def db_session():
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)

    with Session(engine) as session:
        yield session
        session.rollback()

    engine.dispose()


def make_dataset(session: Session):
    return create_dataset(
        session,
        original_filename="sales.csv",
        file_type="csv",
        file_size_bytes=512,
        row_count=10,
        column_count=3,
    )


def test_create_dataset(db_session):
    dataset = make_dataset(db_session)

    assert dataset.id is not None
    assert dataset.original_filename == "sales.csv"
    assert dataset.file_type == "csv"
    assert dataset.file_size_bytes == 512
    assert dataset.row_count == 10
    assert dataset.column_count == 3


def test_get_dataset_returns_existing_record(db_session):
    dataset = make_dataset(db_session)

    retrieved = get_dataset(db_session, dataset.id)

    assert retrieved is not None
    assert retrieved.id == dataset.id
    assert retrieved.original_filename == "sales.csv"


def test_get_dataset_returns_none_for_unknown_id(db_session):
    assert get_dataset(db_session, 999999) is None


def test_create_analysis_run_with_results(db_session):
    dataset = make_dataset(db_session)

    run = create_analysis_run(
        db_session,
        dataset_id=dataset.id,
        status="completed",
        profile={"row_count": 10, "column_count": 3},
        insights={"insights": []},
    )

    assert run.id is not None
    assert run.dataset_id == dataset.id
    assert run.status == "completed"
    assert run.profile_json["row_count"] == 10
    assert run.insights_json == {"insights": []}
    assert run.completed_at is not None


def test_list_analysis_runs_for_dataset(db_session):
    dataset = make_dataset(db_session)

    first = create_analysis_run(
        db_session,
        dataset_id=dataset.id,
        status="pending",
    )
    second = create_analysis_run(
        db_session,
        dataset_id=dataset.id,
        status="running",
    )

    runs = list_analysis_runs(db_session, dataset.id)

    assert len(runs) == 2
    assert {run.id for run in runs} == {first.id, second.id}


def test_rejects_invalid_file_type(db_session):
    with pytest.raises(ValueError, match="File type"):
        create_dataset(
            db_session,
            original_filename="sales.txt",
            file_type="txt",
            file_size_bytes=100,
        )


def test_rejects_analysis_for_missing_dataset(db_session):
    with pytest.raises(ValueError, match="does not exist"):
        create_analysis_run(
            db_session,
            dataset_id=999999,
        )
