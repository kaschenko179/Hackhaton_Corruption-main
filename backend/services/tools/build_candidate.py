from typing import List
from backend.model import Candidate, Education, PassportData

#Створюємо Pasport
def build_passport_from(form) -> PassportData:
    return PassportData(
        docType=form.get("docType"),
        passportSeries=form.get("passportSeries"),
        passportNumber=form.get("passportNumber"),
    )

# Створюємо Candidate
def build_candidate_from(form, education_list: List[Education]) -> Candidate:
    return Candidate(
        fullName=form.get("fullName"),
        phone=form.get("phone"),
        email=form.get("email"),
        rnokpp=form.get("rnokpp"),

        previousWork=form.get("previousWork"),

        birthDate=form.get("birthDate"),
        registeredAddress=form.get("registeredAddress"),
        actualAddress=form.get("actualAddress"),
        position=form.get("position"),
        previousWork=form.get("previousWork"),

        passport=build_passport_from(form),
        education=education_list,

        social=form.get("social"),
        fopInfo=form.get("fopInfo"),
        beneficiaryInfo=form.get("beneficiaryInfo"),
        antiCorruption=form.get("antiCorruption"),
        corruptionCases=form.get("corruptionCases"),
        criminalInfo=form.get("criminalInfo"),
        references=form.get("references"),
    )
