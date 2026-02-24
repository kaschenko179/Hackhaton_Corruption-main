from typing import Any, Dict
from requests.exceptions import ReadTimeout, RequestException
from backend.model import CandidateSerch
from backend.services.poshyk.clarity_serch import full_clarity_profile_for_candidate

def get_clarity_data(candidate_search: CandidateSerch) -> Dict[str, Any]:
    try:
        return full_clarity_profile_for_candidate(candidate_search)
    except ReadTimeout:
        return {
            "error": "clarity_timeout",
            "message": "Clarity Project не відповів вчасно (ReadTimeout).",
        }
    except RequestException as e:
        return {
            "error": "clarity_request_error",
            "message": f"Помилка HTTP при зверненні до Clarity: {e}",
        }
    except Exception as e:
        return {
            "error": "clarity_internal_error",
            "message": f"Неочікувана помилка при обробці даних Clarity: {e}",
        }
