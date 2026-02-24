import os
import json
import sys
import time
from typing import Any, Dict, List, Optional, Tuple

from datetime import datetime
import requests
from dotenv import find_dotenv, load_dotenv

# -----------------------------
#  LOAD .ENV
# -----------------------------

def load_env() -> None:
    """Завантажити backend/.env (або інший .env на рівень вище цього файлу)."""
    base_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".." ))
    env_path = os.path.join(base_dir, ".env")
    if os.path.exists(env_path):
        load_dotenv(env_path)
    
def _get_base_and_key() -> tuple[str, str]:
    """Отримати базовий URL та ключ з .env"""
    load_env()
    base_url = os.getenv("YOUSCORE_API_BASE", "https://api.youscore.com.ua")
    api_key = os.getenv("YOUSCORE_API_KEY")

    if not api_key:
        raise RuntimeError("YOUSCORE_API_KEY не заданий у .env")

    # прибираємо лишні шматки типу /swagger, /v1, /api
    base_url = base_url.rstrip("/")
    for extra in ("/swagger", "/api", "/v1"):
        if base_url.endswith(extra):
            base_url = base_url[: -len(extra)]

    return base_url, api_key


# ============================================================
#   ПОШУК ПО ІПН / ЄДРПОУ  (/v1/usr/{contractorCode})
# ============================================================

def search_youscore_by_ipn(
    ipn: str,
    show_current: bool = False,
    timeout: float = 10.0,
    poll_delay: float = 1.0,
    max_attempts: int = 5,
) -> Dict[str, Any]:
    """
    Пошук по ІПН / ЄДРПОУ.
    Якщо YouScore відповідає 202 + "Update in progress",
    робимо кілька повторних запитів на currentDataUrl.

    Повертає або JSON-відповідь, або словник з полями:
      { "http_status": int, "error": str, "details": Any }
    """
    base_url, api_key = _get_base_and_key()

    url = f"{base_url}/v1/usr/{ipn}"

    params = {
        "showCurrentData": str(show_current).lower(),
        "apiKey": api_key,
    }

    resp = requests.get(url, params=params, timeout=timeout)

    # спроба розпарсити JSON
    try:
        data = resp.json()
    except ValueError:
        data = {"raw_text": resp.text}

    # --- якщо все ок (200) — просто повертаємо ---
    if resp.status_code == 200:
        return data

    # --- якщо 202 + "Update in progress" — треба опитати currentDataUrl ---
    if (
        resp.status_code == 202
        and isinstance(data, dict)
        and data.get("status") == "Update in progress"
    ):
        current_url = data.get("currentDataUrl")
        if not current_url:
            # про всяк випадок, якщо формат зміниться
            return {
                "http_status": resp.status_code,
                "error": "HTTP error from YouScore (no currentDataUrl)",
                "details": data,
            }

        last_data: Dict[str, Any] = data

        for _ in range(max_attempts):
            # додаємо apiKey як query-параметр
            resp2 = requests.get(
                current_url,
                params={"apiKey": api_key},
                timeout=timeout,
            )
            try:
                data2 = resp2.json()
            except ValueError:
                data2 = {"raw_text": resp2.text}

            last_data = data2

            if resp2.status_code == 200:
                return data2

            # якщо все ще "Update in progress" — чекаємо і пробуємо ще раз
            if (
                resp2.status_code == 202
                and isinstance(data2, dict)
                and data2.get("status") == "Update in progress"
            ):
                time.sleep(poll_delay)
                continue

            # будь-який інший статус — вважаємо помилкою
            return {
                "http_status": resp2.status_code,
                "error": "HTTP error from YouScore (polling currentDataUrl)",
                "details": data2,
            }

        # якщо так і не дочекалися 200
        return {
            "http_status": 202,
            "error": "Timeout waiting for YouScore currentDataUrl",
            "details": last_data,
        }

    # --- всі інші випадки (4xx / 5xx / дивні відповіді) ---
    return {
        "http_status": resp.status_code,
        "error": "HTTP error from YouScore",
        "details": data,
    }


def build_youscore_subject_summary(data: Dict[str, Any], ipn: str) -> str:
    """
    Старий варіант — текстовий звіт по контрагенту з відповіді /v1/usr/{ipn}.
    Залишений для сумісності. В адмінці краще використовувати структуру
    з build_youscore_ipn_overview().
    """

    # Якщо це помилка, яку повернув search_youscore_by_ipn
    if isinstance(data, dict) and ("http_status" in data or "error" in data):
        lines: List[str] = []
        lines.append("ПОМИЛКА ПРИ ЗАПИТІ ДО YOUSCORE (по ІПН)")
        lines.append(f"IPN / ЄДРПОУ: {ipn}")
        if data.get("http_status") is not None:
            lines.append(f"HTTP статус: {data.get('http_status')}")
        if data.get("error"):
            lines.append(f"Опис помилки: {data.get('error')}")
        details = data.get("details")
        if details:
            lines.append(f"Деталі: {details}")
        return "\n".join(lines)

    if not isinstance(data, dict):
        return (
            "Неочікуваний формат відповіді від YouScore "
            f"(очікувався JSON-обʼєкт, а отримано {type(data)})."
        )

    # ---- БАЗОВІ ПОЛЯ ----
    name = data.get("name") or data.get("fullName") or data.get("shortName")
    code = (
        data.get("code")
        or data.get("edrpou")
        or data.get("contractorCode")
        or ipn
    )
    subject_type = data.get("type") or data.get("subjectType")  # ФОП / ЮО / ін.
    status = data.get("status") or data.get("state")
    is_active = data.get("isActive")
    is_terminated = data.get("isTerminated") or data.get("terminated")

    registration_date = data.get("registrationDate") or data.get("foundingDate")
    termination_date = data.get("terminationDate")

    reg_addr = (
        data.get("registrationAddress")
        or data.get("address")
        or (data.get("addressParts") or {}).get("fullAddress")
    )

    # ---- ОСНОВНИЙ КВЕД ----
    main_kved_name = None
    main_kved_code = None

    econ = data.get("economicActivities") or data.get("kveds") or []
    if isinstance(econ, list):
        # шукаємо те, де isMain == True
        for e in econ:
            if not isinstance(e, dict):
                continue
            if str(e.get("isMain")).lower() == "true":
                main_kved_code = e.get("code") or e.get("kved")
                main_kved_name = e.get("description") or e.get("name")
                break
        # якщо основний не знайшли — беремо перший
        if not main_kved_name and econ:
            e0 = econ[0]
            if isinstance(e0, dict):
                main_kved_code = e0.get("code") or e0.get("kved")
                main_kved_name = e0.get("description") or e0.get("name")

    # ---- КОНТАКТИ ----
    phone = None
    email = None
    site = None
    contacts = data.get("contacts") or {}
    if isinstance(contacts, dict):
        phone = contacts.get("phone") or contacts.get("Phone")
        email = contacts.get("email") or contacts.get("Email")
        site = contacts.get("website") or contacts.get("site")

    # ---- ПОДАТКОВИЙ СТАТУС (якщо присутній) ----
    tax_info = data.get("taxpayerInfo") or {}
    single_tax = tax_info.get("singleTax") or {}
    vat = tax_info.get("vat") or {}
    is_single_tax = single_tax.get("isSingleTaxpayer")
    single_group = single_tax.get("group")
    vat_number = vat.get("vatNumber") or vat.get("vat_number")

    # ---- ФОРМУЄМО ТЕКСТ ----
    lines: List[str] = []
    lines.append("ІНФОРМАЦІЯ ПРО КОНТРАГЕНТА (YouScore, пошук по ІПН)")
    lines.append(f"IPN / ЄДРПОУ запиту: {ipn}")
    lines.append("")

    # Загальні відомості
    lines.append("1) Загальна інформація")
    lines.append(f"   Назва / ПІБ: {name or '—'}")
    lines.append(f"   Код (ЄДРПОУ / РНОКПП): {code or '—'}")
    lines.append(f"   Тип субʼєкта: {subject_type or '—'}")

    status_str = status or ""
    if is_active is True:
        status_str = status_str or "Діючий"
        status_str += " (активний)"
    if is_terminated:
        status_str = status_str or "Припинений"
        status_str += " (припинений)"

    lines.append(f"   Статус: {status_str or '—'}")
    lines.append(f"   Дата реєстрації: {registration_date or '—'}")
    lines.append(f"   Дата припинення: {termination_date or '—'}")
    lines.append("")

    # Адреса
    lines.append("2) Адреса")
    lines.append(f"   Реєстраційна адреса: {reg_addr or '—'}")
    lines.append("")

    # Основний КВЕД
    lines.append("3) Основний вид діяльності (КВЕД)")
    if main_kved_code or main_kved_name:
        lines.append(
            f"   Основний КВЕД: {main_kved_code or '—'} — {main_kved_name or 'без опису'}"
        )
    else:
        lines.append("   Основний КВЕД: не вказано у відповіді.")
    lines.append("")

    # Податковий статус
    lines.append("4) Податковий статус (якщо доступний)")
    if tax_info:
        if is_single_tax is True:
            lines.append(
                f"   Єдиний податок: так, група {single_group or '—'}"
            )
        elif is_single_tax is False:
            lines.append("   Єдиний податок: ні")
        if vat:
            lines.append(f"   ПДВ: так, номер {vat_number or '—'}")
        elif vat == {}:
            lines.append("   ПДВ: дані відсутні")
    else:
        lines.append("   Дані про платника податків відсутні в відповіді.")
    lines.append("")

    # Контакти
    lines.append("5) Контакти")
    lines.append(f"   Телефон: {phone or '—'}")
    lines.append(f"   Email: {email or '—'}")
    lines.append(f"   Веб-сайт: {site or '—'}")

    return "\n".join(lines)


# ============================================================
#   ХЕЛПЕРИ ДЛЯ ПІБ-ЕНДПОЙНТІВ
# ============================================================

def _split_full_name(full_name: str) -> Tuple[str, str, str]:
    """
    Розбиває 'ПРІЗВИЩЕ ІМ'Я ПО-БАТЬКОВІ' на (LastName, FirstName, MiddleName).
    По-батькові може бути порожнім.
    """
    parts = full_name.strip().split()
    if len(parts) < 2:
        raise RuntimeError("Потрібно мінімум Прізвище + Ім’я")

    last_name = parts[0]
    first_name = parts[1]
    middle_name = parts[2] if len(parts) >= 3 else ""
    return last_name, first_name, middle_name


def _call_async_name_endpoint(
    endpoint: str,
    full_name: str,
    timeout: float = 10.0,
    poll_delay: float = 1.0,
    max_attempts: int = 5,
) -> Dict[str, Any]:
    """
    Узагальнений виклик "асинхронних" ендпойнтів по ПІБ:
      - /v1/individualsFullNameInfo
      - /v1/corruptedPersons
      - /v1/individualsFgvfoDebtors
      - /v1/individualsSsuWantedAndTraitorPersons
      - /v1/individualsCourtCasesToBeHeard
    """
    base_url, api_key = _get_base_and_key()
    last_name, first_name, middle_name = _split_full_name(full_name)

    # 1) стартовий запит
    url_start = f"{base_url}{endpoint}"
    params = {
        "LastName": last_name,
        "FirstName": first_name,
        "MiddleName": middle_name,
        "apiKey": api_key,
    }

    resp = requests.get(url_start, params=params, timeout=timeout)
    resp.raise_for_status()

    try:
        start_data = resp.json()
    except ValueError:
        return {"error": "Invalid JSON on start", "text": resp.text}

    # якщо API одразу віддає результат (200, без resultUrl/resultId) —
    # просто повертаємо його як фінальний.
    if isinstance(start_data, (dict, list)) and not (
        isinstance(start_data, dict)
        and ("resultUrl" in start_data or "resultId" in start_data)
    ):
        return start_data

    # очікуємо resultUrl або resultId
    result_url: Optional[str] = None
    if isinstance(start_data, dict):
        if "resultUrl" in start_data:
            result_url = start_data["resultUrl"]
        elif "resultId" in start_data:
            rid = start_data["resultId"]
            result_url = f"{base_url}{endpoint}/{rid}"

    if not result_url:
        return {"error": "No resultUrl/resultId in async response", "response": start_data}

    # 2) полінг за resultUrl
    last_data: Dict[str, Any] = {}

    for _ in range(max_attempts):
        resp2 = requests.get(result_url, params={"apiKey": api_key}, timeout=timeout)
        try:
            data = resp2.json()
        except ValueError:
            return {"error": "Invalid JSON on poll", "text": resp2.text}

        last_data = data

        if isinstance(data, dict) and data.get("status") == "Update in progress":
            time.sleep(poll_delay)
            continue

        # якщо є "error"/"message" — повернемо як помилку
        if isinstance(data, dict) and ("error" in data or "message" in data):
            return {"error": "YouScore async endpoint error", "details": data}

        return data

    return {
        "error": "Timeout waiting for YouScore result",
        "last_response": last_data,
    }


def _extract_list_and_count(data: Any) -> Tuple[bool, int]:
    """
    Пробує акуратно порахувати кількість записів у відповіді.
    Повертає (has_records, count).

    ВАЖЛИВО:
    - якщо в dict немає жодного list у типових ключах,
      вважаємо, що записів немає (щоб не ловити false positive).
    """
    # Якщо це вже список — ок
    if isinstance(data, list):
        return (len(data) > 0, len(data))

    # Якщо це dict — шукаємо списки всередині
    if isinstance(data, dict):
        for key in ("results", "items", "data", "list", "cases", "persons"):
            v = data.get(key)
            if isinstance(v, list):
                return (len(v) > 0, len(v))

        # dict без явних списків — вважаємо, що записів немає
        return (False, 0)

    # Все інше (None, str, int, і т.д.) — теж "немає записів"
    return (False, 0)


# ---------------------- конкретні ПІБ-ендпойнти ----------------------

def ys_name_uniqueness(full_name: str,
                       timeout: float = 10.0) -> Dict[str, Any]:
    """
    /v1/individualsFullNameInfo — унікальність імені (ймовірність тезки).
    """
    return _call_async_name_endpoint(
        "/v1/individualsFullNameInfo",
        full_name,
        timeout=timeout,
    )


def ys_corrupted_persons_by_name(full_name: str,
                                 timeout: float = 10.0) -> Dict[str, Any]:
    """
    /v1/corruptedPersons — реєстр корупціонерів.
    """
    return _call_async_name_endpoint(
        "/v1/corruptedPersons",
        full_name,
        timeout=timeout,
    )


def ys_fgvfo_debtors_by_name(full_name: str,
                             timeout: float = 10.0) -> Dict[str, Any]:
    """
    /v1/individualsFgvfoDebtors — боржники ФГВФО.
    """
    return _call_async_name_endpoint(
        "/v1/individualsFgvfoDebtors",
        full_name,
        timeout=timeout,
    )


def ys_court_cases_by_name(full_name: str,
                           timeout: float = 10.0) -> Dict[str, Any]:
    """
    /v1/individualsCourtCasesToBeHeard — судові справи, призначені до розгляду.
    """
    return _call_async_name_endpoint(
        "/v1/individualsCourtCasesToBeHeard",
        full_name,
        timeout=timeout,
    )


def ys_ssu_lists_by_name(full_name: str,
                         timeout: float = 10.0) -> Dict[str, Any]:
    """
    /v1/individualsSsuWantedAndTraitorPersons — реєстри СБУ (в розшуку / зрадники).
    """
    return _call_async_name_endpoint(
        "/v1/individualsSsuWantedAndTraitorPersons",
        full_name,
        timeout=timeout,
    )


# ---------------------------------------------------------
#   СТАРІ ТЕКСТОВІ САММАРІ (якщо треба)
# ---------------------------------------------------------

def build_youscore_person_summary(data: Dict[str, Any], full_name: str) -> str:
    """
    Короткий текстовий звіт по результату individualsFullNameInfo (оцінка ПІБ).
    Залишено для сумісності. Для UI краще використовувати youscore_person_flow().
    """
    # якщо це помилка від _call_async_name_endpoint
    if isinstance(data, dict) and ("error" in data and "namesakeCoincidenceStatus" not in data):
        lines = [
            "ОЦІНКА ПІБ (YouScore) — ПОМИЛКА",
            f"ПІБ запиту: {full_name}",
            f"Помилка: {data.get('error')}",
        ]
        details = data.get("details") or data.get("response") or data.get("last_response")
        if details:
            lines.append(f"Деталі: {details}")
        return "\n".join(lines)

    if not isinstance(data, dict):
        return (
            "ОЦІНКА ПІБ (YouScore): неочікуваний формат відповіді "
            f"(очікувався JSON-обʼєкт, отримано {type(data)})."
        )

    status_code = data.get("namesakeCoincidenceStatus")
    value = data.get("value")
    unknown_ua = data.get("unknownUaStat")
    region_stats = data.get("regionStats") or []
    reg_time = data.get("registryUpdateTime")

    # простенька інтерпретація статусу
    status_text = {
        1: "дуже низька імовірність збігу/ідентифікації",
        2: "низька імовірність збігу",
        3: "середня імовірність збігу",
        4: "висока імовірність збігу",
        5: "дуже висока імовірність збігу",
    }.get(
        status_code,
        f"невідомий статус (код {status_code})"
        if status_code is not None
        else "статус не вказаний",
    )

    lines: list[str] = []
    lines.append("ОЦІНКА ПІБ (унікальність і збіг)")
    lines.append(f"ПІБ запиту: {full_name}")
    lines.append("")
    lines.append("1) Загальний показник збігу")
    lines.append(f"   Статус збігу: {status_code} — {status_text}")
    if isinstance(value, (int, float)):
        lines.append(f"   Оціночний коефіцієнт: {value:.2f}")
    if isinstance(unknown_ua, (int, float)):
        lines.append(
            f"   Частка невизначеності по Україні: {unknown_ua:.2f}"
        )
    lines.append("")

    lines.append("2) Регіональна статистика (якщо є)")
    if region_stats:
        for r in region_stats[:5]:  # максимум 5 рядків
            region_name = r.get("region") or r.get("name") or "невідомий регіон"
            prob = r.get("value") or r.get("rate") or r.get("probability")
            if isinstance(prob, (int, float)):
                lines.append(f"   • {region_name}: {prob:.2f}")
            else:
                lines.append(f"   • {region_name}")
    else:
        lines.append("   • Дані про регіони відсутні.")
    lines.append("")

    lines.append("3) Службова інформація")
    lines.append(f"   • Час оновлення реєстру: {reg_time or '—'}")

    return "\n".join(lines)


def summarize_youscore_pib(full_name: str) -> str:
    """
    Старий текстовий зведений звіт по особі за ПІБ.
    Викликає всі ендпойнти всередині.
    Залишено для сумісності, у новому UI краще брати youscore_person_flow().
    """
    lines: list[str] = []
    lines.append("ПЕРЕВІРКА ОСОБИ ПО ПІБ (YouScore)")
    lines.append(f"ПІБ запиту: {full_name}")
    lines.append("")

    # ---------- 1. Унікальність імені ----------
    uniq = ys_name_uniqueness(full_name)
    lines.append(build_youscore_person_summary(uniq, full_name))
    lines.append("")

    # ---------- 2. Реєстр корупціонерів ----------
    corrupted = ys_corrupted_persons_by_name(full_name)
    lines.append(_reg_summary_text("Реєстр корупціонерів", corrupted))

    # ---------- 3. Боржники ФГВФО ----------
    fgvfo = ys_fgvfo_debtors_by_name(full_name)
    lines.append(_reg_summary_text("Боржники ФГВФО", fgvfo))

    # ---------- 4. Реєстри СБУ ----------
    ssu = ys_ssu_lists_by_name(full_name)
    lines.append(_reg_summary_text("Списки СБУ", ssu))

    # ---------- 5. Судові справи ----------
    courts = ys_court_cases_by_name(full_name)
    lines.append(_reg_summary_text("Судові справи", courts))

    return "\n".join(lines)


def _reg_summary_text(title: str, data: Any) -> str:
    """Невеликий хелпер для текстового summarize_youscore_pib."""
    if isinstance(data, dict) and "error" in data:
        return f"{title}: помилка — {data.get('error')}."
    has, cnt = _extract_list_and_count(data)
    if has:
        return f"{title}: знайдено {cnt} запис(ів)."
    return f"{title}: записів не знайдено."


# ---------------------------------------------------------
#   НОВИЙ “CLARITY-STYLE” ІНТЕРФЕЙС ДЛЯ UI
# ---------------------------------------------------------

def build_youscore_ipn_overview(ipn_data: Dict[str, Any], ipn: str) -> Dict[str, Any]:
    """
    Робить короткий структурований огляд по ІПН для UI (плашки, як у Clarity).
    """
    # помилка / not found
    if isinstance(ipn_data, dict) and ("http_status" in ipn_data or "error" in ipn_data):
        http_status = ipn_data.get("http_status")
        details = ipn_data.get("details")
        label = "Помилка запиту до YouScore"
        if isinstance(details, dict) and details.get("code") == "NotFound":
            label = "Контрагента з таким ІПН / ЄДРПОУ не знайдено"
        elif http_status:
            label = f"Помилка YouScore (HTTP {http_status})"

        return {
            "ipn": ipn,
            "found": False,
            "label": label,
            "http_status": http_status,
        }

    if not isinstance(ipn_data, dict):
        return {
            "ipn": ipn,
            "found": False,
            "label": f"Неочікуваний формат відповіді від YouScore: {type(ipn_data)}",
            "http_status": None,
        }

    # ті ж поля, що в build_youscore_subject_summary
    name = ipn_data.get("name") or ipn_data.get("fullName") or ipn_data.get("shortName")
    code = (
        ipn_data.get("code")
        or ipn_data.get("edrpou")
        or ipn_data.get("contractorCode")
        or ipn
    )
    subject_type = ipn_data.get("type") or ipn_data.get("subjectType")
    status = ipn_data.get("status") or ipn_data.get("state")
    is_active = ipn_data.get("isActive")
    is_terminated = ipn_data.get("isTerminated") or ipn_data.get("terminated")

    reg_addr = (
        ipn_data.get("registrationAddress")
        or ipn_data.get("address")
        or (ipn_data.get("addressParts") or {}).get("fullAddress")
    )

    tax_info = ipn_data.get("taxpayerInfo") or {}
    single_tax = tax_info.get("singleTax") or {}
    vat = tax_info.get("vat") or {}
    is_single_tax = single_tax.get("isSingleTaxpayer")
    single_group = single_tax.get("group")
    vat_number = vat.get("vatNumber") or vat.get("vat_number")

    status_str = status or ""
    if is_active:
        status_str = (status_str or "Діючий") + ", активний"
    if is_terminated:
        status_str = (status_str or "Припинений") + ", припинений"

    label = f"{name or 'Невідомий контрагент'} (код {code or '—'})"
    if status_str:
        label += f", статус: {status_str}"

    overview: Dict[str, Any] = {
        "ipn": ipn,
        "found": True,
        "label": label,
        "name": name,
        "code": code,
        "subject_type": subject_type,
        "status": status_str,
        "address": reg_addr,
        "tax": {
            "has_tax_info": bool(tax_info),
            "is_single_tax": is_single_tax,
            "single_tax_group": single_group,
            "vat_number": vat_number,
        },
    }
    return overview


def build_youscore_pib_overview_from_raw(
    full_name: str,
    raw_pib: Dict[str, Any],
) -> Dict[str, Any]:
    """
    Формує структурований огляд по ПІБ “як у Clarity” на основі вже отриманих
    сирих відповідей:
      raw_pib = {
        "nameUniqueness": ...,
        "corruptedPersons": ...,
        "fgvfoDebtors": ...,
        "ssuLists": ...,
        "courtCases": ...
      }
    """

    name_uniq = raw_pib.get("nameUniqueness")
    corrupted = raw_pib.get("corruptedPersons")
    fgvfo = raw_pib.get("fgvfoDebtors")
    ssu = raw_pib.get("ssuLists")
    courts = raw_pib.get("courtCases")

    # ---- оцінка ПІБ (унікальність) ----
    nu_status_code = None
    nu_value = None
    nu_label = None

    if isinstance(name_uniq, dict):
        nu_status_code = name_uniq.get("namesakeCoincidenceStatus")
        nu_value = name_uniq.get("value")
        status_map = {
            1: "дуже низька імовірність збігу",
            2: "низька імовірність збігу",
            3: "середня імовірність збігу",
            4: "висока імовірність збігу",
            5: "дуже висока імовірність збігу",
        }
        if nu_status_code in status_map:
            nu_label = status_map[nu_status_code]
        elif nu_status_code is None:
            nu_label = "статус не вказаний"
        else:
            nu_label = f"невідомий статус (код {nu_status_code})"

    name_uniqueness_block = {
        "status_code": nu_status_code,
        "value": nu_value,
        "label": nu_label,
    }

    # ---- корупційні вироки ----
    has_corr, cnt_corr = _extract_list_and_count(corrupted)
    corruption_block = {
        "found": has_corr,
        "count": cnt_corr,
        "label": "Знайдено {} запис(ів)".format(cnt_corr) if has_corr else "Не знайдено",
    }

    # ---- боржники ФГВФО ----
    has_fgvfo, cnt_fgvfo = _extract_list_and_count(fgvfo)
    fgvfo_block = {
        "found": has_fgvfo,
        "count": cnt_fgvfo,
        "label": "Є борги ({} запис(ів))".format(cnt_fgvfo) if has_fgvfo else "Боргів не виявлено",
    }

    # ---- реєстри СБУ ----
    ssu_persons: List[Any] = []
    if isinstance(ssu, dict):
        ssu_persons = (
            ssu.get("persons")
            or ssu.get("list")
            or ssu.get("results")
            or []
        )
    elif isinstance(ssu, list):
        ssu_persons = ssu
    has_ssu = len(ssu_persons) > 0
    ssu_block = {
        "found": has_ssu,
        "count": len(ssu_persons),
        "label": "Є у реєстрах СБУ ({})".format(len(ssu_persons)) if has_ssu
                 else "Не в розшуку / в реєстрах не знайдено",
    }

    # ---- судові справи ----
    court_cases: List[Any] = []
    if isinstance(courts, dict):
        court_cases = (
            courts.get("cases")
            or courts.get("list")
            or courts.get("results")
            or []
        )
    elif isinstance(courts, list):
        court_cases = courts
    has_courts = len(court_cases) > 0
    courts_block = {
        "found": has_courts,
        "count": len(court_cases),
        "label": "Є судові справи ({})".format(len(court_cases)) if has_courts
                 else "Судові справи не знайдено",
    }

    overview: Dict[str, Any] = {
        "full_name": full_name,
        "name_uniqueness": name_uniqueness_block,
        "blocks": {
            "corruption_verdicts": corruption_block,
            "fgvfo_debtor": fgvfo_block,
            "ssu_lists": ssu_block,
            "court_cases": courts_block,
        },
    }
    return overview


def youscore_person_flow(
    full_name: str,
    ipn: Optional[str] = None,
    timeout: float = 10.0,
) -> Dict[str, Any]:
    """
    Головна “CLARITY-STYLE” функція.

    Робить повний пошук по YouScore і повертає структурований JSON:
      {
        "ok": True/False,
        "query": {...},
        "ipn": {
          "raw": ... або None,
          "overview": {...} або None
        },
        "pib": {
          "raw": {
             "nameUniqueness": ...,
             "corruptedPersons": ...,
             "fgvfoDebtors": ...,
             "ssuLists": ...,
             "courtCases": ...
          },
          "overview": {...}
        }
      }

    Цей результат зручно зберігати в Mongo і виводити в адмінці плашками,
    як у Clarity Project.
    """

    # ---------- 1. Перевірка по ІПН (якщо заданий) ----------
    ipn_raw: Optional[Dict[str, Any]] = None
    ipn_overview: Optional[Dict[str, Any]] = None

    if ipn and ipn != "-":
        ipn_raw = search_youscore_by_ipn(ipn, timeout=timeout)
        ipn_overview = build_youscore_ipn_overview(ipn_raw, ipn)

    # ---------- 2. Пакет запитів по ПІБ ----------
    try:
        name_uniq = ys_name_uniqueness(full_name, timeout=timeout)
    except Exception as e:
        name_uniq = {"error": f"Помилка individualsFullNameInfo: {e}"}

    try:
        corrupted = ys_corrupted_persons_by_name(full_name, timeout=timeout)
    except Exception as e:
        corrupted = {"error": f"Помилка corruptedPersons: {e}"}

    try:
        fgvfo = ys_fgvfo_debtors_by_name(full_name, timeout=timeout)
    except Exception as e:
        fgvfo = {"error": f"Помилка individualsFgvfoDebtors: {e}"}

    try:
        ssu = ys_ssu_lists_by_name(full_name, timeout=timeout)
    except Exception as e:
        ssu = {"error": f"Помилка individualsSsuWantedAndTraitorPersons: {e}"}

    try:
        courts = ys_court_cases_by_name(full_name, timeout=timeout)
    except Exception as e:
        courts = {"error": f"Помилка individualsCourtCasesToBeHeard: {e}"}

    raw_pib: Dict[str, Any] = {
        "nameUniqueness": name_uniq,
        "corruptedPersons": corrupted,
        "fgvfoDebtors": fgvfo,
        "ssuLists": ssu,
        "courtCases": courts,
    }

    pib_overview = build_youscore_pib_overview_from_raw(full_name, raw_pib)

    # ---------- 3. Фінальний JSON ----------
    result: Dict[str, Any] = {
        "ok": True,
        "query": {
            "full_name": full_name,
            "ipn": ipn,
        },
        "ipn": {
            "raw": ipn_raw,
            "overview": ipn_overview,
        },
        "pib": {
            "raw": raw_pib,
            "overview": pib_overview,
        },
    }

    return result



# # ============================================================
# #   ПОШУК ПО ІПН / ЄДРПОУ  (/v1/usr/{contractorCode})
# # ============================================================
# def search_youscore_by_ipn(
#     ipn: str,
#     show_current: bool = False,
#     timeout: float = 10.0,
#     poll_delay: float = 1.0,
#     max_attempts: int = 5,
# ) -> Dict[str, Any]:
#     """
#     Пошук по ІПН / ЄДРПОУ.
#     Якщо YouScore відповідає 202 + "Update in progress",
#     робимо кілька повторних запитів на currentDataUrl.
#     """
#     base_url, api_key = _get_base_and_key()

#     url = f"{base_url}/v1/usr/{ipn}"

#     params = {
#         "showCurrentData": str(show_current).lower(),
#         "apiKey": api_key,
#     }

#     resp = requests.get(url, params=params, timeout=timeout)

#     # спроба розпарсити JSON
#     try:
#         data = resp.json()
#     except ValueError:
#         data = {"raw_text": resp.text}

#     # --- якщо все ок (200) — просто повертаємо ---
#     if resp.status_code == 200:
#         return data

#     # --- якщо 202 + "Update in progress" — треба опитати currentDataUrl ---
#     if (
#         resp.status_code == 202
#         and isinstance(data, dict)
#         and data.get("status") == "Update in progress"
#     ):
#         current_url = data.get("currentDataUrl")
#         if not current_url:
#             # про всяк випадок, якщо формат зміниться
#             return {
#                 "http_status": resp.status_code,
#                 "error": "null", #HTTP error from YouScore (no currentDataUrl)
#                 "details": data,
#             }

#         last_data: Dict[str, Any] = data

#         for _ in range(max_attempts):
#             # додаємо apiKey як query-параметр
#             resp2 = requests.get(
#                 current_url,
#                 params={"apiKey": api_key},
#                 timeout=timeout,
#             )
#             try:
#                 data2 = resp2.json()
#             except ValueError:
#                 data2 = {"raw_text": resp2.text}

#             last_data = data2

#             if resp2.status_code == 200:
#                 return data2

#             # якщо все ще "Update in progress" — чекаємо і пробуємо ще раз
#             if (
#                 resp2.status_code == 202
#                 and isinstance(data2, dict)
#                 and data2.get("status") == "Update in progress"
#             ):
#                 time.sleep(poll_delay)
#                 continue

#             # будь-який інший статус — вважаємо помилкою
#             return {
#                 "http_status": resp2.status_code,
#                 "error": "null", #HTTP error from YouScore (polling currentDataUrl)
#                 "details": data2,
#             }

#         # якщо так і не дочекалися 200
#         return {
#             "http_status": 202,
#             "error": "null", #Timeout waiting for YouScore currentDataUrl
#             "details": last_data,
#         }

#     # --- всі інші випадки (4xx / 5xx / дивні відповіді) ---
#     return {
#         "http_status": resp.status_code,
#         "error": "null", #HTTP error from YouScore
#         "details": data,
#     }


# def build_youscore_subject_summary(data: Dict[str, Any], ipn: str) -> str:
#     """
#     Побудувати короткий структурований звіт по контрагенту з відповіді YouScore /v1/usr/{ipn}.
#     Працює максимально обережно: якщо якихось полів немає — просто пропускає.
#     """

#     # Якщо це помилка, яку повернув search_youscore_by_ipn
#     if isinstance(data, dict) and ("http_status" in data or "error" in data):
#         lines: List[str] = []
#         lines.append("=== ПОМИЛКА ПРИ ЗАПИТІ ДО YOUSCORE ===")
#         lines.append(f"IPN / ЄДРПОУ: {ipn}")
#         lines.append(f"HTTP статус: {data.get('http_status')}")
#         lines.append(f"Опис помилки: {data.get('error')}")
#         details = data.get("details")
#         if details:
#             lines.append(f"Деталі: {details}")
#         return "\n".join(lines)

#     if not isinstance(data, dict):
#         return (
#             "Неочікуваний формат відповіді від YouScore "
#             f"(очікувався JSON-обʼєкт, а отримано {type(data)})."
#         )

#     # ---- БАЗОВІ ПОЛЯ ----
#     name = data.get("name") or data.get("fullName") or data.get("shortName")
#     code = (
#         data.get("code")
#         or data.get("edrpou")
#         or data.get("contractorCode")
#         or ipn
#     )
#     subject_type = data.get("type") or data.get("subjectType")  # ФОП / ЮО / ін.
#     status = data.get("status") or data.get("state")
#     is_active = data.get("isActive")
#     is_terminated = data.get("isTerminated") or data.get("terminated")

#     registration_date = data.get("registrationDate") or data.get("foundingDate")
#     termination_date = data.get("terminationDate")

#     reg_addr = (
#         data.get("registrationAddress")
#         or data.get("address")
#         or (data.get("addressParts") or {}).get("fullAddress")
#     )

#     # ---- ОСНОВНИЙ КВЕД ----
#     main_kved_name = None
#     main_kved_code = None

#     econ = data.get("economicActivities") or data.get("kveds") or []
#     if isinstance(econ, list):
#         # шукаємо те, де isMain == True
#         for e in econ:
#             if not isinstance(e, dict):
#                 continue
#             if str(e.get("isMain")).lower() == "true":
#                 main_kved_code = e.get("code") or e.get("kved")
#                 main_kved_name = e.get("description") or e.get("name")
#                 break
#         # якщо основний не знайшли — беремо перший
#         if not main_kved_name and econ:
#             e0 = econ[0]
#             if isinstance(e0, dict):
#                 main_kved_code = e0.get("code") or e0.get("kved")
#                 main_kved_name = e0.get("description") or e0.get("name")

#     # ---- КОНТАКТИ ----
#     phone = None
#     email = None
#     site = None
#     contacts = data.get("contacts") or {}
#     if isinstance(contacts, dict):
#         phone = contacts.get("phone") or contacts.get("Phone")
#         email = contacts.get("email") or contacts.get("Email")
#         site = contacts.get("website") or contacts.get("site")

#     # ---- ПОДАТКОВИЙ СТАТУС (якщо присутній) ----
#     tax_info = data.get("taxpayerInfo") or {}
#     single_tax = tax_info.get("singleTax") or {}
#     vat = tax_info.get("vat") or {}
#     is_single_tax = single_tax.get("isSingleTaxpayer")
#     single_group = single_tax.get("group")
#     vat_number = vat.get("vatNumber") or vat.get("vat_number")

#     # ---- ФОРМУЄМО ТЕКСТ ----
#     lines: List[str] = []
#     lines.append("=== YOUSCORE: КОРОТКА ІНФОРМАЦІЯ ПРО КОНТРАГЕНТА ===")
#     lines.append(f"IPN / ЄДРПОУ запиту: {ipn}")
#     lines.append("")

#     # Загальні відомості
#     lines.append("1) ЗАГАЛЬНА ІНФОРМАЦІЯ")
#     lines.append(f"   Назва / ПІБ: {name or '—'}")
#     lines.append(f"   Код (ЄДРПОУ / РНОКПП): {code or '—'}")
#     lines.append(f"   Тип субʼєкта: {subject_type or '—'}")

#     status_str = status or ""
#     if is_active is True:
#         status_str = status_str or "Діючий"
#         status_str += " (isActive = True)"
#     if is_terminated:
#         status_str = status_str or "Припинений"
#         status_str += " (припинений)"

#     lines.append(f"   Статус: {status_str or '—'}")
#     lines.append(f"   Дата реєстрації: {registration_date or '—'}")
#     lines.append(f"   Дата припинення: {termination_date or '—'}")
#     lines.append("")

#     # Адреса
#     lines.append("2) АДРЕСА")
#     lines.append(f"   Реєстраційна адреса: {reg_addr or '—'}")
#     lines.append("")

#     # Основний КВЕД
#     lines.append("3) ВИД ДІЯЛЬНОСТІ (КВЕД)")
#     if main_kved_code or main_kved_name:
#         lines.append(
#             f"   Основний КВЕД: {main_kved_code or '—'} — {main_kved_name or 'без опису'}"
#         )
#     else:
#         lines.append("   Основний КВЕД: не вказано у відповіді.")
#     lines.append("")

#     # Податковий статус
#     lines.append("4) ПОДАТКОВИЙ СТАТУС (якщо доступний)")
#     if tax_info:
#         if is_single_tax:
#             lines.append(
#                 f"   Єдиний податок: так, група {single_group or '—'}"
#             )
#         elif is_single_tax is False:
#             lines.append("   Єдиний податок: ні")
#         if vat:
#             lines.append(f"   ПДВ: так, номер {vat_number or '—'}")
#         elif vat == {}:
#             lines.append("   ПДВ: дані відсутні")
#     else:
#         lines.append("   Дані про платника податків відсутні в відповіді.")
#     lines.append("")

#     # Контакти
#     lines.append("5) КОНТАКТИ")
#     lines.append(f"   Телефон: {phone or '—'}")
#     lines.append(f"   Email: {email or '—'}")
#     lines.append(f"   Веб-сайт: {site or '—'}")

#     return "\n".join(lines)


# # ============================================================
# #   ХЕЛПЕРИ ДЛЯ ПІБ-ЕНДПОЙНТІВ
# # ============================================================

# def _split_full_name(full_name: str) -> tuple[str, str, str]:
#     """
#     Розбиває 'ПРІЗВИЩЕ ІМ'Я ПО-БАТЬКОВІ' на (LastName, FirstName, MiddleName).
#     По-батькові може бути порожнім.
#     """
#     parts = full_name.strip().split()
#     if len(parts) < 2:
#         raise RuntimeError("Потрібно мінімум Прізвище + Ім’я")

#     last_name = parts[0]
#     first_name = parts[1]
#     middle_name = parts[2] if len(parts) >= 3 else ""
#     return last_name, first_name, middle_name


# def _call_async_name_endpoint(
#     endpoint: str,
#     full_name: str,
#     timeout: float = 10.0,
#     poll_delay: float = 1.0,
#     max_attempts: int = 5,
# ) -> Dict[str, Any]:
#     """
#     Узагальнений виклик "асинхронних" ендпойнтів по ПІБ:
#       - /v1/individualsFullNameInfo
#       - /v1/corruptedPersons
#       - /v1/individualsFgvfoDebtors
#       - /v1/individualsSsuWantedAndTraitorPersons
#       - /v1/individualsCourtCasesToBeHeard
#     """
#     base_url, api_key = _get_base_and_key()
#     last_name, first_name, middle_name = _split_full_name(full_name)

#     # 1) стартовий запит
#     url_start = f"{base_url}{endpoint}"
#     params = {
#         "LastName": last_name,
#         "FirstName": first_name,
#         "MiddleName": middle_name,
#         "apiKey": api_key,
#     }

#     resp = requests.get(url_start, params=params, timeout=timeout)
#     resp.raise_for_status()

#     try:
#         start_data = resp.json()
#     except ValueError:
#         return {"error": "Invalid JSON on start", "text": resp.text}

#     # якщо API одразу віддає результат (200, без resultUrl/resultId) —
#     # просто повертаємо його як фінальний.
#     if isinstance(start_data, (dict, list)) and not (
#         isinstance(start_data, dict)
#         and ("resultUrl" in start_data or "resultId" in start_data)
#     ):
#         return start_data

#     # очікуємо resultUrl або resultId
#     result_url: Optional[str] = None
#     if isinstance(start_data, dict):
#         if "resultUrl" in start_data:
#             result_url = start_data["resultUrl"]
#         elif "resultId" in start_data:
#             rid = start_data["resultId"]
#             result_url = f"{base_url}{endpoint}/{rid}"

#     if not result_url:
#         return {"error": "null", "response": start_data}

#     # 2) полінг за resultUrl
#     last_data: Dict[str, Any] = {}

#     for _ in range(max_attempts):
#         resp2 = requests.get(result_url, params={"apiKey": api_key}, timeout=timeout)
#         try:
#             data = resp2.json()
#         except ValueError:
#             return {"error": "Invalid JSON on poll", "text": resp2.text}

#         last_data = data

#         if isinstance(data, dict) and data.get("status") == "Update in progress":
#             time.sleep(poll_delay)
#             continue

#         # якщо є "error"/"message" — повернемо як помилку
#         if isinstance(data, dict) and ("error" in data or "message" in data):
#             return {"error": "null", "details": data}

#         return data

#     return {
#         "error": "Timeout waiting for YouScore result",
#         "last_response": last_data,
#     }

# def _extract_list_and_count(data: Any) -> tuple[bool, int]:
#     """
#     Пробує акуратно порахувати кількість записів у відповіді.
#     Повертає (has_records, count).

#     ВАЖЛИВО:
#     - якщо в dict немає жодного list у типових ключах,
#       вважаємо, що записів немає (щоб не ловити false positive, як з корупційним реєстром).
#     """
#     # Якщо це вже список — ок
#     if isinstance(data, list):
#         return (len(data) > 0, len(data))

#     # Якщо це dict — шукаємо списки всередині
#     if isinstance(data, dict):
#         for key in ("results", "items", "data", "list", "cases", "persons"):
#             v = data.get(key)
#             if isinstance(v, list):
#                 return (len(v) > 0, len(v))

#         # dict без явних списків — вважаємо, що записів немає
#         return (False, 0)

#     # Все інше (None, str, int, і т.д.) — теж "немає записів"
#     return (False, 0)



# # ---------------------- конкретні ПІБ-ендпойнти ----------------------

# def ys_name_uniqueness(full_name: str,
#                        timeout: float = 10.0) -> Dict[str, Any]:
#     """
#     /v1/individualsFullNameInfo — унікальність імені (ймовірність тезки).
#     """
#     return _call_async_name_endpoint(
#         "/v1/individualsFullNameInfo",
#         full_name,
#         timeout=timeout,
#     )


# def ys_corrupted_persons_by_name(full_name: str,
#                                  timeout: float = 10.0) -> Dict[str, Any]:
#     """
#     /v1/corruptedPersons — реєстр корупціонерів.
#     """
#     return _call_async_name_endpoint(
#         "/v1/corruptedPersons",
#         full_name,
#         timeout=timeout,
#     )


# def ys_fgvfo_debtors_by_name(full_name: str,
#                              timeout: float = 10.0) -> Dict[str, Any]:
#     """
#     /v1/individualsFgvfoDebtors — боржники ФГВФО.
#     """
#     return _call_async_name_endpoint(
#         "/v1/individualsFgvfoDebtors",
#         full_name,
#         timeout=timeout,
#     )


# def ys_court_cases_by_name(full_name: str,
#                            timeout: float = 10.0) -> Dict[str, Any]:
#     """
#     /v1/individualsCourtCasesToBeHeard — судові справи, призначені до розгляду.
#     """
#     return _call_async_name_endpoint(
#         "/v1/individualsCourtCasesToBeHeard",
#         full_name,
#         timeout=timeout,
#     )


# def ys_ssu_lists_by_name(full_name: str,
#                          timeout: float = 10.0) -> Dict[str, Any]:
#     """
#     /v1/individualsSsuWantedAndTraitorPersons — реєстри СБУ (в розшуку / зрадники).
#     """
#     return _call_async_name_endpoint(
#         "/v1/individualsSsuWantedAndTraitorPersons",
#         full_name,
#         timeout=timeout,
#     )


# # ---------------------------------------------------------

# def build_youscore_person_summary(data: Dict[str, Any], full_name: str) -> str:
#     """
#     Короткий звіт по результату individualsFullNameInfo (оцінка ПІБ).
#     """
#     # якщо це помилка від _call_async_name_endpoint
#     if isinstance(data, dict) and ("error" in data and "namesakeCoincidenceStatus" not in data):
#         lines = [
#             "=== YOUSCORE: ПОШУК ПО ПІБ — ПОМИЛКА ===",
#             f"ПІБ запиту: {full_name}",
#             f"Помилка: {data.get('error')}",
#         ]
#         details = data.get("details") or data.get("response") or data.get("last_response")
#         if details:
#             lines.append(f"Деталі: {details}")
#         return "\n".join(lines)

#     if not isinstance(data, dict):
#         return (
#             "Неочікуваний формат відповіді від YouScore "
#             f"(очікувався JSON-обʼєкт, отримано {type(data)})."
#         )

#     status_code = data.get("namesakeCoincidenceStatus")
#     value = data.get("value")
#     unknown_ua = data.get("unknownUaStat")
#     region_stats = data.get("regionStats") or []
#     reg_time = data.get("registryUpdateTime")

#     # простенька інтерпретація статусу
#     status_text = {
#         1: "Дуже низька імовірність збігу/ідентифікації",
#         2: "Низька імовірність збігу",
#         3: "Середня імовірність збігу",
#         4: "Висока імовірність збігу",
#         5: "Дуже висока імовірність збігу",
#     }.get(
#         status_code,
#         "Невідомий статус (код " + str(status_code) + ")"
#         if status_code is not None
#         else "Статус не вказаний",
#     )

#     lines: list[str] = []
#     lines.append("=== YOUSCORE: ОЦІНКА ПІБ ===")
#     lines.append(f"ПІБ запиту: {full_name}")
#     lines.append("")

#     lines.append("1) ЗАГАЛЬНИЙ ПОКАЗНИК ЗБІГУ")
#     lines.append(
#         f"   Статус збігу (namesakeCoincidenceStatus): {status_code} — {status_text}"
#     )
#     if value is not None:
#         lines.append(f"   Оціночний коефіцієнт (value): {value:.2f}")
#     if unknown_ua is not None:
#         lines.append(
#             f"   Частка невизначеності по Україні (unknownUaStat): {unknown_ua:.2f}"
#         )
#     lines.append("")

#     lines.append("2) РЕГІОНАЛЬНА СТАТИСТИКА (якщо є)")
#     if region_stats:
#         for r in region_stats[:5]:  # максимум 5 рядків
#             region_name = r.get("region") or r.get("name") or "невідомий регіон"
#             prob = r.get("value") or r.get("rate") or r.get("probability")
#             if isinstance(prob, (int, float)):
#                 lines.append(f"   • {region_name}: {prob:.2f}")
#             else:
#                 lines.append(f"   • {region_name}")
#     else:
#         lines.append("   Дані про регіони відсутні.")
#     lines.append("")

#     lines.append("3) СЛУЖБОВА ІНФОРМАЦІЯ")
#     lines.append(f"   Час оновлення реєстру: {reg_time or '—'}")

#     return "\n".join(lines)


# def summarize_youscore_pib(full_name: str) -> str:
#     """
#     Дає зведений текст по фізособі за ПІБ:
#       - унікальність імені
#       - реєстр корупціонерів
#       - боржники ФГВФО
#       - реєстри СБУ
#       - судові справи
#     """
#     lines: list[str] = []
#     lines.append("=== ПЕРЕВІРКА ОСОБИ ПО ПІБ (YouScore) ===")
#     lines.append(f"ПІБ запиту: {full_name}")
#     lines.append("")

#     # ---------- 1. Унікальність імені ----------
#     uniq = ys_name_uniqueness(full_name)
#     lines.append(build_youscore_person_summary(uniq, full_name))
#     lines.append("")

#     # helper для короткого опису реєстрів
#     def reg_summary(title: str, data: Dict[str, Any]) -> str:
#         if not isinstance(data, dict):
#             has, cnt = _extract_list_and_count(data)
#             return f"{title}: {'є записи' if has else 'записів не знайдено'} (≈ {cnt})."

#         if "error" in data:
#             return f"{title}: помилка — {data.get('error')}."

#         has, cnt = _extract_list_and_count(data)
#         if has:
#             return f"{title}: знайдено {cnt} запис(ів)."
#         return f"{title}: записів не знайдено."

#     # ---------- 2. Реєстр корупціонерів ----------
#     corrupted = ys_corrupted_persons_by_name(full_name)
#     if isinstance(corrupted, dict) and "error" in corrupted:
#         lines.append(
#             f"null — {corrupted.get('error')}." #Реєстр корупціонерів (v1/corruptedPersons)
#         )
#     else:
#         has_c, cnt_c = _extract_list_and_count(corrupted)
#         if not has_c:
#             lines.append("Реєстр корупціонерів (v1/corruptedPersons): записів не знайдено.")
#         else:
#             lines.append(
#                 f"Реєстр корупціонерів (v1/corruptedPersons): знайдено {cnt_c} запис(ів)."
#             )

#     # ---------- 3. Боржники ФГВФО ----------
#     fgvfo = ys_fgvfo_debtors_by_name(full_name)
#     if isinstance(fgvfo, dict) and "error" in fgvfo:
#         lines.append(
#             f"null — {fgvfo.get('error')}, " #Боржники ФГВФО (v1/individualsFgvfoDebtors)
#             f"деталі: {fgvfo.get('details') or fgvfo.get('last_response')}"
#         )
#     else:
#         has_f, cnt_f = _extract_list_and_count(fgvfo)
#         if not has_f:
#             lines.append("Боржники ФГВФО: записів не знайдено.")
#         else:
#             lines.append(f"Боржники ФГВФО: знайдено {cnt_f} запис(ів).")

#     # ---------- 4. Реєстри СБУ ----------
#     ssu = ys_ssu_lists_by_name(full_name)
#     if isinstance(ssu, dict) and "error" in ssu:
#         lines.append(
#             f"null — {ssu.get('error')}." #Списки СБУ (v1/individualsSsuWantedAndTraitorPersons)
#         )
#     else:
#         persons = []
#         if isinstance(ssu, dict):
#             persons = (
#                 ssu.get("persons")
#                 or ssu.get("list")
#                 or ssu.get("results")
#                 or []
#             )
#         elif isinstance(ssu, list):
#             persons = ssu

#         if not persons:
#             lines.append("Списки СБУ: особу не знайдено в реєстрах.")
#         else:
#             lines.append(
#                 f"Списки СБУ: знайдено {len(persons)} запис(ів). Перші записи:"
#             )
#             for i, p in enumerate(persons[:3], start=1):
#                 status = p.get("status") or p.get("reason") or "статус не вказано"
#                 article = p.get("article") or p.get("Article")
#                 lines.append(
#                     f"  [{i}] {status}"
#                     + (f", стаття: {article}" if article else "")
#                 )

#     # ---------- 5. Судові справи ----------
#     courts = ys_court_cases_by_name(full_name)
#     if isinstance(courts, dict) and "error" in courts:
#         lines.append(
#             f"null — {courts.get('error')}." #Судові справи (v1/individualsCourtCasesToBeHeard): помилка
#         )
#     else:
#         cases = []
#         if isinstance(courts, dict):
#             cases = (
#                 courts.get("cases")
#                 or courts.get("list")
#                 or courts.get("results")
#                 or []
#             )
#         elif isinstance(courts, list):
#             cases = courts

#         if not cases:
#             lines.append("Судові справи, призначені до розгляду: не знайдено.")
#         else:
#             lines.append(
#                 f"Судові справи, призначені до розгляду: знайдено {len(cases)} справ(и). Перші:"
#             )
#             for i, c in enumerate(cases[:3], start=1):
#                 court_name = c.get("courtName") or c.get("court") or "суд не вказано"
#                 num = c.get("caseNumber") or c.get("number") or "номер не вказано"
#                 category = c.get("category") or c.get("subject") or ""
#                 lines.append(f"  [{i}] №{num}, {court_name}, {category}")
                

#     return "\n".join(lines)


# def get_mongo_collection():
#     """
#     Використовуємо існуючий MongoDB-клієнт і колекцію candidates_find.
#     Ця функція повертає об’єкт колекції, в яку ми будемо записувати результати перевірок.
#     """
#     # Якщо база ще не підключена — ініціалізуємо підключення
#     if mongo.db is None:
#         mongo.connect()

#     # Повертаємо саме колекцію candidates_find (db["candidates_find"])
#     return mongo.candidates_find


# def save_ipn_check_to_mongo(ipn: str, raw_data: Dict[str, Any], summary: str) -> None:
#     """
#     Зберегти результат перевірки по ІПН / ЄДРПОУ в MongoDB у колекцію candidates_find.

#     :param ipn: ІПН / ЄДРПОУ, за яким робилась перевірка
#     :param raw_data: сирі (повні) дані з YouScore (JSON-відповідь)
#     :param summary: підсумковий, вже сформатований текстовий звіт (для показу в адмінці)
#     """
#     # Отримуємо колекцію candidates_find
#     coll = get_mongo_collection()

#     # Формуємо документ, який буде збережений у MongoDB
#     doc = {
#         "type": "ipn_check",          # тип запису — перевірка по ІПН
#         "ipn": ipn,                   # сам ІПН / ЄДРПОУ
#         "created_at": datetime.utcnow(),  # час створення запису (UTC)
#         "summary": summary,           # красивий текстовий звіт для фронтенду
#         "raw": raw_data,              # повні сирі дані з API YouScore
#     }

#     # Вставляємо документ у колекцію
#     coll.insert_one(doc)


# def save_pib_check_to_mongo(full_name: str, raw_data: Dict[str, Any], summary: str) -> None:
#     """
#     Зберегти результат перевірки по ПІБ в MongoDB у колекцію candidates_find.

#     :param full_name: ПІБ кандидата (рядок типу "ПРІЗВИЩЕ ІМ'Я ПО-БАТЬКОВІ")
#     :param raw_data: словник з усіма сирими відповідями з різних реєстрів (корупція, СБУ, суди тощо)
#     :param summary: зведений текстовий звіт по кандидату (для відображення в адмінці)
#     """
#     # Отримуємо колекцію candidates_find
#     coll = get_mongo_collection()

#     # Формуємо документ для збереження
#     doc = {
#         "type": "pib_check",          # тип запису — перевірка по ПІБ
#         "full_name": full_name,       # повний ПІБ кандидата
#         "created_at": datetime.utcnow(),  # час створення запису
#         "summary": summary,           # красивий текстовий звіт по ПІБ
#         "raw": raw_data,              # всі сирі дані з різних реєстрів (YouScore)
#     }

#     # Зберігаємо документ в MongoDB
#     coll.insert_one(doc)




# # ============================================================
# #   CLI–інструмент
# # ============================================================

# def print_usage() -> None:
#     print("Використання:")
#     print("  python youscore_project.py ipn <ІПН/ЄДРПОУ>        # красивий звіт по субʼєкту")
#     print("  python youscore_project.py ipn_raw <ІПН/ЄДРПОУ>    # сирий JSON по субʼєкту")
#     print("  python youscore_project.py pib \"ПІБ повністю\"      # красивий звіт по ПІБ")
#     print("  python youscore_project.py pib_raw \"ПІБ\"           # сирі JSON з усіх ПІБ-реєстрів")
#     print("")
#     print("Приклади:")
#     print("  python youscore_project.py ipn 14360570")
#     print("  python youscore_project.py ipn_raw 14360570")
#     print("  python youscore_project.py pib \"МАРГАЧОВ ВЛАДИСЛАВ МИХАЙЛОВИЧ\"")
#     print("  python youscore_project.py pib_raw \"МАРГАЧОВ ВЛАДИСЛАВ МИХАЙЛОВИЧ\"")


# if __name__ == "__main__":
#     if len(sys.argv) < 3:
#         print("Помилка: недостатньо аргументів.\n")
#         print_usage()
#         sys.exit(1)

#     mode = sys.argv[1].lower()
#     value = sys.argv[2]

# if mode == "ipn":
#     data = search_youscore_by_ipn(value)
#     summary = build_youscore_subject_summary(data, ipn=value)
    
#     # 1) показати в консолі
#     print(summary)

#     # 2) зберегти в Mongo
#     try:
#         save_ipn_check_to_mongo(value, data, summary)
#     except Exception as e:
#         print("⚠️ Не вдалось зберегти в Mongo:", e)

#     sys.exit(0)
# elif mode == "pib":
#     # красивий текст (сумарний)
#     text = summarize_youscore_pib(value)
#     print(text)

#     # сирі дані з усіх ПІБ-реєстрів
#     raw = {
#         "nameUniqueness": ys_name_uniqueness(value),
#         "corruptedPersons": ys_corrupted_persons_by_name(value),
#         "fgvfoDebtors": ys_fgvfo_debtors_by_name(value),
#         "ssuLists": ys_ssu_lists_by_name(value),
#         "courtCases": ys_court_cases_by_name(value),
#     }

#     try:
#         save_pib_check_to_mongo(value, raw, text)
#     except Exception as e:
#         print("⚠️ Не вдалось зберегти в Mongo:", e)

#     sys.exit(0)

# elif mode == "pib_raw":
#     raw = {
#         "nameUniqueness": ys_name_uniqueness(value),
#         "corruptedPersons": ys_corrupted_persons_by_name(value),
#         "fgvfoDebtors": ys_fgvfo_debtors_by_name(value),
#         "ssuLists": ys_ssu_lists_by_name(value),
#         "courtCases": ys_court_cases_by_name(value),
#     }
#     print(json.dumps(raw, ensure_ascii=False, indent=2))
#     sys.exit(0)



