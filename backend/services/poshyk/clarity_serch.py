from typing import Any, Dict, Optional, TYPE_CHECKING

from backend.services.library.clarity_project import (
    build_risk_summary,
    search_clarity_by_pib,
    search_clarity_edr_info,
    search_clarity_tax_info,
    search_clarity_person_info,
    # search_clarity_passport,
)

if TYPE_CHECKING:
    from backend.model import CandidateSerch


def fetch_clarity_for_candidate(candidate: "CandidateSerch") -> Dict[str, Any]:
    full_name = candidate.fullName
    rnokpp = getattr(candidate, "rnokpp", None)

    # try:
    #     passport_number = candidate.passport.passportNumber
    # except Exception:
    #     passport_number = None

    persons_search: Optional[Dict[str, Any]] = None
    person_info: Optional[Dict[str, Any]] = None
    corruption_info: Dict[str, Any] = {"found": 0, "raw": []}
    chosen_hash: Optional[str] = None

    # 1) persons.search
    try:
        persons_search = search_clarity_by_pib(full_name, limit=10)
        persons_list = persons_search.get("list") or []
        if persons_list:
            chosen = persons_list[0]      # поки що беремо перший збіг
            chosen_hash = chosen.get("hash")
    except Exception as e:
        persons_search = {"error": str(e)}

    # 2) persons.info
    if chosen_hash:
        try:
            person_info = search_clarity_person_info(chosen_hash)
            info_data = person_info.get("data") or {}
            persons_map = info_data.get("list") or {}
            person_block = persons_map.get(chosen_hash) or {}
            corrupt_list = person_block.get("corrupt") or []
            corruption_info = {
                "found": len(corrupt_list),
                "raw": corrupt_list,
            }
        except Exception as e:
            person_info = {"error": str(e)}
    else:
        person_info = None

    # 3) tax.info
    tax_info: Optional[Dict[str, Any]] = None
    if rnokpp:
        try:
            tax_info = search_clarity_tax_info(rnokpp)
        except Exception as e:
            tax_info = {"status_code": None, "data": None, "error": str(e)}

    # # 4) passport.check
    # passport_check: Optional[Dict[str, Any]] = None
    # if passport_number:
    #     try:
    #         passport_check = search_clarity_passport(passport_number)
    #     except Exception as e:
    #         passport_check = {"status_code": None, "data": None, "error": str(e)}

    return {
        "persons_search": persons_search,
        "person_info": person_info,
        "tax_info": tax_info,
        # "passport_check": passport_check,
        "corruption_info": corruption_info,
        "person_hash": chosen_hash,
    }


def full_clarity_profile_for_candidate(
    candidate_search: "CandidateSerch",
    edrpou: Optional[str] = None,
    passport_number: Optional[str] = None,
) -> Dict[str, Any]:
    """
    FULL-профіль Clarity для кандидата (структурований JSON):

      1) persons.search по ПІБ із CandidateSerch.
      2) Беремо перший збіг (person_hash).
      3) persons.info → build_risk_summary.
      4) tax.info по rnokpp.
      5) (опціонально) edr.info по edrpou.
      6) (опціонально) passport.check по номеру паспорта.
    """

    full_name = candidate_search.fullName
    ipn = candidate_search.rnokpp

    # 1. Пошук по ПІБ
    search_res = search_clarity_by_pib(full_name, limit=20)
    persons_list = search_res.get("list") or []

    if not persons_list:
        tax_res = search_clarity_tax_info(ipn) if ipn else None
        return {
            "persons_search": search_res,
            "persons_count": 0,
            "person_hash": None,
            "person_name": None,
            "person_source": None,
            "person_info": None,
            "risk_summary": None,
            "tax_info": tax_res,
            "edr_info": None,
            "passport_check": None,
        }

    # 2. Беремо перший збіг
    main_person = persons_list[0]
    person_hash = main_person.get("hash")
    person_name = main_person.get("name")
    person_source = main_person.get("source")

    # 3. Детальна інформація по hash (persons.info)
    info_res = search_clarity_person_info(person_hash)
    info_data = info_res.get("data", {})

    # 3.1. Структурований ризик-профіль
    risk_summary = build_risk_summary(info_data, person_hash)

    # 4. Податкова інформація (tax.info)
    tax_res = search_clarity_tax_info(ipn) if ipn else None

    # 5. Інформація з ЄДР (edr.info)
    edr_res = None
    if edrpou:
        try:
            edr_res = search_clarity_edr_info(edrpou)
        except Exception as e:
            edr_res = {"error": str(e)}

    # # 6. Перевірка паспорта (passport.check) – якщо захочеш додати
    # passport_res = None
    # if passport_number:
    #     try:
    #         passport_res = search_clarity_passport(passport_number)
    #     except Exception as e:
    #         passport_res = {"status_code": None, "data": None, "error": str(e)}

    return {
        "persons_search": search_res,
        "persons_count": len(persons_list),
        "person_hash": person_hash,
        "person_name": person_name,
        "person_source": person_source,
        "person_info": info_res,
        "risk_summary": risk_summary,
        "tax_info": tax_res,
        "edr_info": edr_res,
        # "passport_check": passport_res,
    }


# Щоб не ламати старі імпорти, можна залишити обгортку:
def build_clarity_profile_for_candidate(
    candidate_search: "CandidateSerch",
    edrpou: Optional[str] = None,
    passport_number: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Стара назва, тепер просто обгортка над full_clarity_profile_for_candidate.
    """
    return full_clarity_profile_for_candidate(
        candidate_search=candidate_search,
        edrpou=edrpou,
        passport_number=passport_number,
    )
