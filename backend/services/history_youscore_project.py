
    #     if mode == "ipn":
    #         data = search_youscore_by_ipn(value)
    #         summary = build_youscore_subject_summary(data, ipn=value)
    #         print(summary)
    #         sys.exit(0)

    #     elif mode == "ipn_raw":
    #         data = search_youscore_by_ipn(value)
    #         print(json.dumps(data, ensure_ascii=False, indent=2))
    #         sys.exit(0)

    #     elif mode == "pib":
    #         text = summarize_youscore_pib(value)
    #         print(text)
    #         sys.exit(0)

    #     elif mode == "pib_raw":
    #         raw = {
    #             "nameUniqueness": ys_name_uniqueness(value),
    #             "corruptedPersons": ys_corrupted_persons_by_name(value),
    #             "fgvfoDebtors": ys_fgvfo_debtors_by_name(value),
    #             "ssuLists": ys_ssu_lists_by_name(value),
    #             "courtCases": ys_court_cases_by_name(value),
    #         }
    #         print(json.dumps(raw, ensure_ascii=False, indent=2))
    #         sys.exit(0)

    #     else:
    #         print(f"Невідомий режим: {mode}\n")
    #         print_usage()
    #         sys.exit(1)

    # except Exception as e:
    #     print("Помилка:", e)
    #     sys.exit(1)



# import os
# import json
# import sys
# from typing import Any, Dict
# import time
# import requests
# from dotenv import load_dotenv
# from typing import List


# # -----------------------------
# #  LOAD .ENV
# # -----------------------------
# def load_env() -> None:
#     """Load backend/.env"""
#     base_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
#     env_path = os.path.join(base_dir, ".env")
#     if os.path.exists(env_path):
#         load_dotenv(env_path)


# def _get_base_and_key() -> tuple[str, str]:
#     """Отримати базовий URL та ключ з .env"""
#     load_env()
#     base_url = os.getenv("YOUSCORE_API_BASE", "https://api.youscore.com.ua")
#     api_key = os.getenv("YOUSCORE_API_KEY")

#     if not api_key:
#         raise RuntimeError("YOUSCORE_API_KEY не заданий у .env")

#     # прибираємо лишні шматки типу /swagger, /v1, /api
#     base_url = base_url.rstrip("/")
#     for extra in ("/swagger", "/api", "/v1"):
#         if base_url.endswith(extra):
#             base_url = base_url[: -len(extra)]

#     return base_url, api_key



# # ============================================================
# #   ПОШУК ПО ІПН / ЄДРПОУ
# #   GET /v1/usr/{contractorCode}
# #   Приклад з доки:
# #   https://api.youscore.com.ua/v1/usr/215607626077?showCurrentData=false&apiKey=...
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
#                 "error": "HTTP error from YouScore (no currentDataUrl)",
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
#                 "error": "HTTP error from YouScore (polling currentDataUrl)",
#                 "details": data2,
#             }

#         # якщо так і не дочекалися 200
#         return {
#             "http_status": 202,
#             "error": "Timeout waiting for YouScore currentDataUrl",
#             "details": last_data,
#         }

#     # --- всі інші випадки (4xx / 5xx / дивні відповіді) ---
#     return {
#         "http_status": resp.status_code,
#         "error": "HTTP error from YouScore",
#         "details": data,
#     }

# # def format_youscore_subject(data: Dict[str, Any]) -> str:
# #     """
# #     Коротке текстове резюме по контрагенту з відповіді YouScore /v1/usr/{code}
# #     Працює обережно: якщо якесь поле відсутнє – підставляє '—'.
# #     """

# #     if not isinstance(data, dict):
# #         return f"Неправильний формат відповіді: {type(data)}"

# #     # Базові поля (назви можуть відрізнятися – підлаштовуй під свій JSON)
# #     name = data.get("name") or data.get("fullName") or "—"
# #     code = data.get("code") or data.get("edrpou") or data.get("ipn") or "—"
# #     status = data.get("status") or "—"

# #     # Адреса (часто лежить окремим об’єктом)
# #     addr = data.get("addressParts") or {}
# #     country = addr.get("country", "")
# #     region = addr.get("region", "")
# #     district = addr.get("district", "")
# #     city = addr.get("city", "")
# #     street = addr.get("street", "")
# #     building = addr.get("building", "")

# #     address_str = ", ".join(
# #         part for part in [country, region, district, city, street, building] if part
# #     ) or "—"

# #     # Дати
# #     reg_date = data.get("registrationDate") or "—"
# #     term_date = data.get("terminationDate") or "—"

# #     # Основний вид діяльності
# #     main_ea = data.get("mainEconomicActivity") or {}
# #     ea_code = main_ea.get("code") or "—"
# #     ea_desc = main_ea.get("description") or "—"

# #     lines = [
# #         "============================",
# #         "  РЕЗЮМЕ КОНТРАГЕНТА (YouScore)",
# #         "============================",
# #         f"Назва        : {name}",
# #         f"Код (ЄДРПОУ) : {code}",
# #         f"Статус       : {status}",
# #         "",
# #         f"Адреса       : {address_str}",
# #         "",
# #         f"Дата реєстрації       : {reg_date}",
# #         f"Дата припинення       : {term_date}",
# #         "",
# #         f"Осн. вид діяльності   : {ea_code} — {ea_desc}",
# #         "",
# #         "------- Інші поля у JSON ------",
# #     ]

# #     return "\n".join(lines)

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
#         return f"Неочікуваний формат відповіді від YouScore (очікувався JSON-обʼєкт, а отримано {type(data)})."

#     # ---- БАЗОВІ ПОЛЯ ----
#     name = data.get("name") or data.get("fullName") or data.get("shortName")
#     code = data.get("code") or data.get("edrpou") or data.get("contractorCode") or ipn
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
# #   ПОШУК ПО ПІБ
# #   1) GET /v1/individualsFullNameInfo?LastName&FirstName&MiddleName&apiKey
# #   2) GET /v1/individualsFullNameInfo/{resultId}?apiKey
# # ============================================================
# # def search_youscore_by_pib(
# #     full_name: str,
# #     timeout: float = 10.0,
# #     poll_delay: float = 1.0,
# # ) -> Dict[str, Any]:
# #     """
# #     Пошук фізичної особи за ПІБ через YouScore (асинхронна модель resultId).

# #     full_name: "ПРІЗВИЩЕ ІМ'Я ПО-БАТЬКОВІ" або "ПРІЗВИЩЕ ІМ'Я"
# #     """
# #     parts = full_name.strip().split()
# #     if len(parts) < 2:
# #         raise RuntimeError("Потрібно мінімум Прізвище + Ім’я (\"ПРІЗВИЩЕ ІМ'Я\")")

# #     last_name = parts[0]
# #     first_name = parts[1]
# #     middle_name = parts[2] if len(parts) >= 3 else ""

# #     base_url, api_key = _get_base_and_key()

# #     # --- 1. Стартовий async-запит ---
# #     url_start = f"{base_url}/v1/individualsFullNameInfo"

# #     params = {
# #         "LastName": last_name,
# #         "FirstName": first_name,
# #         "MiddleName": middle_name,
# #         "apiKey": api_key,
# #     }

# #     resp = requests.get(url_start, params=params, timeout=timeout)
# #     resp.raise_for_status()

# #     try:
# #         start_data = resp.json()
# #     except ValueError:
# #         return {"error": "Invalid JSON", "text": resp.text}

# #     # Очікуємо resultId
# #     if not isinstance(start_data, dict) or "resultId" not in start_data:
# #         return {"error": "resultId not found", "response": start_data}

# #     result_id = start_data["resultId"]

# #     # --- 2. Невелика затримка, щоб результат встиг підготуватись ---
# #     time.sleep(poll_delay)

# #     # --- 3. Отримання результату ---
# #     url_result = f"{base_url}/v1/individualsFullNameInfo/{result_id}"
# #     params_result = {"apiKey": api_key}

# #     resp2 = requests.get(url_result, params=params_result, timeout=timeout)
# #     resp2.raise_for_status()

# #     try:
# #         data = resp2.json()
# #     except ValueError:
# #         return {"error": "Invalid JSON", "text": resp2.text}

# #     if isinstance(data, dict) and ("error" in data or "message" in data):
# #         raise RuntimeError(f"YouScore API error: {data}")

# #     return data

# def search_youscore_by_pib(
#     full_name: str,
#     timeout: float = 10.0,
#     poll_delay: float = 1.0,
#     max_attempts: int = 5,
# ) -> Dict[str, Any]:
#     """
#     Пошук фізичної особи за ПІБ через YouScore (асинхронна модель resultUrl).

#     full_name: "ПРІЗВИЩЕ ІМ'Я ПО-БАТЬКОВІ" або "ПРІЗВИЩЕ ІМ'Я"
#     """
#     parts = full_name.strip().split()
#     if len(parts) < 2:
#         raise RuntimeError("Потрібно мінімум Прізвище + Ім’я (\"ПРІЗВИЩЕ ІМ'Я\")")

#     last_name = parts[0]
#     first_name = parts[1]
#     middle_name = parts[2] if len(parts) >= 3 else ""

#     base_url, api_key = _get_base_and_key()

#     # --- 1. Стартовий async-запит ---
#     url_start = f"{base_url}/v1/individualsFullNameInfo"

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
#         return {"error": "Invalid JSON", "text": resp.text}

#     # Очікуємо або resultUrl, або resultId
#     result_url = None

#     if isinstance(start_data, dict):
#         if "resultUrl" in start_data:
#             result_url = start_data["resultUrl"]
#         elif "resultId" in start_data:
#             rid = start_data["resultId"]
#             result_url = f"{base_url}/v1/individualsFullNameInfo/{rid}"

#     if not result_url:
#         return {"error": "resultUrl / resultId not found", "response": start_data}

#     # --- 2. Полінг resultUrl поки статус не "Update in progress" ---
#     last_data: Dict[str, Any] = {}

#     for _ in range(max_attempts):
#         resp2 = requests.get(
#             result_url,
#             params={"apiKey": api_key},
#             timeout=timeout,
#         )

#         try:
#             data = resp2.json()
#         except ValueError:
#             return {"error": "Invalid JSON", "text": resp2.text}

#         last_data = data

#         # якщо ще оновлюється — чекаємо і пробуємо ще
#         if isinstance(data, dict) and data.get("status") == "Update in progress":
#             time.sleep(poll_delay)
#             continue

#         # якщо прилетіла помилка від YouScore
#         if isinstance(data, dict) and ("error" in data or "message" in data):
#             return {"error": "YouScore API error", "details": data}

#         return data

#     # якщо після max_attempts нічого нормального не прийшло
#     return {
#         "error": "Timeout waiting for YouScore result",
#         "last_response": last_data,
#     }


# def build_youscore_person_summary(data: Dict[str, Any], full_name: str) -> str:
#     """
#     Короткий звіт по результату individualsFullNameInfo (оцінка ПІБ).
#     """
#     # якщо це помилка від search_youscore_by_pib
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
#         return f"Неочікуваний формат відповіді від YouScore (очікувався JSON-обʼєкт, отримано {type(data)})."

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
#     }.get(status_code, "Невідомий статус (код " + str(status_code) + ")" if status_code is not None else "Статус не вказаний")

#     lines: list[str] = []
#     lines.append("=== YOUSCORE: ОЦІНКА ПІБ ===")
#     lines.append(f"ПІБ запиту: {full_name}")
#     lines.append("")

#     lines.append("1) ЗАГАЛЬНИЙ ПОКАЗНИК ЗБІГУ")
#     lines.append(f"   Статус збігу (namesakeCoincidenceStatus): {status_code} — {status_text}")
#     if value is not None:
#         lines.append(f"   Оціночний коефіцієнт (value): {value:.2f}")
#     if unknown_ua is not None:
#         lines.append(f"   Частка невизначеності по Україні (unknownUaStat): {unknown_ua:.2f}")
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

# # ============================================================
# #   CLI–інструмент (аналог clarity_project.py)
# # ============================================================
# def print_usage() -> None:
#     print("Використання:")
#     print("  python youscore_project.py ipn <ІПН/ЄДРПОУ>        # красивий звіт по субʼєкту")
#     print("  python youscore_project.py ipn_raw <ІПН/ЄДРПОУ>    # сирий JSON по субʼєкту")
#     print("  python youscore_project.py pib \"ПІБ повністю\"      # красивий звіт по ПІБ")
#     print("  python youscore_project.py pib_raw \"ПІБ\"           # сирий JSON по ПІБ")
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

#     try:
#         if mode == "ipn":
#             data = search_youscore_by_ipn(value)
#             summary = build_youscore_subject_summary(data, ipn=value)
#             print(summary)

#         elif mode == "ipn_raw":
#             data = search_youscore_by_ipn(value)
#             print(json.dumps(data, ensure_ascii=False, indent=2))

#         elif mode == "pib":
#             data = search_youscore_by_pib(value)
#             summary = build_youscore_person_summary(data, full_name=value)
#             print(summary)

#         elif mode == "pib_raw":
#             data = search_youscore_by_pib(value)
#             print(json.dumps(data, ensure_ascii=False, indent=2))

#         else:
#             print(f"Невідомий режим: {mode}\n")
#             print_usage()
#             sys.exit(1)

#     except Exception as e:
#         print("Помилка:", e)
#         sys.exit(1)