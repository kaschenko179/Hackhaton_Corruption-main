from datetime import datetime, timezone
import logging
from typing import Any, Dict, Optional
from backend.model import Candidate, CandidateFind, CandidateSerch
from backend.services.database.db import mongo
from pymongo.errors import PyMongoError

logger = logging.getLogger(__name__)


# Зберігає кандидата в `candidates` + спрощену версію в `candidates_search`.
# Повертає кортеж: (рядковий _id кандидата, CandidateSerch).
def save_candidate(candidate: Candidate) -> tuple[str, CandidateSerch]:
    # 1. Перетворюємо Pydantic-модель Candidate на звичайний dict для MongoDB
    doc = candidate.model_dump()

    # 2. Вставляємо документ в колекцію `candidates`
    result = mongo.candidates.insert_one(doc)

    # 3. Отримуємо згенерований MongoDB _id і переводимо в str
    candidate_mongo_id = str(result.inserted_id)

    # 4. Створюємо спрощену модель CandidateSerch (тільки потрібні поля для пошуку)
    candidate_search = CandidateSerch.from_candidate(candidate, candidate_mongo_id)

    # 5. Перетворюємо CandidateSerch на dict
    candidate_search_doc = candidate_search.model_dump()

    # 6. Додаємо посилання на основного кандидата (Mongo _id у вигляді рядка)
    candidate_search_doc["candidate_id"] = candidate_mongo_id

    # 7. Зберігаємо спрощений документ у колекцію `candidates_search`
    mongo.candidates_search.insert_one(candidate_search_doc)

    # 8. Повертаємо id + CandidateSerch
    return candidate_mongo_id, candidate_search


from datetime import datetime, timezone
from typing import Any, Dict, Optional
from pymongo.errors import PyMongoError

def save_candidate_find(
    candidate: Candidate,
    clarity_data: Optional[Dict[str, Any]],
    youscore_data: Optional[Dict[str, Any]],
    osint_data: Optional[Dict[str, Any]],
    candidate_id: str,
) -> bool:
    """
    Створює та зберігає розширений запис CandidateFind з аналітикою:
    - базові дані кандидата,
    - дані з Clarity (clarity_data),
    - дані з YouScore (youscore_data).
    """
    try:
        # 1. Створюємо Pydantic-модель CandidateFind з різних джерел
        candidate_find = CandidateFind.from_sources(
            candidate=candidate,
            youscore_data=youscore_data or {},   # якщо None → порожній dict
            clarity_data=clarity_data or {},     # якщо None → порожній dict
            osint_data=osint_data or {},
            candidate_id=candidate_id,
        )

        # 2. Оновлюємо мітку часу (останнє оновлення запису)
        candidate_find.updatedAt = datetime.now(timezone.utc)

        # 3. Перетворюємо CandidateFind в dict для Mongo
        raw_doc: Dict[str, Any] = candidate_find.model_dump(by_alias=True)
        raw_doc.pop("_id", None)

        # createdAt ми зберігаємо тільки при першій вставці
        created_at = raw_doc.pop("createdAt", datetime.now(timezone.utc))

        # 4. Формуємо doc у потрібному порядку
        ordered_doc: Dict[str, Any] = {}

        # 4.1. Базові дані кандидата (як на «правильному» скріні)
        base_fields = [
            "fullName",
            "birthDate",
            "registeredAddress",
            "actualAddress",
            "phone",
            "email",
            "rnokpp",
            "position",
            "passport",
            "education",
        ]

        for key in base_fields:
            if key in raw_doc:
                ordered_doc[key] = raw_doc.pop(key)

        # 4.2. Відповіді/декларації кандидата
        form_fields = [
            "social",
            "fopInfo",
            "beneficiaryInfo",
            "antiCorruption",
            "corruptionCases",
            "criminalInfo",
            "references",
        ]

        for key in form_fields:
            if key in raw_doc:
                ordered_doc[key] = raw_doc.pop(key)

        # 4.3. Аналітика та дані з реєстрів
        analytics_fields = [
            "clarity_data",
            "youscore_data",
            "osint_data",
            "risk_level",
            "final_score",
            "auto_decision",
            "auto_decision_text",
            "auto_reasons",
            "auto_recommendations",
        ]

        for key in analytics_fields:
            if key in raw_doc:
                ordered_doc[key] = raw_doc.pop(key)

        # 4.4. Інші поля, що залишились (якщо є)
        for key, value in raw_doc.items():
            ordered_doc[key] = value

        # 4.5. Технічні поля – в самому кінці
        ordered_doc["updatedAt"] = candidate_find.updatedAt
        ordered_doc["candidate_id"] = candidate_id

        # 5. Зберігаємо документ у колекцію `candidates_find`
        mongo.candidates_find.update_one(
            {"candidate_id": candidate_id},
            {
                "$set": ordered_doc,
                "$setOnInsert": {"createdAt": created_at},
            },
            upsert=True,
        )
        return True

    except PyMongoError as e:
        logger.error("Помилка БД при збереженні CandidateFind: %s", e)

    except Exception as e:
        logger.exception("Непередбачена помилка при створенні CandidateFind: %s", e)

    return False
