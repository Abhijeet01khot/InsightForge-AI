"""Initialize the hosted database before accepting requests."""

import os

import uvicorn

from create_tables import main as initialize_database


if __name__ == "__main__":
    initialize_database()
    uvicorn.run("app.main:app", host="0.0.0.0", port=int(os.getenv("PORT", "8000")))
