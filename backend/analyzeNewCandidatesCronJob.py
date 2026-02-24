import logging

from bson import ObjectId

from backend.model import Candidate, CandidateSerch, CandidateStatus
from backend.services.database.db import mongo
from backend.services.tools.candidate_processing import analyze_and_store_candidate

logger = logging.getLogger(__name__)


def analyze_new_candidates_cron() -> None:
    """
    Шукає всі записи CandidateSerch зі статусом new та запускає їх аналіз.
    Після успішного створення CandidateFind статус переходить у pending.
    """
    cursor = mongo.candidates_search.find({"status": CandidateStatus.new.value})

    for doc in cursor:
        candidate_id = doc.get("candidate_id")
        if not candidate_id:
            logger.warning(
                "Candidate search entry %s has no candidate_id",
                doc.get("_id"),
            )
            continue

        try:
            cand_doc = mongo.candidates.find_one({"_id": ObjectId(candidate_id)})
            if not cand_doc:
                logger.warning(
                    "Candidate %s not found for search %s",
                    candidate_id,
                    doc.get("_id"),
                )
                continue

            candidate = Candidate(**cand_doc)
            candidate_search = CandidateSerch(**doc)
            if not candidate_search.candidate_id:
                candidate_search = candidate_search.model_copy(
                    update={"candidate_id": candidate_id},
                )

            saved = analyze_and_store_candidate(candidate, candidate_search)
            if not saved:
                logger.warning(
                    "CandidateFind not saved for candidate %s",
                    candidate_id,
                )
                continue

            mongo.candidates_search.update_one(
                {"_id": doc["_id"]},
                {"$set": {"status": CandidateStatus.pending.value}},
            )
        except Exception:
            logger.exception("Failed to analyze candidate %s", candidate_id)
