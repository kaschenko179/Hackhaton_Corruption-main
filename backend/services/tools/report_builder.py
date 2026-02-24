from __future__ import annotations

from typing import Any, Dict, List, Optional

from backend.services.risk.analiz_api import (
    _extract_api_flags_from_clarity,
    _extract_api_flags_from_ycs,
)
from backend.services.risk.analiz_form import (
    analyze_beneficiary_info,
    analyze_corruption_cases,
    analyze_criminal_info,
    analyze_fop_info,
    _parse_yes_no,
)
from backend.services.risk.comparison_analiz import (
    flag_beneficiary_attention,
    flag_corruption_attention,
    flag_criminal_attention,
    flag_fop_attention,
    is_beneficiary_mismatch,
    is_corruption_mismatch,
    is_criminal_mismatch,
    is_fop_mismatch,
)


def _answer_is_positive(value: Optional[str]) -> bool:
    if value is None:
        return False
    parsed = _parse_yes_no(value)
    if parsed is None:
        cleaned = value.strip().lower()
        return bool(cleaned and cleaned not in ("нема", "немає", "none", "null", "ні", "no"))
    return bool(parsed)


def _clarity_persons_count(data: Dict[str, Any]) -> int:
    if not isinstance(data, dict):
        return 0
    count = data.get("persons_count")
    if isinstance(count, int):
        return count
    persons = (data.get("persons_search") or {}).get("list") or []
    if isinstance(persons, list):
        return len(persons)
    return 0


def _join(parts: List[str]) -> Optional[str]:
    text = " ".join(part for part in parts if part).strip()
    return text or None


def _pick_dict(source: Dict[str, Any], *keys: str) -> Dict[str, Any]:
    for key in keys:
        value = source.get(key)
        if isinstance(value, dict) and value:
            return value
    return {}


def _normalize_reasons(raw: Any) -> List[str]:
    if raw is None:
        return []
    if isinstance(raw, str):
        cleaned = raw.strip()
        return [cleaned] if cleaned else []
    if isinstance(raw, (list, tuple, set)):
        normalized: List[str] = []
        for item in raw:
            if not item:
                continue
            text = item.strip() if isinstance(item, str) else str(item)
            if text:
                normalized.append(text)
        return normalized
    text = str(raw).strip()
    return [text] if text else []


def build_printable_findings(doc: Dict[str, Any]) -> Dict[str, Any]:
    clarity_data = _pick_dict(doc, "clarity_data", "clarityProfile", "clarity")
    youscore_data = _pick_dict(doc, "youscore_data", "youcontrol_data", "youcontrol")
    auto_reasons = _normalize_reasons(doc.get("auto_reasons") or doc.get("autoReasons"))

    clarity_flags = _extract_api_flags_from_clarity(clarity_data)
    ycs_flags = _extract_api_flags_from_ycs(youscore_data)

    form_fop = analyze_fop_info(doc.get("fopInfo"))
    form_benef = analyze_beneficiary_info(doc.get("beneficiaryInfo"))
    form_crim = analyze_criminal_info(doc.get("criminalInfo"))
    form_corr = analyze_corruption_cases(doc.get("corruptionCases"))

    api_fop = bool(ycs_flags.get("has_fop"))
    api_benef = bool(ycs_flags.get("is_beneficiary"))
    api_crim = bool(ycs_flags.get("has_criminal"))
    api_corr = bool(
        clarity_flags.get("has_corruption")
        or ycs_flags.get("has_corruption_verdicts")
    )

    findings: Dict[int, Dict[str, Any]] = {}

    # 1. Кримінальні/судові справи
    row1_comments: List[str] = []
    if api_crim:
        count = ycs_flags.get("court_cases_count") or 0
        msg = "YouScore: зафіксовано судові/кримінальні справи."
        if count:
            msg += f" Кількість: {count}."
        row1_comments.append(msg)
    if form_crim:
        row1_comments.append("Кандидат вказав наявність кримінальних проваджень у анкеті.")
    if is_criminal_mismatch(form_crim, api_crim):
        row1_comments.append("Невідповідність між анкетними даними та реєстрами щодо кримінальних справ.")
    findings[1] = {
        "detected": flag_criminal_attention(form_crim, api_crim),
        "comment": _join(row1_comments),
    }

    # 2. Обмеження/заборони
    row2_comments: List[str] = []
    if clarity_flags.get("has_active_exec_proceedings"):
        row2_comments.append("Clarity: є активні виконавчі провадження.")
    elif clarity_flags.get("has_exec_proceedings"):
        row2_comments.append("Clarity: зафіксовані виконавчі провадження.")
    if clarity_flags.get("is_fg_debtor") or ycs_flags.get("is_fgvo_debtor"):
        row2_comments.append("Ознаки боргу перед ФГВФО (вимагає перевірки).")
    if clarity_flags.get("is_wanted_active"):
        row2_comments.append("Clarity: особа перебуває в активному розшуку.")
    elif clarity_flags.get("is_wanted"):
        row2_comments.append("Clarity: особа значиться у базі розшуку.")
    findings[2] = {
        "detected": bool(row2_comments),
        "comment": _join(row2_comments),
    }

    # 3. Корупційні інциденти
    row3_comments: List[str] = []
    if clarity_flags.get("has_corruption"):
        row3_comments.append("Clarity: знайдено корупційні інциденти/збіги.")
    if ycs_flags.get("has_corruption_verdicts"):
        row3_comments.append("YouScore: знайдено вироки/справи, пов'язані з корупцією.")
    if form_corr:
        row3_comments.append("Кандидат повідомив про корупційні правопорушення у анкеті.")
    if is_corruption_mismatch(form_corr, api_corr):
        row3_comments.append("Невідповідність між анкетними даними та реєстрами щодо корупційних інцидентів.")
    findings[3] = {
        "detected": flag_corruption_attention(form_corr, api_corr),
        "comment": _join(row3_comments),
    }

    # 4. Репутаційні фактори
    row4_comments: List[str] = []
    persons_count = _clarity_persons_count(clarity_data)
    if persons_count:
        row4_comments.append(f"Clarity: знайдено {persons_count} збіг(ів) по ПІБ у відкритих реєстрах/ЗМІ.")
    if ycs_flags.get("is_in_ssu_lists"):
        row4_comments.append("YouScore: згадування у спец. списках (СБУ/санкції).")
    findings[4] = {
        "detected": bool(row4_comments),
        "comment": _join(row4_comments),
    }

    # 5. Потенційний конфлікт інтересів (ФОП / бенефіціар)
    row5_comments: List[str] = []
    if api_fop:
        row5_comments.append("YouScore: кандидат зареєстрований як ФОП.")
    if form_fop:
        row5_comments.append("В анкеті кандидат зазначив наявність ФОП.")
    if is_fop_mismatch(form_fop, api_fop):
        row5_comments.append("Невідповідність між формою та реєстрами щодо ФОП.")

    if api_benef:
        row5_comments.append("YouScore: наявні зв'язки як бенефіціара/КБВ.")
    if form_benef:
        row5_comments.append("В анкеті кандидат повідомив про статус бенефіціара.")
    if is_beneficiary_mismatch(form_benef, api_benef):
        row5_comments.append("Невідповідність між формою та реєстрами щодо бенефіціарства.")

    findings[5] = {
        "detected": flag_fop_attention(form_fop, api_fop) or flag_beneficiary_attention(form_benef, api_benef),
        "comment": _join(row5_comments),
    }

    # 6. Посади, визначені антикорупційним законом / декларування
    row6_comments: List[str] = []
    if clarity_flags.get("has_declarations"):
        row6_comments.append("Clarity: виявлено декларації суб'єкта декларування.")
    if clarity_flags.get("is_deputy_helper"):
        row6_comments.append("Clarity: кандидат зазначений як помічник депутата.")

    anti_state = _answer_is_positive(doc.get("antiCorruption"))
    if anti_state:
        row6_comments.append(doc.get("antiCorruption"))

    findings[6] = {
        "detected": bool(row6_comments),
        "comment": _join(row6_comments),
    }

    # 7. Самозвіт про проблемні обставини
    row7_comments: List[str] = []
    corr_text = doc.get("corruptionCases")
    crim_text = doc.get("criminalInfo")
    if corr_text:
        row7_comments.append(f"Анкета (корупція): {corr_text}")
    if crim_text:
        row7_comments.append(f"Анкета (кримінал): {crim_text}")
    findings[7] = {
        "detected": bool(_answer_is_positive(corr_text) or _answer_is_positive(crim_text)),
        "comment": _join(row7_comments),
    }

    # 8. Інші фактори (авторекомендації)
    auto_decision_text = doc.get("auto_decision_text") or doc.get("autoDecisionText")
    findings[8] = {
        "detected": bool(auto_reasons),
        "comment": _join(auto_reasons) or auto_decision_text,
    }

    extra_comment = "\n".join(auto_reasons) if auto_reasons else auto_decision_text
    return {
        "rows": findings,
        "extra_comment": extra_comment,
        "general_comment": _join(auto_reasons) or auto_decision_text,
    }
