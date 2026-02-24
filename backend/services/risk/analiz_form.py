from typing import Optional
import re


# ===================== БАЗОВІ ХЕЛПЕРИ =====================

def _normalize_space(text: str) -> str:
    """Прибрати зайві пробіли й привести до нижнього регістру."""
    return re.sub(r"\s+", " ", text.strip().lower())


def _parse_yes_no(value: Optional[str]) -> Optional[bool]:
    """
    Витягує так/ні з тексту.

    Повертає:
      True  → якщо в тексті є "так"/"да"/"yes"/"є"
      False → якщо є "ні"/"нет"/"no"/"немає"/"нема"/"відсутні"
      None  → якщо однозначного так/ні немає
    Працює як для коротких, так і довгих фраз:
      "так, притягався", "ні, не маю фоп" тощо.
    """
    if not value:
        return None

    cleaned = _normalize_space(value)

    yes_values = {"так", "да", "yes", "y", "true", "є"}
    no_values = {"ні", "нет", "no", "немає", "нема", "відсутні", "відсутній", "none", "null"}

    # одинокі слова
    if cleaned in yes_values:
        return True
    if cleaned in no_values:
        return False

    # шукаємо маркери в середині фрази
    tokens = re.split(r"[,\.\?!;\s]+", cleaned)
    for token in tokens:
        if token in yes_values:
            return True
        if token in no_values:
            return False

    return None


# ===================== 1. criminalInfo =====================

def analyze_criminal_info(criminalInfo: Optional[str]) -> Optional[bool]:
    """
    criminalInfo – чи є кримінальні випадки.

    Повертає:
      True  → були кримінальні справи / судимість
      False → не притягався / не судимий
      None  → з тексту незrozуміло
    """
    # 1) спочатку "так/ні"
    base = _parse_yes_no(criminalInfo)
    if base is not None:
        return base

    if not criminalInfo:
        return None

    t = _normalize_space(criminalInfo)

    # 2) спочатку негативні маркери
    negative_markers = [
        "не притягався",
        "не притягувалась",
        "не притягувалася",
        "не судимий",
        "не судима",
        "судимості немає",
        "судимостей немає",
        "кримінальних справ не було",
        "кримінальних проваджень не було",
    ]
    if any(m in t for m in negative_markers):
        return False

    # 3) потім позитивні маркери
    positive_markers = [
        "притягався",
        "притягувалась",
        "притягувалася",
        "притягувався",
        "судимий",
        "судима",
        "була судимість",
        "була судимiсть",
        "є судимість",
        "кримінальна справа",
        "кримінальнe провадження",
    ]
    if any(m in t for m in positive_markers):
        return True

    return None


# ===================== 2. corruptionCases =====================

def analyze_corruption_cases(corruptionCases: Optional[str]) -> Optional[bool]:
    """
    corruptionCases – чи є корупційні випадки.

    Повертає:
      True  → є/були корупційні правопорушення / хабарі тощо
      False → корупційних правопорушень не було
      None  → незrozуміло
    """
    base = _parse_yes_no(corruptionCases)
    if base is not None:
        return base

    if not corruptionCases:
        return None

    t = _normalize_space(corruptionCases)

    # 1) негативні маркери
    negative_markers = [
        "корупційних правопорушень немає",
        "корупційних правопорушень не було",
        "до корупційних правопорушень не притягався",
        "до корупційних правопорушень не притягувалась",
        "корупційних справ не було",
    ]
    if any(m in t for m in negative_markers):
        return False

    # 2) позитивні маркери
    positive_markers = [
        "корупц",                  # покриє "корупція", "корупційний"
        "хабар",
        "хабара",
        "взятк",                   # "взятка", "взятки"
        "неправомірну вигоду",
        "неправомірної вигоди",
    ]
    if any(m in t for m in positive_markers):
        return True

    return None


# ===================== 3. beneficiaryInfo =====================

def analyze_beneficiary_info(beneficiaryInfo: Optional[str]) -> Optional[bool]:
    """
    beneficiaryInfo – чи є бенефіціаром.

    Повертає:
      True  → є бенефіціаром / кінцевим вигодоодержувачем
      False → не є бенефіціаром
      None  → незrozуміло з тексту
    """
    base = _parse_yes_no(beneficiaryInfo)
    if base is not None:
        return base

    if not beneficiaryInfo:
        return None

    t = _normalize_space(beneficiaryInfo)

    # 1) негативні
    negative_markers = [
        "не є бенефіціаром",
        "бенефіціаром не є",
        "не виступаю бенефіціаром",
        "не являюсь бенефіціаром",
    ]
    if any(m in t for m in negative_markers):
        return False

    # 2) позитивні
    positive_markers = [
        "бенефіціар",
        "бенефіціарний власник",
        "кінцевий вигодонабувач",
        "кінцевий вигодоодержувач",
        "ultimate beneficial owner",
        "ubo",
    ]
    if any(m in t for m in positive_markers):
        return True

    return None


# ===================== 4. fopInfo =====================

def analyze_fop_info(fopInfo: Optional[str]) -> Optional[bool]:
    """
    fopInfo – чи є ФОП.

    Повертає:
      True  → є ФОП
      False → не є ФОП
      None  → незrozуміло
    """
    base = _parse_yes_no(fopInfo)
    if base is not None:
        return base

    if not fopInfo:
        return None

    t = _normalize_space(fopInfo)

    # 1) негативні маркери
    negative_markers = [
        "не є фоп",
        "фоп не зареєстрований",
        "фоп не зареєстрована",
        "фоп не маю",
        "не маю фоп",
        "фоп відсутній",
        "фоп відсутня",
        "ніколи не був фоп",
        "ніколи не була фоп",
    ]
    if any(m in t for m in negative_markers):
        return False

    # 2) позитивні маркери
    positive_markers = [
        "фоп",
        "фізична особа-підприємець",
        "фізична особа підприємець",
        "флп",
        "спд",
        "зареєстрований як фоп",
        "зареєстрована як фоп",
    ]
    if any(m in t for m in positive_markers):
        return True

    return None
