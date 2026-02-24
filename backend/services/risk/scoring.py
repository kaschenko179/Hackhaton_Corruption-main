from typing import Optional, Dict, Any

from typing import Optional, Dict, Any

from .comparison_analiz import (
    is_fop_mismatch,
    is_beneficiary_mismatch,
    is_criminal_mismatch,
    is_corruption_mismatch,
)

def compute_integrity_score(
    form_fop: Optional[bool],
    api_fop: Optional[bool],
    form_benef: Optional[bool],
    api_benef: Optional[bool],
    form_crim: Optional[bool],
    api_crim: Optional[bool],
    form_corr: Optional[bool],
    api_corr: Optional[bool],
    *,
    is_fg_debtor: bool = False,
    has_active_exec: bool = False,
    is_wanted_active: bool = False,
) -> Dict[str, Any]:
    """
    Рахує підсумковий бал "добропорядності" кандидата + пояснення.
    """
    score = 100
    reasons: list[str] = []

    # ---------- 1. FOP ----------
    if is_fop_mismatch(form_fop, api_fop):
        score -= 15
        reasons.append("Невідповідність по ФОП між формою та реєстрами.")

    # сам факт ФОП – невеликий мінус (або 0, якщо політика компанії дозволяє)
    if api_fop:
        score -= 5
        reasons.append("Кандидат значиться як ФОП за даними реєстрів – перевірити можливий конфлікт інтересів.")

    # ---------- 2. БЕНЕФІЦІАР ----------
    if is_beneficiary_mismatch(form_benef, api_benef):
        score -= 20
        reasons.append("Невідповідність по статусу бенефіціара між формою та реєстрами.")

    if api_benef:
        score -= 10
        reasons.append("Кандидат є бенефіціаром/КБВ – потребує додаткової комплаєнс-перевірки.")

    # ---------- 3. КРИМІНАЛ ----------
    if is_criminal_mismatch(form_crim, api_crim):
        score -= 40
        reasons.append("Невідповідність по кримінальних/судових справах між формою та реєстрами.")

    if api_crim:
        score -= 40
        reasons.append("За даними реєстрів виявлено кримінальні/судові справи, пов'язані з кандидатом.")

    # ---------- 4. КОРУПЦІЯ ----------
    if is_corruption_mismatch(form_corr, api_corr):
        score -= 50
        reasons.append("Невідповідність по корупційних інцидентах між формою та відкритими реєстрами.")

    if api_corr:
        score -= 50
        reasons.append("За даними реєстрів виявлено корупційні інциденти/вироки.")

    # ---------- 5. Додаткові ризики ----------

    if is_fg_debtor:
        score -= 15
        reasons.append("Кандидат є боржником ФГВФО (фонд гарантування вкладів).")

    if has_active_exec:
        score -= 20
        reasons.append("Є активні виконавчі провадження щодо кандидата.")

    if is_wanted_active:
        score -= 100
        reasons.append("Кандидат перебуває в активному розшуку – автоматичне відхилення.")

    # обмежуємо score в діапазоні [0, 100]
    score = max(0, min(100, score))

    # ---------- 6. Рівень ризику ----------
    if score >= 80:
        level = "low"      # низький ризик
    elif score >= 50:
        level = "medium"   # середній ризик
    else:
        level = "high"     # високий ризик

    return {
        "score": score,
        "risk_level": level,
        "reasons": reasons,
    }
