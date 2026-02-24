# backend/services/risk/compare_risk_result.py

from typing import Dict, Any

RISK_ORDER: Dict[str, int] = {"low": 0, "medium": 1, "high": 2}

DECISION_ORDER: Dict[str, int] = {
    "recommended": 0,
    "need_more_data": 1,
    "not_recommended": 2,
}


def compare_risk_results(r1: Dict[str, Any], r2: Dict[str, Any]) -> Dict[str, Any]:
    """
    Порівнює два risk профілі.

    Підтримує різні ключі для бала:
      - final_score
      - score
    """

    lvl1 = (r1.get("risk_level") or "unknown").lower()
    lvl2 = (r2.get("risk_level") or "unknown").lower()

    s1 = int(r1.get("final_score") if r1.get("final_score") is not None else (r1.get("score") or 0))
    s2 = int(r2.get("final_score") if r2.get("final_score") is not None else (r2.get("score") or 0))

    d1 = (r1.get("auto_decision") or "need_more_data").strip()
    d2 = (r2.get("auto_decision") or "need_more_data").strip()

    o1 = RISK_ORDER.get(lvl1, 99)
    o2 = RISK_ORDER.get(lvl2, 99)

    profiles_equal = False

    # 1) За рівнем ризику
    if o1 < o2:
        better_index, worse_index = 1, 2
    elif o2 < o1:
        better_index, worse_index = 2, 1
    else:
        # 2) За авто-рішенням
        do1 = DECISION_ORDER.get(d1, 99)
        do2 = DECISION_ORDER.get(d2, 99)

        if do1 < do2:
            better_index, worse_index = 1, 2
        elif do2 < do1:
            better_index, worse_index = 2, 1
        else:
            # 3) За балом (чим більше, тим краще)
            if s1 > s2:
                better_index, worse_index = 1, 2
            elif s2 > s1:
                better_index, worse_index = 2, 1
            else:
                profiles_equal = True
                better_index, worse_index = 1, 2

    better = r1 if better_index == 1 else r2
    worse = r2 if better_index == 1 else r1

    score_diff = abs(s1 - s2)

    if profiles_equal:
        ua_lvl = {"low": "низький", "medium": "середній", "high": "високий"}.get(lvl1, lvl1)
        text = (
            f"Обидва профілі мають однаковий рівень ризику ({ua_lvl}) та однакові бали ({s1}). "
            f"Автоматичні рішення також збігаються."
        )
    else:
        text = (
            f"Кандидат {better_index} має кращий профіль ризику (risk_level={better.get('risk_level')}, "
            f"auto_decision={better.get('auto_decision')}, score={int(better.get('final_score') or better.get('score') or 0)})."
        )

    return {
        "better_index": better_index,
        "worse_index": worse_index,
        "better": better,
        "worse": worse,
        "score_diff": score_diff,
        "comparison_text": text,
        "profiles_equal": profiles_equal,
    }
