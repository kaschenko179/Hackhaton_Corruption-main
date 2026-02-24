# backend/services/poshyk/youscore_serch.py

from typing import Any, Dict
from backend.model import CandidateSerch

from backend.services.library.youscore_project import youscore_person_flow


def full_youscore_profile_for_candidate(candidate_search: CandidateSerch) -> Dict[str, Any]:
    """
    Формує повний профіль YouScore для кандидата у "clarity-style" форматі:
      - ipn_check: сирі дані + overview по ІПН
      - pib_check: сирі дані + overview по ПІБ
    Це можна напряму класти в CandidateFind.youscore.
    """

    full_name = candidate_search.fullName
    rnokpp = candidate_search.rnokpp

    # Викликаємо наш новий агрегуючий хелпер
    ys = youscore_person_flow(full_name=full_name, ipn=rnokpp)

    profile: Dict[str, Any] = {
        "full_name": full_name,
        "rnokpp": rnokpp,
        "ipn_check": ys.get("ipn"),  # { raw, overview }
        "pib_check": ys.get("pib"),  # { raw, overview }
    }

    return profile

