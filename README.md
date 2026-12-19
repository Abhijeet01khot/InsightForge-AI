# InsightForge AI

Private, local analytics workspace for CSV and Excel files. An account can upload a dataset, inspect quality findings and revenue trends, generate charts and download a PDF from analysis history. A recovery code from Account settings allows a password reset.

## Run locally on Windows

Use Python 3.13, Node.js and a local MySQL database. Put the SQLAlchemy connection URL in the project-root `.env`. The application uses `DATABASE_URL`. The optional Gemini integration uses `GEMINI_API_KEY` and `AI_REQUESTS_PER_ACCOUNT_PER_DAY` (default 20 attempts per UTC day). Set the limit to zero for deterministic-only use. AI interpretation is opt-in for each upload.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
npm ci
.\.venv\Scripts\python.exe create_tables.py
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Open http://127.0.0.1:8000 and create an account. The included `sample.csv` has three transactions totaling 1,770. Laptop and West each account for 67.8% of this total in their respective groupings.

## Data handling

Uploaded files are processed in memory. Dataset metadata, profiling results, findings and optional AI selections are saved in MySQL. Select a saved dataset to download its reports or delete its saved analysis. Deleting a dataset removes its runs. Legacy datasets created before ownership tracking stay unassigned until their owner can be identified.

When AI is enabled, the server sends candidate findings to Gemini. These can include column and category names. The server validates the returned indices and displays the original computed statements. Provider errors, invalid selections and exhausted quotas leave the deterministic analysis available.

## Verification and packaging

Run `.\.venv\Scripts\python.exe -m pytest -q` for service and API tests including the local MySQL connection check. Run `.\.venv\Scripts\python.exe tests/browser_stage9.py` from the repository root for a headless Chrome workflow using synthetic transactions and a temporary database. The browser check uses Windows Chrome and local port 18761.

The Dockerfile packages FastAPI and the locally served chart library. Build with `docker build -t insightforge-local .` on a Docker-enabled host. Configure a reachable database, run the additive table initializer once, and bind the service to loopback for private use. The checked-in build contains no database credentials. The authentication throttle is per process. Use one application worker for this local configuration.

## Database backups

Use a MySQL login path configured for the database administrator. Store dumps in an access-controlled backup directory outside the repository. On Windows, use the MySQL client's result-file option to preserve the encoding.

```powershell
mysqldump --login-path=insightforge-backup --single-transaction --no-tablespaces --result-file=C:\Backups\insightforge.sql insightforge
```

Validate restoration using a separate database. A backup contains saved business findings and authentication records. Restore it only into a trusted environment, and clear login sessions in the restored database before serving traffic.
