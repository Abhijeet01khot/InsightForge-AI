
from io import BytesIO

import pandas as pd
import pytest

from app.services.data_loader import (
    DatasetValidationError,
    MAX_FILE_SIZE,
    MAX_COLUMNS,
    MAX_ROWS,
    load_dataset,
)


def test_loads_valid_csv():
    content = b"Region,Revenue\nEast,100\nWest,200\n"

    df = load_dataset("sample.csv", content)

    assert list(df.columns) == ["Region", "Revenue"]
    assert len(df) == 2
    assert df["Revenue"].tolist() == [100, 200]


def test_loads_csv_with_utf8_bom():
    content = "\ufeffRegion,Revenue\nEast,100\n".encode("utf-8")

    df = load_dataset("sample.csv", content)

    assert df.columns[0] == "Region"
    assert df.iloc[0]["Region"] == "East"


def test_loads_valid_xlsx():
    buffer = BytesIO()

    pd.DataFrame({
        "Region": ["East", "West"],
        "Revenue": [100, 200],
    }).to_excel(buffer, index=False, engine="openpyxl")

    df = load_dataset("sample.xlsx", buffer.getvalue())

    assert list(df.columns) == ["Region", "Revenue"]
    assert df["Revenue"].tolist() == [100, 200]


def test_rejects_unsupported_extension():
    with pytest.raises(DatasetValidationError, match="CSV or XLSX"):
        load_dataset("sample.json", b'{"value": 1}')


def test_rejects_empty_file():
    with pytest.raises(DatasetValidationError, match="empty"):
        load_dataset("sample.csv", b"")


def test_rejects_file_over_size_limit():
    content = b"x" * (MAX_FILE_SIZE + 1)

    with pytest.raises(DatasetValidationError, match="10 MB"):
        load_dataset("sample.csv", content)


def test_rejects_invalid_csv():
    with pytest.raises(DatasetValidationError):
        load_dataset("sample.csv", b'\xff\xfe\xfa')


def test_rejects_invalid_excel():
    with pytest.raises(DatasetValidationError):
        load_dataset("sample.xlsx", b"not a valid Excel workbook")


def test_trims_column_names_and_fills_blank_names():
    content = b" Region ,   \nEast,100\n"

    df = load_dataset("sample.csv", content)

    assert list(df.columns) == ["Region", "column_2"]


def test_rejects_too_many_columns():
    columns = MAX_COLUMNS + 1
    header = ",".join(f"c{i}" for i in range(columns))
    content = (header + "\n").encode("utf-8")

    with pytest.raises(DatasetValidationError, match="column limit"):
        load_dataset("sample.csv", content)


def test_rejects_too_many_rows():
    content = (
        "value\n"
        + "1\n" * (MAX_ROWS + 1)
    ).encode("utf-8")

    with pytest.raises(DatasetValidationError, match="row limit"):
        load_dataset("sample.csv", content)


def test_duplicate_column_names_are_made_unique():
    content = b"Revenue,Revenue,Revenue_2\n100,200,300\n"

    df = load_dataset("duplicate_columns.csv", content)

    assert list(df.columns) == [
        "Revenue",
        "Revenue_2",
        "Revenue_2_2",
    ]

    assert df.iloc[0].tolist() == [100, 200, 300]
