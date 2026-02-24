from enum import Enum
import re
from typing import Any, Dict, List, Optional
from datetime import date, datetime, timezone
from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_serializer, field_validator
from pydantic import ValidationInfo

from backend.services.risk.perevirka_riska import calculate_risk



# ---------------------------------------------------------
#  PASSPORT DATA
# ---------------------------------------------------------

class PassportData(BaseModel):
    docType: str
    passportSeries: Optional[str] = None
    passportNumber: Optional[str] = None

    @field_validator("docType")
    def validate_doc_type(cls, v):
        if v not in ("book", "idcard"):
            raise ValueError("Тип документа повинен бути 'book' або 'idcard'")
        return v

    @field_validator("passportSeries")
    def validate_series(cls, v, info: ValidationInfo):
        doc_type = info.data.get("docType")
        if v == "":
            v = None

        if doc_type == "book":
            if not v:
                raise ValueError("Серія обов'язкова для паспорта-книжечки")
            if not re.fullmatch(r"[A-Za-zА-Яа-яІіЇїЄє]{2}", v):
                raise ValueError("Серія повинна містити 2 літери")
        return v

    @field_validator("passportNumber")
    def validate_number(cls, v, info: ValidationInfo):
        doc_type = info.data.get("docType")
        if v == "":
            v = None

        if doc_type == "book":
            if not re.fullmatch(r"\d{6}", v or ""):
                raise ValueError("Для паспорта-книжечки номер має бути 6 цифр")

        if doc_type == "idcard":
            if not re.fullmatch(r"\d{9}", v or ""):
                raise ValueError("Номер ID-картки має бути 9 цифр")

        return v


# ---------------------------------------------------------
#  EDUCATION
# ---------------------------------------------------------

class Education(BaseModel):
    series: str
    number: str
    date_issued: date
    specialty_code: str
    specialty_name: Optional[str] = None

    # серія
    @field_validator("series")
    def validate_series(cls, v):
        pattern = r"^([A-Za-zА-Яа-яІіЇїЄє]\d{2}|\d{2})$"
        if not re.fullmatch(pattern, v):
            raise ValueError(
                "Серія має бути: 1 літера + 2 цифри (A12) або 2 цифри (12)"
            )
        return v

    @field_validator("number")
    def validate_number(cls, v):
        if not re.fullmatch(r"\d{6}", v):
            raise ValueError("Номер повинен містити 6 цифр")
        return v

    @field_validator("specialty_code")
    def validate_spec_code(cls, v):
        if not re.fullmatch(r"\d\.\d{6}", v):
            raise ValueError("Код має формат X.YYYYYY (наприклад 6.020204)")
        return v

    @field_serializer("date_issued")
    def serialize_date(self, v: date) -> datetime:
        return datetime.combine(v, datetime.min.time(), tzinfo=timezone.utc)


# ---------------------------------------------------------
#  CANDIDATE FULL FORM
# ---------------------------------------------------------

class Candidate(BaseModel):
    fullName: str

    birthDate: date
    registeredAddress: str
    actualAddress: str

    phone: str
    email: EmailStr
    rnokpp: str

    previousWork:str

    position: str  # посада кандидата

    passport: PassportData
    education: List[Education]

    social: Optional[str] = None

    fopInfo: str
    beneficiaryInfo: str
    antiCorruption: str
    corruptionCases: str
    criminalInfo: str
    references: str

    createdAt: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

    @field_validator(
        "fullName",
        "registeredAddress",
        "actualAddress",
        "position",
        "fopInfo",
        "beneficiaryInfo",
        "antiCorruption",
        "corruptionCases",
        "criminalInfo",
        "references",
        mode="before",
    )
    def not_empty_text(cls, v: Optional[str]):
        if v is None:
            raise ValueError("Поле обов'язкове")
        if isinstance(v, str):
            v = v.strip()
        if not v:
            raise ValueError("Поле не може бути порожнім")
        return v

    @field_validator("social", mode="before")
    def normalize_optional_text(cls, v: Optional[str]):
        if v is None:
            return None
        if isinstance(v, str):
            v = v.strip()
        return v or None

    @field_validator("phone", mode="before")
    def normalize_phone(cls, v: Optional[str]):
        if v is None:
            raise ValueError("Телефон обов'язковий")
        phone = str(v).strip()
        if not phone:
            raise ValueError("Телефон обов'язковий")
        digits = re.sub(r"\D", "", phone)
        if len(digits) < 9 or len(digits) > 15:
            raise ValueError("Невірний формат телефону")
        if phone.startswith("+"):
            return f"+{digits}"
        return digits

    @field_validator("rnokpp", mode="before")
    def normalize_rnokpp(cls, v: Optional[str]):
        if v is None:
            raise ValueError("РНОКПП обов'язковий")
        digits = re.sub(r"\D", "", str(v))
        if len(digits) != 10:
            raise ValueError("РНОКПП повинен містити 10 цифр")
        return digits

    @field_validator("education")
    def require_education(cls, v: List[Education]):
        if not v:
            raise ValueError("Потрібно вказати принаймні одну освіту")
        return v

    @field_validator("birthDate")
    def validate_birth(cls, v):
        if v > date.today():
            raise ValueError("Дата народження не може бути в майбутньому")
        return v

    @field_serializer("birthDate")
    def serialize_birth(self, v: date) -> datetime:
        return datetime.combine(v, datetime.min.time(), tzinfo=timezone.utc)


# ---------------------------------------------------------
#  CLASS CANDIDATE STATUS
# ---------------------------------------------------------
 
class CandidateStatus(str, Enum):
    new = "new"             # новий запит
    in_review = "in_review" # хтось відкрив і дивиться
    pending = "pending"     # проаналізували, очікує рішення
    approved = "approved"   # прийнято
    denied = "denied"       # відхилено


# ---------------------------------------------------------
#  MINIMAL VIEW FOR SEARCH
# ---------------------------------------------------------

class CandidateSerch(BaseModel):
    fullName: str
    rnokpp: str
    candidate_id: str = Field(
        ...,
        description="ID документа кандидата у колекції candidates",
    )
    status: CandidateStatus = Field(
        default=CandidateStatus.new,
        description="Поточний статус опрацювання кандидатів у черзі",
    )

    @classmethod
    def from_candidate(cls, candidate: "Candidate", candidate_id: str):
        return cls(
            fullName=candidate.fullName,
            rnokpp=candidate.rnokpp,
            candidate_id=candidate_id,
        )

# ---------------------------------------------------------
#  FULL FIND MODEL FOR CHECKING BY AUTHORIZED PERSON
# ---------------------------------------------------------

class CandidateFind(BaseModel):
    model_config = ConfigDict(
        validate_by_name=True,
        use_enum_values=True,
    )

    # ---------------- Базова інформація ----------------
    fullName: str
    birthDate: date
    registeredAddress: str
    actualAddress: str

    phone: str
    email: EmailStr
    rnokpp: str
    position: str

    passport: PassportData
    education: List[Education]

    social: Optional[str] = None

    fopInfo: str
    beneficiaryInfo: str
    antiCorruption: str
    corruptionCases: str
    criminalInfo: str
    references: str

    # ---------------- API дані ----------------
    clarity_data: Optional[Dict[str, Any]] = None
    youscore_data: Optional[Dict[str, Any]] = None  # поле під YouScore
    osint_data: Optional[Dict[str, Any]] = None

    # ---------------- Автоматичний аналіз ----------------
    risk_level: Optional[str] = None
    final_score: Optional[float] = None

    auto_decision: Optional[str] = None
    auto_decision_text: Optional[str] = None
    auto_reasons: List[str] = Field(default_factory=list)
    auto_recommendations: List[str] = Field(default_factory=list)

    # ---------------- Службові поля ----------------
    status: CandidateStatus = Field(
        default=CandidateStatus.pending,
        description="Статус опрацювання кандидата",
    )
    candidate_id: Optional[str] = None

    createdAt: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updatedAt: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

    @field_serializer("birthDate")
    def serialize_birth(self, v: date) -> datetime:
        return datetime.combine(v, datetime.min.time(), tzinfo=timezone.utc)

    # ---------------- Фабрика з джерел ----------------
    @classmethod
    def from_sources(
        cls,
        candidate: "Candidate",                    
        clarity_data: Optional[Dict[str, Any]] = None,
        youscore_data: Optional[Dict[str, Any]] = None,
        osint_data: Optional[Dict[str, Any]] = None,
        candidate_id: Optional[str] = None,
    ):
        """
        Створює CandidateFind на основі:
        - анкети кандидата (Candidate),
        - даних Clarity,
        - даних YouScore.
        НІЧОГО не тягне з API самостійно.
        """

        # Головна магія скорингу
        risk = calculate_risk(candidate, clarity_data, youscore_data)

        risk_level = risk.get("risk_level")
        final_score = risk.get("final_score", risk.get("score"))
        auto_decision = risk.get("auto_decision")
        auto_decision_text = risk.get("auto_decision_text") or risk.get("decision_text")
        auto_reasons = risk.get("auto_reasons") or risk.get("reasons") or []
        auto_recommendations = risk.get("auto_recommendations") or risk.get("recommendations") or []

        return cls(
            fullName=candidate.fullName,
            birthDate=candidate.birthDate,
            registeredAddress=candidate.registeredAddress,
            actualAddress=candidate.actualAddress,
            phone=candidate.phone,
            email=candidate.email,
            rnokpp=candidate.rnokpp,
            position=candidate.position,
            passport=candidate.passport,
            education=candidate.education,
            previousWork=candidate.previousWork,
            social=candidate.social,
            fopInfo=candidate.fopInfo,
            beneficiaryInfo=candidate.beneficiaryInfo,
            antiCorruption=candidate.antiCorruption,
            corruptionCases=candidate.corruptionCases,
            criminalInfo=candidate.criminalInfo,
            references=candidate.references,

            clarity_data=clarity_data or {},
            youscore_data=youscore_data or {},
            osint_data=osint_data or {},

            risk_level=risk_level,
            final_score=final_score,
            auto_decision=auto_decision,
            auto_decision_text=auto_decision_text,
            auto_reasons=auto_reasons,
            auto_recommendations=auto_recommendations,

            status=CandidateStatus.new,
            candidate_id=candidate_id,
        )
