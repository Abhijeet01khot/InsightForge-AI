
from sqlalchemy import inspect

# Import models so SQLAlchemy registers their table definitions.
from app import models  # noqa: F401
from app.database import Base, engine


def main() -> None:
    Base.metadata.create_all(bind=engine)

    inspector = inspect(engine)
    table_names = sorted(inspector.get_table_names())

    print("Database tables:")
    for table_name in table_names:
        print(f"- {table_name}")

    expected_tables = set(Base.metadata.tables)
    missing_tables = expected_tables.difference(table_names)

    if missing_tables:
        raise RuntimeError(
            f"Table creation failed. Missing: {sorted(missing_tables)}"
        )

    print("Database tables created and verified successfully.")


if __name__ == "__main__":
    main()
