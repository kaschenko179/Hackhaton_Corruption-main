from typing import Dict
from requests.exceptions import ReadTimeout, RequestException
from backend.model import CandidateSerch
from backend.services.poshyk.youscore_serch import (full_youscore_profile_for_candidate)


def get_youscore_data(candidate_search: CandidateSerch) -> Dict:
    """
    Безпечний виклик YouScore:
    - якщо все ок → повертаємо повний профіль (dict)
    - якщо таймаут / помилка → повертаємо dict з описом помилки,
      щоб не завалювати /submit_data.
    """
    try:
        return full_youscore_profile_for_candidate(candidate_search)

    except ReadTimeout:
        return {
            "error": "youscore_timeout",
            "message": "YouScore не відповів вчасно (ReadTimeout).",
        }

    except RequestException as e:
        return {
            "error": "youscore_request_error",
            "message": f"Помилка HTTP при зверненні до YouScore: {e}",
        }

    except Exception as e:
        return {
            "error": "youscore_internal_error",
            "message": f"Неочікувана помилка при обробці даних YouScore: {e}",
        }
