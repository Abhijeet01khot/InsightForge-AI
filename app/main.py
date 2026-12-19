
import logging
import secrets
import os
from collections import OrderedDict
from time import monotonic
from datetime import timezone
from datetime import datetime
from pathlib import Path

from dotenv import load_dotenv
from fastapi import Depends, FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse, RedirectResponse, Response
from jinja2 import Environment
from sqlalchemy import delete, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool
from fastapi.templating import Jinja2Templates

from app.database import SessionLocal
from app.models import Account, AccountRecovery, AnalysisRun, DailyAIUsage, Dataset, DatasetOwner, LoginSession
from app.services.accounts import authenticated_account, hash_password, matches_password, open_session, require_owner, token_digest
from app.services.data_loader import (
    DatasetValidationError,
    MAX_FILE_SIZE,
    load_dataset,
)
from app.services.profiler import profile_dataset
from app.services.report_service import render_report
from app.services.chart_service import build_chart_data
from app.services.insights_service import generate_insights
from app.services.gemini_service import generate_insights_interpretation


load_dotenv()

logger = logging.getLogger(__name__)

BASE_DIR = Path(__file__).resolve().parent

app = FastAPI(
    title="InsightForge AI",
    version="0.1.0",
)

app.mount(
    "/static",
    StaticFiles(directory=BASE_DIR / "static"),
    name="static",
)

templates = Jinja2Templates(directory=BASE_DIR / "templates")
auth_attempts = OrderedDict()


@app.get("/assets/plotly.min.js", include_in_schema=False)
def plotly_bundle():
    return FileResponse(BASE_DIR.parent / "node_modules/plotly.js-cartesian-dist-min/plotly-cartesian.min.js",
                        media_type="application/javascript")


def current_account(request: Request):
    with SessionLocal() as session:
        return authenticated_account(session, request)


@app.middleware("http")
async def protect_workspace(request: Request, call_next):
    origin = request.headers.get("origin")
    if request.method == "POST" and origin and origin != str(request.base_url).rstrip("/"):
        return Response(status_code=403)
    if request.method == "POST" and request.url.path.startswith(("/account/", "/account-recovery/")):
        now = monotonic()
        while auth_attempts and next(iter(auth_attempts.values()))[0] <= now:
            auth_attempts.popitem(last=False)
        address = request.client.host if request.client else "local"
        expires, attempts = auth_attempts.get(address, (now + 60, 0))
        if attempts >= 15 or (address not in auth_attempts and len(auth_attempts) >= 10000):
            return Response("Too many account requests. Try again in one minute.", status_code=429,
                            headers={"Retry-After": "60"})
        auth_attempts[address] = expires, attempts + 1
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "same-origin"
    if not request.url.path.startswith("/static/"):
        response.headers["Cache-Control"] = "no-store"
    return response


@app.post("/account/{action}")
def account_action(action: str, request: Request, username: str = Form(..., min_length=3, max_length=80),
                   password: str = Form(..., min_length=12, max_length=128)):
    name = username.strip().casefold()
    if len(name) < 3 or len(name) > 80 or action not in {"register", "login"}:
        raise HTTPException(400, "Invalid account request.")
    with SessionLocal.begin() as session:
        if action == "register":
            account = Account(username=name, password_hash=hash_password(password))
            session.add(account)
            try:
                session.flush()
            except IntegrityError:
                raise HTTPException(409, "Choose another username.")
        else:
            account = session.scalar(select(Account).where(Account.username == name))
            if account is None or not matches_password(password, account.password_hash):
                raise HTTPException(401, "Invalid username or password.")
        token = open_session(session, account.id)
    response = RedirectResponse("/", status_code=303)
    response.set_cookie("insightforge_session", token, httponly=True, samesite="strict",
                        secure=request.url.scheme == "https", max_age=43200)
    return response


@app.post("/logout")
def logout(request: Request):
    with SessionLocal.begin() as session:
        login = session.get(LoginSession, token_digest(request.cookies.get("insightforge_session", "")))
        if login:
            session.delete(login)
    response = RedirectResponse("/", status_code=303)
    response.delete_cookie("insightforge_session")
    return response


@app.post("/account-recovery/code")
def issue_recovery_code(request: Request, password: str = Form(..., max_length=128)):
    with SessionLocal.begin() as session:
        account = session.get(Account, authenticated_account(session, request))
        if not matches_password(password, account.password_hash):
            raise HTTPException(403, "Password verification failed.")
        code = secrets.token_urlsafe(32)
        session.merge(AccountRecovery(account_id=account.id, code_hash=token_digest(code)))
    return templates.TemplateResponse(request=request, name="recovery.html", context={"code": code})


@app.post("/account-recovery/reset")
def reset_password(username: str = Form(..., max_length=80), code: str = Form(..., max_length=128),
                   password: str = Form(..., min_length=12, max_length=128)):
    with SessionLocal.begin() as session:
        account = session.scalar(select(Account).where(Account.username == username.strip().casefold()))
        if account is None or session.execute(delete(AccountRecovery).where(
            AccountRecovery.account_id == account.id, AccountRecovery.code_hash == token_digest(code)
        )).rowcount != 1:
            raise HTTPException(403, "Invalid account or recovery code.")
        account.password_hash = hash_password(password)
        session.execute(delete(LoginSession).where(LoginSession.account_id == account.id))
    response = RedirectResponse("/", status_code=303)
    response.delete_cookie("insightforge_session")
    return response


@app.post("/datasets/{dataset_id}/delete")
def delete_owned_dataset(dataset_id: int, account_id: int = Depends(current_account)):
    with SessionLocal.begin() as session:
        require_owner(session, dataset_id, account_id)
        session.execute(delete(AnalysisRun).where(AnalysisRun.dataset_id == dataset_id))
        session.execute(delete(DatasetOwner).where(DatasetOwner.dataset_id == dataset_id))
        session.execute(delete(Dataset).where(Dataset.id == dataset_id))
    return RedirectResponse("/", status_code=303)


@app.get("/health")
async def health_check():
    return {"status": "ok", "application": "InsightForge AI"}


@app.get("/api")
async def api_root():
    return {"message": "InsightForge AI API is running"}


@app.get("/")
async def dashboard(request: Request):
    try:
        account_id = current_account(request)
    except HTTPException:
        return templates.TemplateResponse(request=request, name="account.html", context={})
    with SessionLocal() as session:
        recent = session.execute(select(Dataset.id, Dataset.original_filename)
            .join(DatasetOwner).where(DatasetOwner.account_id == account_id)
            .order_by(Dataset.id.desc()).limit(100)).all()
    return templates.TemplateResponse(
        request=request,
        name="dashboard.html",
        context={"recent": recent},
    )


async def read_and_load_dataset(file: UploadFile):
    """Read and validate an uploaded dataset with a size limit."""
    filename = file.filename or ""

    try:
        content = await file.read(MAX_FILE_SIZE + 1)

        if len(content) > MAX_FILE_SIZE:
            raise HTTPException(
                status_code=413,
                detail="The file exceeds the 10 MB limit.",
            )

        df = load_dataset(filename, content)
        return Path(filename).name, df, len(content)

    except DatasetValidationError as exc:
        raise HTTPException(
            status_code=400,
            detail=str(exc),
        ) from exc

    finally:
        await file.close()


def _get_latest_analysis_run(
    session: Session,
    dataset_id: int,
) -> AnalysisRun:
    """Get the latest run belonging to a dataset."""
    statement = (
        select(AnalysisRun)
        .where(AnalysisRun.dataset_id == dataset_id)
        .order_by(AnalysisRun.id.desc())
        .limit(1)
    )

    run = session.scalars(statement).first()

    if run is None:
        raise HTTPException(
            status_code=404,
            detail="No analysis run exists for this dataset.",
        )

    return run


@app.post("/api/upload")
async def upload_dataset(file: UploadFile = File(...), account_id: int = Depends(current_account)):
    filename, df, file_size = await read_and_load_dataset(file)

    try:
        with SessionLocal.begin() as session:
            dataset = Dataset(
                original_filename=filename,
                file_type=Path(filename).suffix.lower().lstrip("."),
                file_size_bytes=file_size,
                row_count=int(len(df)),
                column_count=int(len(df.columns)),
            )

            session.add(dataset)
            session.flush()

            session.add(DatasetOwner(dataset_id=dataset.id, account_id=account_id))
            run = AnalysisRun(
                dataset_id=dataset.id,
                status="pending",
            )

            session.add(run)
            session.flush()

            dataset_id = dataset.id
            analysis_run_id = run.id

    except SQLAlchemyError as exc:
        raise HTTPException(
            status_code=500,
            detail="The dataset could not be saved.",
        ) from exc

    return {
        "dataset_id": dataset_id,
        "analysis_run_id": analysis_run_id,
        "filename": filename,
        "rows": int(len(df)),
        "columns": int(len(df.columns)),
        "column_names": [str(column) for column in df.columns],
        "preview": df.head(10).fillna("").astype(str).to_dict(
            orient="records"
        ),
    }


@app.post("/api/profile")
async def profile_uploaded_dataset(
    account_id: int = Depends(current_account),
    file: UploadFile = File(...),
    dataset_id: int | None = Form(None),
):
    filename, df, _ = await read_and_load_dataset(file)

    try:
        profile = profile_dataset(df)

    except ValueError as exc:
        raise HTTPException(
            status_code=400,
            detail=str(exc),
        ) from exc

    if dataset_id is not None:
        try:
            with SessionLocal.begin() as session:
                dataset = session.get(Dataset, dataset_id)
                require_owner(session, dataset_id, account_id)

                if dataset is None:
                    raise HTTPException(
                        status_code=404,
                        detail="Dataset not found.",
                    )

                run = _get_latest_analysis_run(session, dataset_id)
                run.profile_json = profile

                if run.insights_json is not None:
                    run.status = "completed"
                    run.completed_at = datetime.now()
                else:
                    run.status = "running"

        except SQLAlchemyError as exc:
            raise HTTPException(
                status_code=500,
                detail="The profile results could not be saved.",
            ) from exc

    return {
        "filename": filename,
        "profile": profile,
    }


@app.post("/api/charts")
async def create_chart(
    account_id: int = Depends(current_account),
    file: UploadFile = File(...),
    chart_type: str = Form(...),
    x_column: str | None = Form(None),
    y_column: str | None = Form(None),
):
    """Return chart data calculated from the uploaded dataset."""
    filename, df, _ = await read_and_load_dataset(file)

    try:
        chart = build_chart_data(
            df=df,
            chart_type=chart_type,
            x_column=x_column,
            y_column=y_column,
        )

    except ValueError as exc:
        raise HTTPException(
            status_code=400,
            detail=str(exc),
        ) from exc

    return {
        "filename": filename,
        "chart": chart,
    }


@app.post("/api/insights")
async def analyze_dataset_insights(
    account_id: int = Depends(current_account),
    file: UploadFile = File(...),
    dataset_id: int | None = Form(None),
    include_ai: bool = Form(False),
):
    """Generate deterministic insights and an optional AI interpretation."""
    if dataset_id is not None:
        with SessionLocal() as session:
            require_owner(session, dataset_id, account_id)
    filename, df, _ = await read_and_load_dataset(file)

    # Step 1: Generate verified deterministic findings.
    try:
        insights = generate_insights(df)

    except ValueError as exc:
        raise HTTPException(
            status_code=400,
            detail=str(exc),
        ) from exc

    # Step 2: Ask Gemini to explain the verified findings.
    # Gemini failure must not prevent deterministic analysis.
    ai_interpretation = None
    validation_status = "unavailable"

    if include_ai:
        if reserve_ai_request(account_id):
            try:
                ai_interpretation = await run_in_threadpool(generate_insights_interpretation, insights)
                validation_status = "verified"
            except ValueError:
                validation_status = "rejected"
            except Exception:
                logger.warning("AI interpretation unavailable.")
        else:
            validation_status = "quota_reached"
    else:
        validation_status = "disabled"

    # Step 3: Save deterministic findings to the database.
    if dataset_id is not None:
        try:
            with SessionLocal.begin() as session:
                dataset = session.get(Dataset, dataset_id)

                if dataset is None:
                    raise HTTPException(
                        status_code=404,
                        detail="Dataset not found.",
                    )

                run = _get_latest_analysis_run(session, dataset_id)
                run.insights_json = {**insights, "ai_interpretation": ai_interpretation,
                                     "validation_status": validation_status}

                if run.profile_json is not None:
                    run.status = "completed"
                    run.completed_at = datetime.now()
                else:
                    run.status = "running"

        except SQLAlchemyError as exc:
            raise HTTPException(
                status_code=500,
                detail="The insights could not be saved.",
            ) from exc

    # Step 4: Return both deterministic findings and AI interpretation.
    return {
        "filename": filename,
        "analysis": insights,
        "ai_interpretation": ai_interpretation,
        "validation_status": validation_status,
    }


def reserve_ai_request(account_id):
    day = datetime.now(timezone.utc).date()
    with SessionLocal.begin() as session:
        session.execute(select(Account.id).where(Account.id == account_id).with_for_update()).one()
        usage = session.get(DailyAIUsage, (account_id, day))
        limit = int(os.environ.get("AI_REQUESTS_PER_ACCOUNT_PER_DAY", "20"))
        if (usage.requests if usage else 0) >= limit:
            return False
        if usage:
            usage.requests += 1
        else:
            session.add(DailyAIUsage(account_id=account_id, day=day, requests=1))
    return True


@app.get("/api/datasets/{dataset_id}/runs/{run_id}/report.pdf")
def download_report(dataset_id: int, run_id: int, account_id: int = Depends(current_account)):
    with SessionLocal() as session:
        require_owner(session, dataset_id, account_id)
        run = session.get(AnalysisRun, run_id)
        if run is None or run.dataset_id != dataset_id or run.insights_json is None:
            raise HTTPException(status_code=404, detail="Analysis report unavailable.")
        content = render_report(run.dataset.original_filename, run.id, run.insights_json)
    return Response(content, media_type="application/pdf", headers={
        "Content-Disposition": f'attachment; filename="insightforge-run-{run_id}.pdf"',
        "Cache-Control": "no-store",
    })


@app.get("/api/datasets/{dataset_id}/history")
async def get_dataset_history(dataset_id: int, account_id: int = Depends(current_account)):
    """Return saved analysis runs for a dataset."""
    try:
        with SessionLocal() as session:
            require_owner(session, dataset_id, account_id)
            dataset = session.get(Dataset, dataset_id)

            if dataset is None:
                raise HTTPException(
                    status_code=404,
                    detail="Dataset not found.",
                )

            statement = (
                select(AnalysisRun)
                .where(AnalysisRun.dataset_id == dataset_id)
                .order_by(AnalysisRun.id.desc())
            )

            runs = session.scalars(statement).all()

            return {
                "dataset_id": dataset_id,
                "filename": dataset.original_filename,
                "analysis_runs": [
                    {
                        "id": run.id,
                        "status": run.status,
                        "profile": run.profile_json,
                        "insights": run.insights_json,
                        "created_at": (
                            run.created_at.isoformat()
                            if run.created_at else None
                        ),
                        "completed_at": (
                            run.completed_at.isoformat()
                            if run.completed_at else None
                        ),
                    }
                    for run in runs
                ],
            }

    except SQLAlchemyError as exc:
        raise HTTPException(
            status_code=500,
            detail="Analysis history could not be retrieved.",
        ) from exc
