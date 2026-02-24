# ===================== ВИТЯГ ДАНИХ З АПІ =====================

from typing import Any, Dict, Optional



def _extract_api_flags_from_clarity(clarity_data: Optional[Dict[str, Any]]) -> Dict[str, bool]:
    """
    Витягує ключові булеві прапорці з повного профілю Clarity.

    Очікувана структура (по твоїх скрінах):

        clarity_data = {
            "persons_search": {...},
            "person_info": {...},
            "risk_summary": {
                "ok": true,
                "person_hash": "...",

                "corruption": {...},
                "fg_debtor": {...},
                "executive_proceedings": {...},
                "wanted": {...},
                "deputy_helper": {...},
                "business_roles": {...},
                "work_places": {...},
                "declarations": {...},
                "tax_info": {...},
                "edr_info": ...,
                ...
            },
        }

    Повертає словник булевих прапорців:
        {
            "has_corruption": bool,
            "is_fg_debtor": bool,
            "has_exec_proceedings": bool,
            "has_active_exec_proceedings": bool,
            "is_wanted": bool,
            "is_wanted_active": bool,
            "is_deputy_helper": bool,
            "has_business_roles": bool,
            "has_declarations": bool,
            "has_tax_info": bool,
        }
    """

    # значення за замовчуванням
    flags: Dict[str, bool] = {
        "has_corruption": False,
        "is_fg_debtor": False,
        "has_exec_proceedings": False,
        "has_active_exec_proceedings": False,
        "is_wanted": False,
        "is_wanted_active": False,
        "is_deputy_helper": False,
        "has_business_roles": False,
        "has_declarations": False,
        "has_tax_info": False,
    }

    if not clarity_data or not isinstance(clarity_data, dict):
        return flags

    risk = clarity_data.get("risk_summary") or {}
    if not isinstance(risk, dict):
        return flags

    # ----- corruption -----
    corr = risk.get("corruption") or {}
    if isinstance(corr, dict):
        has_corruption = bool(
            corr.get("has_corruption") or (corr.get("found_count") or 0) > 0
        )
        flags["has_corruption"] = has_corruption

    # ----- fg_debtor -----
    fg = risk.get("fg_debtor") or {}
    if isinstance(fg, dict):
        flags["is_fg_debtor"] = bool(fg.get("is_debtor"))

    # ----- executive_proceedings -----
    exec_p = risk.get("executive_proceedings") or {}
    if isinstance(exec_p, dict):
        exec_total = exec_p.get("total") or 0
        exec_active = exec_p.get("active") or 0
        flags["has_exec_proceedings"] = exec_total > 0
        flags["has_active_exec_proceedings"] = exec_active > 0

    # ----- wanted -----
    wanted = risk.get("wanted") or {}
    if isinstance(wanted, dict):
        wanted_total = wanted.get("total") or 0
        wanted_active = wanted.get("active") or 0
        flags["is_wanted"] = wanted_total > 0
        flags["is_wanted_active"] = wanted_active > 0

    # ----- deputy_helper -----
    deputy_helper = risk.get("deputy_helper") or {}
    if isinstance(deputy_helper, dict):
        flags["is_deputy_helper"] = bool(deputy_helper.get("is_helper"))

    # ----- business_roles -----
    business_roles = risk.get("business_roles") or {}
    if isinstance(business_roles, dict):
        total_roles = business_roles.get("total_roles") or 0
        flags["has_business_roles"] = total_roles > 0

    # ----- declarations -----
    declarations = risk.get("declarations") or {}
    if isinstance(declarations, dict):
        decl_total = declarations.get("total") or 0
        # latest = declarations.get("latest") або список декларацій – можна юзати, якщо треба
        flags["has_declarations"] = decl_total > 0

    # ----- tax_info -----
    tax_info = risk.get("tax_info") or {}
    if isinstance(tax_info, dict):
        # мінімальна логіка: якщо статус 200 і є data → вважаємо, що податкові дані є
        status = tax_info.get("status_code")
        data_block = tax_info.get("data")
        flags["has_tax_info"] = (status == 200) and bool(data_block)

    return flags

from typing import Any, Dict, Optional


def _extract_api_flags_from_ycs(youscore_data: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    """
    Витягує прапорці з даних YouScore / YouControl (фіз. особа).

    Очікувана структура (по твоїх скрінах):

        youscore_data = {
            "full_name": "...",
            "rnokpp": "...",
            "ipn_check": {
                "raw": {...},
                "overview": {...}
            },
            "pib_check": {
                "raw": {
                    "nameUniqueness": {...},
                    "corruptedPersons": {...},
                    "fgvfoDebtors": {...},
                    "ssuLists": {...},
                    "courtCases": {...}
                },
                "overview": {
                    "full_name": "...",
                    "name_uniqueness": {...},
                    "blocks": {
                        "corruption_verdicts": { "found": bool, "count": int, ... },
                        "fgvfo_debtor":        { "found": bool, "count": int, ... },
                        "ssu_lists":           { "found": bool, "count": int, ... },
                        "court_cases":         { "found": bool, "count": int, ... },
                    }
                }
            }
        }

    Повертає уніфіковані прапорці:
      - has_fop                     — є ознаки, що суб'єкт = ФОП
      - is_beneficiary              — є ознаки, що є бенефіціаром (якщо додаси в дані)
      - has_criminal                — є судові справи / вироки
      - court_cases_count           — кількість судових справ
      - has_corruption_verdicts     — є корупційні вироки (з blocks.corruption_verdicts)
      - is_fgvo_debtor              — є борги перед ФГВФО (з blocks.fgvfo_debtor або raw.fgvfoDebtors)
      - is_in_ssu_lists             — є в санкційних / спец. списках СБУ (blocks.ssu_lists або raw.ssuLists)
    """

    flags: Dict[str, Any] = {
        "has_fop": False,
        "is_beneficiary": False,
        "has_criminal": False,
        "court_cases_count": 0,
        "has_corruption_verdicts": False,
        "is_fgvo_debtor": False,
        "is_in_ssu_lists": False,
    }

    if not youscore_data or not isinstance(youscore_data, dict):
        return flags

    # -------- 1. ipn_check / pib_check --------
    ipn_check = youscore_data.get("ipn_check") or youscore_data.get("ipn") or {}
    pib_check = youscore_data.get("pib_check") or youscore_data.get("pib") or {}

    ipn_overview = ipn_check.get("overview") or {}
    ipn_raw = ipn_check.get("raw") or {}

    pib_overview = pib_check.get("overview") or {}
    pib_raw = pib_check.get("raw") or {}

    # -------- 2. ФОП / бенефіціар --------
    subj_type = (
        ipn_overview.get("subject_type")
        or ipn_overview.get("type")
        or ipn_raw.get("subjectType")
        or ipn_raw.get("type")
        or ""
    )
    subj_type = str(subj_type).lower()

    if "фоп" in subj_type or "fop" in subj_type or "individual" in subj_type:
        flags["has_fop"] = True

    if ipn_overview.get("is_beneficiary") or ipn_overview.get("beneficiary"):
        flags["is_beneficiary"] = True

    # -------- 3. blocks.* з pib_overview --------
    blocks = pib_overview.get("blocks") or {}
    if not isinstance(blocks, dict):
        blocks = {}

    # 3.1 корупційні вироки
    corr_block = blocks.get("corruption_verdicts") or {}
    if isinstance(corr_block, dict):
        if corr_block.get("found") or (corr_block.get("count") or 0) > 0:
            flags["has_corruption_verdicts"] = True
            flags["has_criminal"] = True  # це теж по суті кримінал

    # 3.2 борги ФГВФО
    fgv_block = blocks.get("fgvfo_debtor") or {}
    if isinstance(fgv_block, dict):
        if fgv_block.get("found") or (fgv_block.get("count") or 0) > 0:
            flags["is_fgvo_debtor"] = True

    # 3.3 списки СБУ / санкції
    ssu_block = blocks.get("ssu_lists") or {}
    if isinstance(ssu_block, dict):
        if ssu_block.get("found") or (ssu_block.get("count") or 0) > 0:
            flags["is_in_ssu_lists"] = True

    # 3.4 судові справи
    court_block = blocks.get("court_cases") or {}
    cases_count = 0
    found_court_block = False

    if isinstance(court_block, dict):
        if isinstance(court_block.get("count"), int):
            cases_count = court_block["count"]
        else:
            possible_list = (
                court_block.get("cases")
                or court_block.get("list")
                or court_block.get("results")
                or []
            )
            if isinstance(possible_list, list):
                cases_count = len(possible_list)

        found_court_block = bool(court_block.get("found"))

    # -------- 4. raw courtCases (fallback) --------
    if cases_count == 0:
        court_raw = pib_raw.get("courtCases")
        if isinstance(court_raw, dict):
            lst = (
                court_raw.get("individualsCourtCasesToBeHeard")
                or court_raw.get("cases")
                or court_raw.get("list")
                or court_raw.get("results")
                or []
            )
            if isinstance(lst, list):
                cases_count = len(lst)
        elif isinstance(court_raw, list):
            cases_count = len(court_raw)

    flags["court_cases_count"] = cases_count
    if cases_count > 0 or found_court_block:
        flags["has_criminal"] = True

    # -------- 5. raw fgvfoDebtors / ssuLists (fallback) --------
    fgv_raw = (
        pib_raw.get("fgvfoDebtors")
        or pib_raw.get("fgfvoDebtors")  # на всяк випадок якщо десь помилково
        or {}
    )
    if isinstance(fgv_raw, dict):
        data = fgv_raw.get("data") or []
        if isinstance(data, list) and data:
            flags["is_fgvo_debtor"] = True

    ssu_raw = pib_raw.get("ssuLists") or pib_raw.get("ssu_lists") or {}
    if isinstance(ssu_raw, dict):
        traitors = ssu_raw.get("traitorsData") or []
        wanted = ssu_raw.get("wantedData") or []
        if (isinstance(traitors, list) and traitors) or (isinstance(wanted, list) and wanted):
            flags["is_in_ssu_lists"] = True

    # -------- 6. Fallback на старий "плоский" формат (якщо десь лишився) --------
    if any(k in youscore_data for k in ("fop", "has_fop", "is_fop")):
        flags["has_fop"] = bool(
            youscore_data.get("fop")
            or youscore_data.get("has_fop")
            or youscore_data.get("is_fop")
        )

    if any(k in youscore_data for k in ("is_beneficiary", "beneficiary")):
        flags["is_beneficiary"] = bool(
            youscore_data.get("is_beneficiary")
            or youscore_data.get("beneficiary")
        )

    if "court_cases" in youscore_data:
        raw = youscore_data.get("court_cases")
        if isinstance(raw, (list, tuple, set)):
            flags["court_cases_count"] = max(flags["court_cases_count"], len(raw))
        elif raw:
            flags["court_cases_count"] = max(flags["court_cases_count"], 1)

        if flags["court_cases_count"] > 0:
            flags["has_criminal"] = True

    return flags
