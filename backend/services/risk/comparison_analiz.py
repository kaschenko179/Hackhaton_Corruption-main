from typing import Optional


# ===================== ГЕНЕРИК ДОПОМОЖНА ФУНКЦІЯ =====================

def _flag_attention(form_val: Optional[bool], api_val: Optional[bool]) -> bool:
    """
    Повертає:
      - False → тільки якщо form_val is False і api_val is False (всюди 'немає')
      - True  → у всіх інших випадках (є, що подивитись / перевірити)
    """
    if form_val is False and api_val is False:
        return False
    return True


def _flag_mismatch(form_val: Optional[bool], api_val: Optional[bool]) -> bool:
    """
    Повертає True, якщо є явна НЕВІДПОВІДНІСТЬ між формою та API:
      - обидва значення не None
      - і при цьому різні (True vs False)

    Якщо хоча б одне None → повертаємо False
    (бо автоматика не може точно стверджувати, що є брехня).
    """
    if form_val is None or api_val is None:
        return False
    return form_val != api_val


# ===================== 1. ФОП =====================

def flag_fop_attention(form_fop: Optional[bool], api_fop: Optional[bool]) -> bool:
    """
    True  → по ФОП є, що подивитись / перевірити
    False → форма і API кажуть, що ФОП немає
    """
    return _flag_attention(form_fop, api_fop)


def is_fop_mismatch(form_fop: Optional[bool], api_fop: Optional[bool]) -> bool:
    """
    True  → явна невідповідність (форма ≠ API), обидва не None.
    """
    return _flag_mismatch(form_fop, api_fop)


# ===================== 2. БЕНЕФІЦІАР =====================

def flag_beneficiary_attention(
    form_benef: Optional[bool],
    api_benef: Optional[bool],
) -> bool:
    """
    True  → по бенефіціару є, що подивитись / перевірити
    False → форма і API кажуть, що кандидат НЕ є бенефіціаром
    """
    return _flag_attention(form_benef, api_benef)


def is_beneficiary_mismatch(
    form_benef: Optional[bool],
    api_benef: Optional[bool],
) -> bool:
    """
    True  → форма та API по бенефіціару розходяться (обидва не None і різні).
    """
    return _flag_mismatch(form_benef, api_benef)


# ===================== 3. КРИМІНАЛ / СУДОВІ СПРАВИ =====================

def flag_criminal_attention(
    form_crim: Optional[bool],
    api_crim: Optional[bool],
) -> bool:
    """
    True  → по криміналу / судових справах є, що подивитись
    False → форма і API обидва кажуть, що криміналу немає
    """
    return _flag_attention(form_crim, api_crim)


def is_criminal_mismatch(
    form_crim: Optional[bool],
    api_crim: Optional[bool],
) -> bool:
    """
    True  → форма і реєстри по криміналу розходяться (обидва не None і різні).
    """
    return _flag_mismatch(form_crim, api_crim)


# ===================== 4. КОРУПЦІЯ =====================

def flag_corruption_attention(
    form_corr: Optional[bool],
    api_corr: Optional[bool],
) -> bool:
    """
    True  → по корупції є, що подивитись
    False → форма і API кажуть, що корупційних інцидентів немає
    """
    return _flag_attention(form_corr, api_corr)


def is_corruption_mismatch(
    form_corr: Optional[bool],
    api_corr: Optional[bool],
) -> bool:
    """
    True  → форма і API по корупції розходяться (обидва не None і різні).
    """
    return _flag_mismatch(form_corr, api_corr)
