import logging
from typing import Any, Dict, Tuple

from backend.model import Candidate, CandidateSerch
from backend.services.call.call_clarity import get_clarity_data
from backend.services.call.call_youscore import get_youscore_data
from backend.services.osint.social_verify import verify_social_links
from backend.services.tools.candidate_repo import save_candidate_find

logger = logging.getLogger(__name__)


def _safe_fetch(
    fetcher,
    candidate_search: CandidateSerch,
    label: str,
) -> Dict[str, Any]:
    try:
        return fetcher(candidate_search)
    except Exception as exc:
        logger.exception("%s fetch failed for candidate %s", label, candidate_search.candidate_id)
        return {
            "error": f"{label.lower()}_internal_error",
            "message": f"Неочікувана помилка при обробці даних {label}: {exc}",
        }


def fetch_external_profiles(candidate_search: CandidateSerch) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    clarity_data = _safe_fetch(get_clarity_data, candidate_search, "Clarity")
    youscore_data = _safe_fetch(get_youscore_data, candidate_search, "YouScore")
    return clarity_data, youscore_data


def analyze_and_store_candidate(candidate: Candidate, candidate_search: CandidateSerch) -> bool:
    """
    Завантажує дані з Clarity/YouScore та створює CandidateFind.
    Повертає True, якщо запис успішно збережено.
    """
    clarity_data, youscore_data = fetch_external_profiles(candidate_search)
    osint_data = verify_social_links(candidate.social or "")
    saved = save_candidate_find(
        candidate=candidate,
        clarity_data=clarity_data,
        youscore_data=youscore_data,
        osint_data=osint_data,
        candidate_id=candidate_search.candidate_id,
    )

    if not saved:
        logger.warning(
            "CandidateFind не збережено для кандидата %s",
            candidate_search.candidate_id,
        )

    return saved
