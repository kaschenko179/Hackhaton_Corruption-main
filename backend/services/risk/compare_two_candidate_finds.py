# backend/services/risk/compare_two_candidate_finds.py

from typing import Dict, Any

from .compare_risk_result import compare_risk_results


def _extract_risk(cf: Dict[str, Any]) -> Dict[str, Any]:
    """
    Витягує risk-профіль з CandidateFind у будь-якому з форматів:
      - cf["risk_result"]
      - cf["auto_risk"]
      - top-level поля CandidateFind (risk_level, final_score, auto_decision...)
    """

    risk = cf.get("risk_result") or cf.get("auto_risk")
    if isinstance(risk, dict) and risk:
        # Нормалізуємо ключі під compare_risk_results
        return {
            "risk_level": risk.get("risk_level") or cf.get("risk_level"),
            "final_score": risk.get("final_score") if risk.get("final_score") is not None else risk.get("score"),
            "auto_decision": risk.get("auto_decision"),
            "auto_decision_text": risk.get("auto_decision_text") or risk.get("decision_text"),
            "auto_reasons": risk.get("auto_reasons") or risk.get("reasons") or [],
            "auto_recommendations": risk.get("auto_recommendations") or risk.get("recommendations") or [],
        }

    # fallback: беремо з top-level
    return {
        "risk_level": cf.get("risk_level"),
        "final_score": cf.get("final_score") if cf.get("final_score") is not None else cf.get("score"),
        "auto_decision": cf.get("auto_decision"),
        "auto_decision_text": cf.get("auto_decision_text") or cf.get("decision_text"),
        "auto_reasons": cf.get("auto_reasons") or cf.get("reasons") or [],
        "auto_recommendations": cf.get("auto_recommendations") or cf.get("recommendations") or [],
    }


def compare_two_candidate_finds(cf1: Dict[str, Any], cf2: Dict[str, Any]) -> Dict[str, Any]:
    """
    Повертає узгоджений результат порівняння двох кандидатів.
    """

    r1 = _extract_risk(cf1)
    r2 = _extract_risk(cf2)

    cmp_res = compare_risk_results(r1, r2)

    better_index = cmp_res["better_index"]
    worse_index = cmp_res["worse_index"]
    profiles_equal = bool(cmp_res["profiles_equal"])

    better_cf = cf1 if better_index == 1 else cf2
    worse_cf = cf2 if better_index == 1 else cf1

    better_name = (
        better_cf.get("fullName")
        or better_cf.get("full_name")
        or ""
    )
    worse_name = (
        worse_cf.get("fullName")
        or worse_cf.get("full_name")
        or ""
    )

    better_id = str(better_cf.get("candidate_id") or better_cf.get("_id") or "")
    worse_id = str(worse_cf.get("candidate_id") or worse_cf.get("_id") or "")

    dec1 = (r1.get("auto_decision") or "need_more_data").strip()
    dec2 = (r2.get("auto_decision") or "need_more_data").strip()

    both_not_recommended = dec1 == "not_recommended" and dec2 == "not_recommended"
    both_recommended = dec1 == "recommended" and dec2 == "recommended"

    if profiles_equal:
        if both_not_recommended:
            text = f"Обидва кандидати ({better_name} та {worse_name}) мають неприйнятний профіль ризику. Рекомендується відхилення."
        elif both_recommended:
            text = f"Обидва кандидати ({better_name} та {worse_name}) мають прийнятний профіль ризику. Вирішальними будуть інші критерії (інтерв’ю, техскрин, тощо)."
        else:
            text = f"Профілі ризику кандидатів ({better_name} та {worse_name}) практично однакові. Рекомендується додаткова перевірка або рішення за іншими критеріями."
    else:
        text = cmp_res["comparison_text"]

    return {
        "better_candidate_id": better_id,
        "worse_candidate_id": worse_id,
        "better_candidate": better_cf,
        "worse_candidate": worse_cf,
        "comparison_text": text,
        "better_risk": cmp_res["better"],
        "worse_risk": cmp_res["worse"],
        "profiles_equal": profiles_equal,
        "both_not_recommended": both_not_recommended,
        "both_recommended": both_recommended,
    }
