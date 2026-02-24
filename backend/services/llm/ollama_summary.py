import json
import re
import os
from typing import Any, Dict, Optional

import httpx


OLLAMA_BASE_URL = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434").rstrip("/")
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "llama3")
OLLAMA_TIMEOUT = float(os.getenv("OLLAMA_TIMEOUT", "180"))


def _build_prompt(candidate: Dict[str, Any]) -> str:
    clarity = (candidate.get("clarity_data") or {}).get("risk_summary")
    youscore = candidate.get("youscore_data") or candidate.get("youcontrol_data")

    payload = {
        "fullName": candidate.get("fullName"),
        "position": candidate.get("position"),
        "previousWork": candidate.get("previousWork"),
        "risk_level": candidate.get("risk_level"),
        "final_score": candidate.get("final_score"),
        "auto_decision_text": candidate.get("auto_decision_text"),
        "auto_reasons": candidate.get("auto_reasons"),
        "auto_recommendations": candidate.get("auto_recommendations"),
        "clarity_risk_summary": clarity,
        "youscore_data": youscore,
    }

    return (
    """C — Context (Контекст)
    Ти аналізуєш дані кандидата, отримані з анкети та API-відповідей
    (у форматі JSON), з метою формування професійного HR-аналітичного
    висновку для прийняття кадрових рішень.

    R — Role (Роль)
    Ти — професійний HR-аналітик з багаторічним досвідом у рекрутингу,
    комплаєнсі, оцінці ризиків та аналізі відкритих державних і OSINT-джерел.

    E — Expectations (Очікування)
    На основі наданих даних виконай комплексний аналіз кандидата, включаючи:
    професійний досвід та його релевантність посаді;
    відповідність освіти займаній або бажаній позиції;
    оцінку ризиків (репутаційних, юридичних, етичних);
    результати перевірок через відкриті державні джерела
    (наприклад, Clarity Project), якщо вони присутні у даних;
    кількісну оцінку кандидата (якщо вона надана) та її інтерпретацію.

    A — Audience (Аудиторія)
    Висновок має бути зрозумілим і читабельним для осіб віком від 18 до 60 років,
    без надмірної термінології, але з чіткою професійною аргументацією.

    T — Tone & Style (Тон і стиль)
    Тон — нейтральний, аналітичний, обґрунтований.
    Не використовуй емоційні оцінки, припущення без фактів
    або твердження, що не випливають із наданих даних.

    E — Execution & Output (Виконання та результат)
    Сформуй структурований аналітичний текст українською мовою.
    Заверши аналіз логічно обґрунтованим висновком щодо доцільності
    подальшого розгляду кандидата.
    Обсяг результату — не більше 500 слів.
    Формат — суцільний текст (без списків, маркерів і таблиць)."""
        "Дані (JSON):\n"
        f"{json.dumps(payload, ensure_ascii=False)}"
    )


def _clean_summary(text: str) -> str:
    text = re.sub(r"\*+", "", text)
    text = re.sub(r"\s+\n", "\n", text)
    return text.strip()


def generate_candidate_summary(candidate: Dict[str, Any]) -> str:
    prompt = _build_prompt(candidate)
    payload = {
        "model": OLLAMA_MODEL,
        "prompt": prompt,
        "stream": False,
        "options": {
            "temperature": 0.2,
            "top_p": 0.9,
        },
    }

    try:
        response = httpx.post(
            f"{OLLAMA_BASE_URL}/api/generate",
            json=payload,
            timeout=OLLAMA_TIMEOUT,
        )
        response.raise_for_status()
        data = response.json()
        text = data.get("response")
    except httpx.HTTPStatusError as exc:
        if exc.response is None or exc.response.status_code != 404:
            raise

        response = httpx.post(
            f"{OLLAMA_BASE_URL}/api/chat",
            json={
                "model": OLLAMA_MODEL,
                "messages": [{"role": "user", "content": prompt}],
                "stream": False,
                "options": payload["options"],
            },
            timeout=OLLAMA_TIMEOUT,
        )
        response.raise_for_status()
        data = response.json()
        text = (data.get("message") or {}).get("content")

    if not text:
        raise ValueError("Ollama повернула порожню відповідь.")

    return _clean_summary(text)
