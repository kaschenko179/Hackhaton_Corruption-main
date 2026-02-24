
import logging
from contextlib import asynccontextmanager
from datetime import datetime

from apscheduler.schedulers.background import BackgroundScheduler
from fastapi import BackgroundTasks, Depends, FastAPI, HTTPException, Request
from fastapi.encoders import jsonable_encoder
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pydantic import ValidationError
from starlette.middleware.cors import CORSMiddleware
from bson import ObjectId

from backend.analyzeNewCandidatesCronJob import analyze_new_candidates_cron
from backend.model import Candidate, CandidateSerch, CandidateStatus
from backend.services.database.db import mongo
from backend.services.tools.parse_education import parse_education
from backend.services.tools.build_candidate import build_candidate_from
from backend.services.tools.candidate_repo import save_candidate
from backend.services.tools.candidate_processing import analyze_and_store_candidate
from backend.services.tools.report_builder import build_printable_findings
from backend.security import require_admin
from backend.services.risk.compare_two_candidate_finds import compare_two_candidate_finds
from backend.services.llm.ollama_summary import generate_candidate_summary

logger = logging.getLogger(__name__)
   


# -----------------------------
# Lifespan: старт / завершення
# -----------------------------
@asynccontextmanager
async def lifespan(app: FastAPI):
    mongo.connect()
    scheduler = BackgroundScheduler()
    scheduler.add_job(analyze_new_candidates_cron, "interval", seconds=5)
    scheduler.start()
    try:
        yield
    finally:
        scheduler.shutdown()
        mongo.close()


# Створення FastAPI-додатку з lifespan
app = FastAPI(lifespan=lifespan)

# Шаблони та статика
templates = Jinja2Templates(directory="templates")
app.mount("/static", StaticFiles(directory="static"), name="static")


def process_candidate_after_submit(
    candidate: Candidate,
    candidate_search: CandidateSerch,
    candidate_mongo_id: str,
) -> None:
    """
    Фонова обробка: викликає зовнішні сервіси та створює CandidateFind.
    """
    try:
        if not getattr(candidate_search, "candidate_id", None):
            candidate_search = candidate_search.model_copy(
                update={"candidate_id": candidate_mongo_id},
            )

        saved = analyze_and_store_candidate(candidate, candidate_search)
        if saved:
            mongo.candidates_search.update_one(
                {"candidate_id": candidate_search.candidate_id},
                {"$set": {"status": CandidateStatus.pending.value}},
            )
    except Exception:
        logger.exception(
            "[BACKGROUND] Помилка при створенні CandidateFind для %s",
            candidate_mongo_id,
        )

# -----------------------------
# Роут: форма кандидата
# -----------------------------
@app.get("/", response_class=HTMLResponse)
async def serve_form(request: Request):
    return templates.TemplateResponse(
        "form.html",
        {
            "request": request,
            "title": "Форма подання заявки",
        },
    )


# -----------------------------
# Роут: прийом форми кандидата
# -----------------------------
@app.post("/submit_data")
async def submit_data(
    request: Request,
    background_tasks: BackgroundTasks,   
):
    # 1. Читаємо form-data
    try:
        form = await request.form()
    except Exception as e:
        return JSONResponse(
            status_code=400,
            content={
                "status": "error",
                "message": f"Невірний формат тіла запиту (не form-data): {e}",
            },
        )

    # 2. Парсимо освіту + збираємо Pydantic-моделі
    try:
        education_list = parse_education(form)
        candidate: Candidate = build_candidate_from(form, education_list)
    except ValidationError as e:
        safe_details = jsonable_encoder(e.errors())
        return JSONResponse(
            status_code=400,
            content={
                "status": "error",
                "message": "Помилка валідації даних. Перевірте обовʼязкові поля та їх формат.",
                "details": safe_details,
            },
        )
    except Exception as e:
        return JSONResponse(
            status_code=400,
            content={
                "status": "error",
                "message": f"Не вдалося обробити дані форми: {e}",
            },
        )

    # 3. Збереження кандидата в БД (тільки це блокує користувача)
    try:
        candidate_mongo_id, candidate_search = save_candidate(candidate)
    except Exception as e:
        return JSONResponse(
            status_code=500,
            content={
                "status": "error",
                "message": f"Помилка бази даних при збереженні кандидата: {e}",
            },
        )

    # 4. Запускаємо ФОНОВУ обробку (Clarity + YouScore + CandidateFind)
    background_tasks.add_task(
        process_candidate_after_submit,
        candidate,
        candidate_search,
        candidate_mongo_id,
    )

    # 5. Одразу повертаємо відповідь користувачу
    return JSONResponse(
        status_code=200,
        content={
            "status": "success",
            "message": "Дані кандидата успішно відправлено. "
                       "Перевірка по реєстрах виконується у фоновому режимі.",
            "inserted_id": candidate_mongo_id,
        },
    )


@app.get("/admin", response_class=HTMLResponse)
async def admin_panel(request: Request, _: None = Depends(require_admin)):
    """
    Адмін-панель.
    Дані беремо з колекції candidates_find (повний snapshot + ризики + статус).
    """

    docs = list(mongo.candidates_find.find().sort("createdAt", -1))

    candidates = []
    for d in docs:
        # ObjectId → str
        d["_id"] = str(d["_id"])

        created_at = d.get("createdAt")
        if isinstance(created_at, datetime):
            d["createdAt"] = created_at.strftime("%Y-%m-%d %H:%M")

        candidates.append(d)

    return templates.TemplateResponse(
        "admin.html",
        {
            "request": request,
            "title": "Адмін-панель кандидатів",
            "candidates": candidates,
        },
    )

@app.post("/admin/candidate/{candidate_id}/mark_in_review")
async def mark_candidate_in_review(candidate_id: str, _: None = Depends(require_admin)):
    """
    Коли адміністратор натискає 'Розглянути' в admin.html,
    виставляємо статус кандидата 'in_review'.
    """
    try:
        oid = ObjectId(candidate_id)
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid candidate id")

    res = mongo.candidates_find.update_one(
        {"_id": oid},
        {"$set": {"status": "in_review"}}
    )

    if res.matched_count == 0:
        raise HTTPException(status_code=404, detail="Candidate not found")

    return JSONResponse(
        status_code=200,
        content={"status": "ok", "new_status": "in_review"}
    )


@app.post("/admin/candidate/{candidate_id}/ai_summary")
async def ai_summary(candidate_id: str, _: None = Depends(require_admin)):
    doc = None
    try:
        oid = ObjectId(candidate_id)
        doc = mongo.candidates_find.find_one({"_id": oid})
    except Exception:
        doc = mongo.candidates_find.find_one({"candidate_id": candidate_id})

    if not doc:
        raise HTTPException(status_code=404, detail="Кандидата не знайдено")

    try:
        summary = generate_candidate_summary(doc)
    except Exception as e:
        logger.exception("Помилка LLM-резюме для %s", candidate_id)
        raise HTTPException(status_code=502, detail=f"LLM-помилка: {e}")

    try:
        mongo.candidates_find.update_one(
            {"_id": doc["_id"]},
            {"$set": {"ai_summary": summary}},
        )
    except Exception:
        logger.exception("Не вдалося зберегти AI-резюме для %s", candidate_id)

    return JSONResponse(
        status_code=200,
        content={"status": "ok", "summary": summary},
    )



# -----------------------------
# Роут: профіль конкретного CandidateFind
# -----------------------------
@app.get("/admin/candidate/{find_id}", response_class=HTMLResponse)
async def candidate_profile(
    request: Request,
    find_id: str,
    _: None = Depends(require_admin),
):
    try:
        oid = ObjectId(find_id)
    except Exception:
        raise HTTPException(status_code=400, detail="Некоректний ID")

    doc = mongo.candidates_find.find_one({"_id": oid})
    if not doc:
        raise HTTPException(status_code=404, detail="Кандидата не знайдено")

    created_at = doc.get("createdAt")
    if isinstance(created_at, datetime):
        doc["createdAt"] = created_at.strftime("%Y-%m-%d %H:%M")

    report = build_printable_findings(doc)
    doc["risk_findings"] = report["rows"]
    if report["extra_comment"]:
        doc["notes"] = report["extra_comment"]
    doc["print_general_comment"] = report["general_comment"]

    return templates.TemplateResponse(
        "candidate_profile.html",
        {
            "request": request,
            "title": f"Профіль кандидата {doc.get('fullName')}",
            "c": doc,
        },
    )


@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    logger.exception("Unhandled error for %s %s", request.method, request.url)
    return JSONResponse(
        status_code=500,
        content={
            "status": "error",
            "message": "Внутрішня помилка сервера. Спробуйте пізніше.",
        },
    )

from pydantic import BaseModel

class CompareRequest(BaseModel):
    id1: str
    id2: str

    
@app.post("/api/candidates/compare")
async def compare_candidates(req: CompareRequest):
    cf_coll = mongo.db["candidates_find"]

    # шукаємо по candidate_id (те саме значення, яке ти кладеш у cid в шаблоні)
    cf1 = cf_coll.find_one({"candidate_id": req.id1})
    cf2 = cf_coll.find_one({"candidate_id": req.id2})

    if not cf1 or not cf2:
        raise HTTPException(status_code=404, detail="Кандидата не знайдено")

    # порівнюємо два документи
    result = compare_two_candidate_finds(cf1, cf2)

    # перетворюємо все, в т.ч. ObjectId → str
    encoded = jsonable_encoder(
        result,
        custom_encoder={ObjectId: str}
    )

    return JSONResponse(content=encoded, status_code=200)


# -----------------------------
# CORS
# -----------------------------
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # За бажанням потім заміниш на домен фронта
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
