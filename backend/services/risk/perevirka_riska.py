# backend/services/risk/perevirka_riska.py

from typing import Any, Dict, Optional, TYPE_CHECKING, List

if TYPE_CHECKING:
    from backend.model import Candidate

from backend.services.risk.analiz_api import (
    _extract_api_flags_from_clarity,
    _extract_api_flags_from_ycs,
)
from backend.services.risk.analiz_form import (
    analyze_fop_info,
    analyze_beneficiary_info,
    analyze_criminal_info,
    analyze_corruption_cases,
)
from backend.services.risk.scoring import compute_integrity_score
from backend.services.risk.education_match import evaluate_position_fit


_DECISION_BY_RISK = {
    "low": ("recommended", "Рекомендований"),
    "medium": ("need_more_data", "Потребує додаткового вивчення"),
    "high": ("not_recommended", "Не рекомендований"),
}


def _extract_candidate_experiences(candidate: "Candidate") -> Optional[List[Dict[str, Any]]]:
    """
    Повертає structured experiences у вигляді list[dict], якщо вони є в кандидата.
    Підтримує кілька можливих назв полів: experience, experiences, work_experience, workExperience.
    """
    for attr in ("experience", "experiences", "work_experience", "workExperience"):
        val = getattr(candidate, attr, None)
        if val:
            # якщо це не list, але ітерований тип, намагаємось привести до list
            if isinstance(val, list):
                return val  # type: ignore[return-value]
            try:
                return list(val)  # type: ignore[arg-type]
            except TypeError:
                # якщо зовсім не ітерується, ігноруємо
                continue
    return None


def _extract_candidate_previous_work_text(candidate: "Candidate") -> Optional[str]:
    """
    Повертає previous work текст, якщо він є.
    Підтримує кілька можливих назв: previousWork, previous_work, previousExperienceText.
    """
    for attr in ("previousWork", "previous_work", "previousExperienceText"):
        val = getattr(candidate, attr, None)
        if isinstance(val, str) and val.strip():
            return val.strip()
    return None


def calculate_risk(
    candidate: "Candidate",
    clarity_data: Optional[Dict[str, Any]],
    youscore_data: Optional[Dict[str, Any]],
) -> Dict[str, Any]:
    """
    Розрахунок інтегрального ризик-скору кандидата + логіка освіта/досвід vs посада.

    Формат return узгоджений з CandidateFind.from_sources():
        {
          "risk_level": "low|medium|high",
          "score": int,
          "auto_decision": "recommended|need_more_data|not_recommended",
          "decision_text": str,
          "reasons": list[str],
          "recommendations": list[str],
        }
    """

    # ---------- 1) Прапорці з API ----------
    api_flags_clarity = _extract_api_flags_from_clarity(clarity_data or {})
    api_flags_ycs = _extract_api_flags_from_ycs(youscore_data or {})

    api_has_fop = bool(api_flags_ycs.get("has_fop") or api_flags_clarity.get("has_fop"))
    api_is_beneficiary = bool(api_flags_ycs.get("is_beneficiary") or api_flags_clarity.get("is_beneficiary"))
    api_has_criminal = bool(api_flags_ycs.get("has_criminal") or api_flags_clarity.get("has_criminal"))
    api_has_corruption = bool(
        api_flags_ycs.get("has_corruption")
        or api_flags_clarity.get("has_corruption")
        or api_flags_clarity.get("has_corruption_verdicts")
    )

    is_fg_debtor = bool(
        api_flags_clarity.get("is_fg_debtor")
        or api_flags_clarity.get("is_fgvo_debtor")
        or api_flags_ycs.get("is_fg_debtor")
    )
    has_active_exec = bool(
        api_flags_clarity.get("has_active_exec_proceedings")
        or api_flags_ycs.get("has_active_exec_proceedings")
        or api_flags_clarity.get("has_exec_proceedings")
        or api_flags_ycs.get("has_exec_proceedings")
    )
    is_wanted_active = bool(api_flags_clarity.get("is_wanted_active") or api_flags_ycs.get("is_wanted_active"))

    # ---------- 2) Прапорці з форми (самозвіт) ----------
    form_fop = analyze_fop_info(getattr(candidate, "fopInfo", None))
    form_benef = analyze_beneficiary_info(getattr(candidate, "beneficiaryInfo", None))
    form_crim = analyze_criminal_info(getattr(candidate, "criminalInfo", None))

    # ВАЖЛИВО:
    # analyze_corruption_cases у твоєму файлі приймає 1 аргумент (рядок).
    # Тому беремо corruptionCases, а якщо його немає, то підхоплюємо antiCorruption.
    form_corr = analyze_corruption_cases(
        getattr(candidate, "corruptionCases", None) or getattr(candidate, "antiCorruption", None)
    )

    # ---------- 3) Базовий скоринг добропорядності ----------
    base = compute_integrity_score(
        form_fop=form_fop,
        api_fop=api_has_fop,
        form_benef=form_benef,
        api_benef=api_is_beneficiary,
        form_crim=form_crim,
        api_crim=api_has_criminal,
        form_corr=form_corr,
        api_corr=api_has_corruption,
        is_fg_debtor=is_fg_debtor,
        has_active_exec=has_active_exec,
        is_wanted_active=is_wanted_active,
    )

    score = int(base.get("score") or 0)
    reasons: List[str] = list(base.get("reasons") or [])

    # ---------- 4) Освіта + досвід vs посада ----------
    educations_payload: List[Dict[str, Any]] = []
    for e in getattr(candidate, "education", []) or []:
        educations_payload.append({"specialty_name": getattr(e, "specialty_name", None)})

    experiences_payload = _extract_candidate_experiences(candidate)
    previous_work_text = _extract_candidate_previous_work_text(candidate)

    fit_eval = evaluate_position_fit(
        position=getattr(candidate, "position", "") or "",
        educations=educations_payload,
        experiences=experiences_payload,
        previousWork=previous_work_text,
    )

    fit_status = (fit_eval.get("status") or "unknown").lower()
    fit_reason = fit_eval.get("reason") or ""
    rel_months = int(fit_eval.get("relevant_experience_months") or 0)

    if fit_reason:
        # Виводиться в анкеті як пояснення (reason)
        reasons.append(f"Освіта/досвід: {fit_reason}")

    # М’яка корекція бала під fit
    # match_by_experience не штрафуємо, бо це позитивний сигнал
    if fit_status == "mismatch":
        score = max(0, score - 20)
    elif fit_status == "partial":
        score = max(0, score - 5)

    # Якщо хочеш показувати місяці окремим рядком, розкоментуй:
    # if rel_months > 0:
    #     reasons.append(f"Релевантний досвід: ≈ {rel_months} міс.")

    # ---------- 5) Перерахунок risk_level після корекцій ----------
    if score >= 80:
        risk_level = "low"
    elif score >= 50:
        risk_level = "medium"
    else:
        risk_level = "high"

    # ---------- 6) Авто-рішення + рекомендації ----------
    auto_decision, decision_text_short = _DECISION_BY_RISK.get(risk_level, _DECISION_BY_RISK["medium"])
    decision_text = f"{decision_text_short}. Автоматичний аналіз: рівень ризику {risk_level}, бал {score}."

    recommendations: List[str] = []
    if risk_level == "low":
        recommendations.append("Можна рухатися далі по процесу найму згідно стандартної процедури.")
    elif risk_level == "medium":
        recommendations.append("Рекомендується ручна перевірка комплаєнсу та уточнення спірних пунктів анкети.")
    else:
        recommendations.append("Рекомендується відхилити або проводити найм лише за наявності вагомих підстав та додаткових перевірок.")

    if is_wanted_active:
        recommendations.append("Критичний сигнал: активний розшук. Ручний комплаєнс-скринінг обов’язковий.")

    return {
        "risk_level": risk_level,
        "score": score,
        "auto_decision": auto_decision,
        "decision_text": decision_text,
        "reasons": reasons,
        "recommendations": recommendations,
    }
