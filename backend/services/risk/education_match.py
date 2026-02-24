# backend/services/risk/education_match.py
from __future__ import annotations

from datetime import date, datetime
import re
from typing import Any, Dict, List, Optional, Set, Tuple


def _normalize(text: Optional[str]) -> str:
    return (text or "").strip().lower()


def _as_list(value: Any) -> List[str]:
    if value is None:
        return []
    if isinstance(value, str):
        return [value]
    if isinstance(value, (list, tuple, set)):
        out: List[str] = []
        for x in value:
            if x is None:
                continue
            out.append(str(x))
        return out
    return [str(value)]


def _parse_date(value: Any) -> Optional[date]:
    """Best-effort date parser for common inputs.

    Accepts:
      - datetime/date objects
      - ISO strings: YYYY-MM-DD
      - common EU format: DD.MM.YYYY
    """
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    s = str(value).strip()
    if not s:
        return None

    for fmt in ("%Y-%m-%d", "%d.%m.%Y", "%d/%m/%Y"):
        try:
            return datetime.strptime(s, fmt).date()
        except ValueError:
            continue
    return None


def _months_between(start: Optional[date], end: Optional[date]) -> int:
    if start is None or end is None:
        return 0
    if end < start:
        return 0
    return max(0, (end.year - start.year) * 12 + (end.month - start.month))


# ----------------------------
# Keyword dictionaries
# ----------------------------

POSITION_CATEGORIES: Dict[str, List[str]] = {
    "it": [
        "розробник", "developer", "software", "qa", "тестувальник",
        "frontend", "backend", "fullstack", "devops", "data",
        "інженер-програміст", "програміст", "it", "айті",
        "sysadmin", "system administrator", "support", "support engineer",
        "security", "кібер", "аналитик", "аналітик", "business analyst", "product manager", "project manager",
    ],
    "finance": [
        "фінансовий аналітик", "бухгалтер", "економіст", "фінансист",
        "financial", "accountant", "economist",
    ],
    "law": [
        "юрист", "legal", "адвокат", "lawyer", "юрисконсульт",
    ],
    "engineering": [
        "інженер", "engineer", "механік", "конструктор", "технолог",
        "електрик", "електромеханік",
    ],
    "hr": [
        "hr", "кадровик", "рекрутер", "рекрутерка", "human resources", "talent acquisition",
    ],
    "management": [
        "керівник", "менеджер", "head", "director", "директор", "lead",
    ],

    # --- Нові категорії ---

    # службові / державні посади
    "public_service": [
        "держслужбовець",
        "державний службовець",
        "посадова особа",
        "посадова особа місцевого самоврядування",
        "службовець",
        "чиновник",
        "civil servant",
        "public servant",
        "держслужба",
        "служба в органах влади",
        "секретар ради",
        "начальник відділу",
        "керівник структурного підрозділу",
    ],

    # правоохоронні посади
    "law_enforcement": [
        "правоохоронець",
        "правоохоронні органи",
        "поліцейський",
        "офіцер поліції",
        "патрульний",
        "слідчий",
        "детектив",
        "оперативник",
        "інспектор поліції",
        "керівник підрозділу поліції",
        "law enforcement officer",
        "police officer",
        "investigator",
        "detective",
    ],

    # антикорупційні / комплаєнс
    "anticorruption": [
        "антикорупційний уповноважений",
        "уповноважений з антикорупційної діяльності",
        "фахівець з антикорупційної діяльності",
        "спеціаліст з комплаєнсу",
        "комплаєнс-офіцер",
        "compliance officer",
        "anti-corruption officer",
        "детектив нaбу",
        "детектив набу",
        "прокурор сап",
        "антикорупційний експерт",
        "фахівець з запобігання корупції",
    ],
}

EDUCATION_CATEGORIES: Dict[str, List[str]] = {
    "it": [
        "комп'ютерні науки",
        "інженерія програмного забезпечення",
        "software engineering",
        "інформатика",
        "інформаційні технології",
        "computer science",
        "informatics",
        "кібербезпека",
        "cybersecurity",
    ],
    "finance": [
        "фінанси",
        "економіка",
        "облік і аудит",
        "фінанси і кредит",
        "finance",
        "economics",
        "accounting",
        "маркетинг",
    ],
    "law": [
        "право",
        "law",
        "юриспруденція",
        "правознавство",
    ],
    "engineering": [
        "інженерія",
        "машинобудування",
        "електротехніка",
        "автомобільний транспорт",
        "mechanical engineering",
        "electrical engineering",
        "civil engineering",
    ],
    "hr": [
        "психологія",
        "управління персоналом",
        "human resources",
    ],
    "management": [
        "менеджмент",
        "управління",
        "management",
        "адміністрування",
    ],

    # --- Нові категорії освіти ---

    # публічне управління / держслужба
    "public_service": [
        "публічне управління та адміністрування",
        "державне управління",
        "public administration",
        "public policy",
        "державна служба",
        "муніципальне управління",
        "local governance",
    ],

    # правоохоронна діяльність
    "law_enforcement": [
        "правоохоронна діяльність",
        "кримінальна юстиція",
        "criminal justice",
        "кримінологія",
        "оперативно-розшукова діяльність",
        "національна безпека",
        "правоохоронні органи",
    ],

    # антикорупційні / комплаєнс-спеціальності
    "anticorruption": [
        "антикорупційні студії",
        "антикорупційна політика",
        "управління ризиками та комплаєнс",
        "compliance",
        "risk management and compliance",
        "управління корупційними ризиками",
    ],
}

EXPERIENCE_ROLE_KEYWORDS: Dict[str, List[str]] = {
    "it": [
        "developer", "software", "qa", "test", "devops", "data", "analyst",
        "frontend", "backend", "fullstack", "sysadmin", "administrator",
        "support", "security", "engineer", "programmer", "програміст", "розробник", "тестувальник",
    ],
    "finance": ["accountant", "finance", "financial", "controller", "auditor", "бухгалтер", "фінанс"],
    "law": ["lawyer", "legal", "адвокат", "юрист"],
    "engineering": ["engineer", "інженер", "mechanic", "механік", "electric", "електрик"],
    "hr": ["recruit", "recruiter", "hr", "talent", "кадров", "рекрутер"],
    "management": ["manager", "lead", "head", "director", "керівник", "менеджер"],
}

EXPERIENCE_SKILL_KEYWORDS: Dict[str, Set[str]] = {
    "it": {
        "python", "java", "javascript", "typescript", "c#", "c++", "go", "php", "ruby",
        "sql", "postgres", "mysql", "mongodb",
        "docker", "kubernetes", "aws", "gcp", "azure",
        "git", "jira", "confluence", "linux",
        "react", "node", "django", "flask", "spring",
    }
}

EXPERIENCE_COMPANY_INDUSTRY_ALIASES: Dict[str, Set[str]] = {
    "it": {"it", "software", "saas", "technology", "tech"},
    "finance": {"finance", "banking", "insurance", "fintech"},
    "law": {"legal"},
    "engineering": {"engineering", "manufacturing", "industrial"},
    "hr": {"hr", "recruitment"},
    "management": {"management"},
}

RELATED_PAIRS: Set[Tuple[str, str]] = {
    ("finance", "management"),
    ("management", "finance"),
    ("hr", "management"),
    ("management", "hr"),
}


# ----------------------------
# Detection helpers
# ----------------------------

def detect_position_category(position: str) -> Optional[str]:
    pos = _normalize(position)
    if not pos:
        return None

    for cat, keywords in POSITION_CATEGORIES.items():
        for kw in keywords:
            if _normalize(kw) in pos:
                return cat
    return None


def detect_education_categories(educations: List[Dict[str, Any]]) -> List[str]:
    found: Set[str] = set()

    for edu in educations or []:
        spec_norm = _normalize(edu.get("specialty_name"))
        if not spec_norm:
            continue

        for cat, keywords in EDUCATION_CATEGORIES.items():
            for kw in keywords:
                if _normalize(kw) in spec_norm:
                    found.add(cat)

    return sorted(found)


def detect_experience_categories(experiences: List[Dict[str, Any]]) -> List[str]:
    found: Set[str] = set()

    for exp in experiences or []:
        role = _normalize(exp.get("role") or exp.get("position") or exp.get("title"))
        company_industry = _normalize(exp.get("company_industry"))
        skills = {_normalize(x) for x in _as_list(exp.get("skills"))}

        if company_industry:
            for cat, aliases in EXPERIENCE_COMPANY_INDUSTRY_ALIASES.items():
                if company_industry in aliases:
                    found.add(cat)

        if role:
            for cat, kws in EXPERIENCE_ROLE_KEYWORDS.items():
                for kw in kws:
                    if _normalize(kw) in role:
                        found.add(cat)

        if skills:
            for cat, skillset in EXPERIENCE_SKILL_KEYWORDS.items():
                if skills.intersection(skillset):
                    found.add(cat)

    return sorted(found)


def experiences_from_previous_work_text(previous_work: Optional[str]) -> List[Dict[str, Any]]:
    txt = (previous_work or "").strip()
    if not txt:
        return []

    txt_norm = _normalize(txt)

    skills_found: Set[str] = set()
    for _cat, skillset in EXPERIENCE_SKILL_KEYWORDS.items():
        for sk in skillset:
            if _normalize(sk) in txt_norm:
                skills_found.add(sk)

    inferred_industry = ""
    it_role_triggers = {_normalize(k) for k in EXPERIENCE_ROLE_KEYWORDS.get("it", [])}
    if any(tr in txt_norm for tr in it_role_triggers) or any(_normalize(s) in txt_norm for s in EXPERIENCE_SKILL_KEYWORDS.get("it", set())):
        inferred_industry = "it"

    years = re.findall(r"\b(19\d{2}|20\d{2})\b", txt_norm)
    months = None
    if len(years) >= 2:
        try:
            y0 = int(years[0])
            y1 = int(years[-1])
            if y1 >= y0:
                months = (y1 - y0) * 12
        except ValueError:
            months = None

    return [{
        "role": txt,
        "skills": sorted(skills_found),
        "company_industry": inferred_industry,
        "months": months,
    }]


def _experience_relevant_months(experiences: List[Dict[str, Any]], target_category: str) -> int:
    total_months = 0

    for exp in experiences or []:
        exp_cats = set(detect_experience_categories([exp]))
        if target_category not in exp_cats:
            continue

        months = exp.get("months")
        if months is not None:
            try:
                total_months += max(0, int(months))
                continue
            except (TypeError, ValueError):
                pass

        start = _parse_date(exp.get("start_date"))
        end = _parse_date(exp.get("end_date")) or date.today()
        total_months += _months_between(start, end)

    return total_months


# ----------------------------
# Public evaluation APIs
# ----------------------------

def evaluate_position_education_match(
    position: str,
    educations: List[Dict[str, Any]],
) -> Dict[str, Any]:
    """
    Backwards-compatible wrapper: education-only evaluation.
    Реально викликає evaluate_position_fit без досвіду.
    """
    res = evaluate_position_fit(
        position=position,
        educations=educations,
        experiences=None,
        previousWork=None,
    )

    # Повертаємо той самий контракт, що й раніше (без experience полів)
    return {
        "position_category": res.get("position_category"),
        "education_categories": res.get("education_categories", []),
        "status": res.get("status", "unknown"),
        "reason": res.get("reason", ""),
    }



def evaluate_position_fit(
    position: str,
    educations: List[Dict[str, Any]],
    experiences: Optional[List[Dict[str, Any]]] = None,
    previousWork: Optional[str] = None,
) -> Dict[str, Any]:
    pos_cat = detect_position_category(position)
    edu_cats = detect_education_categories(educations)

    # Fallback: якщо structured experiences не передали, пробуємо витягнути з previousWork (text)
    if not experiences and previousWork:
        experiences = experiences_from_previous_work_text(previousWork)
    experiences = experiences or []

    exp_cats = detect_experience_categories(experiences)

    if pos_cat is None:
        return {
            "position_category": None,
            "education_categories": edu_cats,
            "experience_categories": exp_cats,
            "relevant_experience_months": 0,
            "status": "unknown",
            "reason": "Не вдалося однозначно визначити категорію посади за назвою.",
        }

    rel_months = _experience_relevant_months(experiences, pos_cat)

    if pos_cat in edu_cats:
        return {
            "position_category": pos_cat,
            "education_categories": edu_cats,
            "experience_categories": exp_cats,
            "relevant_experience_months": rel_months,
            "status": "match",
            "reason": "Освіта кандидата відповідає профілю посади.",
        }

    if rel_months >= 24:
        return {
            "position_category": pos_cat,
            "education_categories": edu_cats,
            "experience_categories": exp_cats,
            "relevant_experience_months": rel_months,
            "status": "match_by_experience",
            "reason": (
                "Освіта не є профільною, але кандидат має сильний релевантний досвід "
                f"у сфері '{pos_cat}' (≈ {rel_months} міс)."
            ),
        }

    if rel_months >= 6:
        status = "match_by_experience" if pos_cat == "it" else "partial"
        return {
            "position_category": pos_cat,
            "education_categories": edu_cats,
            "experience_categories": exp_cats,
            "relevant_experience_months": rel_months,
            "status": status,
            "reason": (
                "Освіта не є профільною, але кандидат має релевантний досвід "
                f"у сфері '{pos_cat}' (≈ {rel_months} міс)."
            ),
        }

    if rel_months > 0:
        return {
            "position_category": pos_cat,
            "education_categories": edu_cats,
            "experience_categories": exp_cats,
            "relevant_experience_months": rel_months,
            "status": "partial",
            "reason": (
                "Освіта не є профільною, але є короткий релевантний досвід "
                f"у сфері '{pos_cat}' (≈ {rel_months} міс). Потрібна ручна оцінка."
            ),
        }

    if edu_cats and any((pos_cat, ec) in RELATED_PAIRS for ec in edu_cats):
        return {
            "position_category": pos_cat,
            "education_categories": edu_cats,
            "experience_categories": exp_cats,
            "relevant_experience_months": rel_months,
            "status": "partial",
            "reason": (
                "Освіта частково відповідає профілю посади (суміжна спеціальність). "
                "Рекомендована додаткова оцінка досвіду."
            ),
        }

    if not edu_cats:
        return {
            "position_category": pos_cat,
            "education_categories": [],
            "experience_categories": exp_cats,
            "relevant_experience_months": rel_months,
            "status": "mismatch",
            "reason": (
                "Для посади цієї категорії очікується профільна освіта або релевантний досвід, "
                "але в анкеті не вказано релевантної освіти та не знайдено релевантного досвіду."
            ),
        }

    return {
        "position_category": pos_cat,
        "education_categories": edu_cats,
        "experience_categories": exp_cats,
        "relevant_experience_months": rel_months,
        "status": "mismatch",
        "reason": "Освіта кандидата не відповідає профілю посади і релевантного досвіду не знайдено.",
    }
