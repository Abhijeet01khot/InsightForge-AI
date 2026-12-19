
from io import BytesIO, StringIO
import csv
from zipfile import ZipFile

import pandas as pd


MAX_FILE_SIZE = 10 * 1024 * 1024  # 10 MB
ALLOWED_EXTENSIONS = {".csv", ".xlsx"}
MAX_ROWS = 100_000
MAX_COLUMNS = 200


class DatasetValidationError(ValueError):
    """Raised when an uploaded dataset is invalid."""


def _make_unique_column_names(names: list[str]) -> list[str]:
    """Normalize blank names and make every column name unique."""
    unique_names = []
    used_names = set()

    for i, name in enumerate(names):
        original_name = str(name).strip() or f"column_{i + 1}"
        candidate = original_name
        suffix_number = 2

        while candidate in used_names:
            candidate = f"{original_name}_{suffix_number}"
            suffix_number += 1

        unique_names.append(candidate)
        used_names.add(candidate)

    return unique_names


def load_dataset(filename: str, content: bytes) -> pd.DataFrame:
    suffix = (
        "." + filename.rsplit(".", 1)[-1].lower()
        if "." in filename
        else ""
    )

    if suffix not in ALLOWED_EXTENSIONS:
        raise DatasetValidationError("Upload a CSV or XLSX file.")

    if not content:
        raise DatasetValidationError("The uploaded file is empty.")

    if len(content) > MAX_FILE_SIZE:
        raise DatasetValidationError("The file exceeds the 10 MB limit.")

    try:
        if suffix == ".csv":
            csv_text = content.decode("utf-8-sig")
            csv_lines = csv_text.splitlines()

            # Find the first nonblank line, which contains the header.
            header_index = next(
                (
                    i for i, line in enumerate(csv_lines)
                    if line.strip()
                ),
                None,
            )

            if header_index is None:
                raise DatasetValidationError(
                    "The CSV contains no readable header row."
                )

            header_reader = csv.reader([csv_lines[header_index]])
            original_header = next(header_reader, None)

            if not original_header:
                raise DatasetValidationError(
                    "The CSV contains no readable header row."
                )

            unique_header = _make_unique_column_names(original_header)

            # Start parsing at the header, skipping only leading blank lines.
            csv_content = "\n".join(csv_lines[header_index:])

            df = pd.read_csv(
                StringIO(csv_content),
                names=unique_header,
                header=0,
                nrows=MAX_ROWS + 1,
            )

        else:
            with ZipFile(BytesIO(content)) as workbook:
                if sum(entry.file_size for entry in workbook.infolist()) > 128 * 1024 * 1024:
                    raise DatasetValidationError("The expanded workbook exceeds the 128 MB limit.")
            df = pd.read_excel(
                BytesIO(content),
                engine="openpyxl",
                nrows=MAX_ROWS + 1,
            )

    except DatasetValidationError:
        raise
    except (
        UnicodeDecodeError,
        pd.errors.ParserError,
        ValueError,
        OSError,
        StopIteration,
    ) as exc:
        raise DatasetValidationError(
            "The file could not be read. Check that it is a valid CSV or XLSX file."
        ) from exc
    except Exception as exc:
        raise DatasetValidationError(
            "The file could not be read as a valid dataset."
        ) from exc

    if df.empty and len(df.columns) == 0:
        raise DatasetValidationError(
            "The file does not contain a readable table."
        )

    if len(df) > MAX_ROWS:
        raise DatasetValidationError(
            f"The dataset exceeds the {MAX_ROWS:,}-row limit."
        )

    if len(df.columns) > MAX_COLUMNS:
        raise DatasetValidationError(
            f"The dataset exceeds the {MAX_COLUMNS}-column limit."
        )

    if len(df.columns) == 0:
        raise DatasetValidationError("The dataset has no columns.")

    # Normalize Excel headers and ensure unique names.
    df.columns = _make_unique_column_names(
        [str(column) for column in df.columns]
    )

    return df
