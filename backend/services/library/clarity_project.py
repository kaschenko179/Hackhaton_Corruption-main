from __future__ import annotations
import os
import sys
import requests
from dotenv import find_dotenv, load_dotenv
from typing import Any, Dict, List, Optional
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from backend.model import CandidateSerch

# ================== ЗАГАЛЬНІ НАЛАШТУВАННЯ ==================

def load_env() -> None:
    """Завантажити backend/.env (або інший .env на рівень вище цього файлу)."""
    base_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".." ))
    env_path = os.path.join(base_dir, ".env")
    if os.path.exists(env_path):
        load_dotenv(env_path)


def _get_base_and_key() -> tuple[str, str]:
    """Отримати базовий URL та ключ Clarity з .env."""
    load_env()
    base_url = os.getenv("CLARITY_API_BASE", "https://clarity-project.info/api")
    api_key = os.getenv("CLARITY_API_KEY")

    if not api_key:
        raise RuntimeError("CLARITY_API_KEY не заданий у .env")

    return base_url, api_key


# ================== ОКРЕМІ ВИКЛИКИ API ==================


def search_clarity_edr_info(edrpou: str, timeout: float = 10.0) -> Dict[str, Any]:
    """
    edr.info/{edrpou} — інформація про юрособу / ФОП.
    """
    base_url, api_key = _get_base_and_key()

    url = f"{base_url}/edr.info/{edrpou}"
    params = {"key": api_key}

    resp = requests.get(url, params=params, timeout=timeout)
    resp.raise_for_status()

    data = resp.json()
    if isinstance(data, dict) and "error" in data:
        err = data["error"]
        raise RuntimeError(f"Clarity API error {err.get('code')}: {err.get('text')}")
    return data


def search_clarity_tax_info(code: str, timeout: float = 10.0) -> Dict[str, Any]:
    """
    tax.info/{code} — інформація про платника податків
    code = ЄДРПОУ (юрособа) або РНОКПП (ФОП).
    """
    base_url, api_key = _get_base_and_key()

    url = f"{base_url}/tax.info/{code}"
    params = {"key": api_key}

    resp = requests.get(url, params=params, timeout=timeout)

    try:
        data = resp.json()
    except ValueError:
        data = resp.text

    return {
        "status_code": resp.status_code,
        "data": data,
    }


def search_clarity_by_pib(full_name: str, limit: int = 10, timeout: float = 10.0) -> Dict[str, Any]:
    """
    persons.search?q=ПІБ — пошук фізичних осіб за ПІБ.
    """
    base_url, api_key = _get_base_and_key()

    url = f"{base_url}/persons.search"
    params = {"key": api_key, "q": full_name, "limit": limit}

    resp = requests.get(url, params=params, timeout=timeout)
    resp.raise_for_status()

    data = resp.json()
    if isinstance(data, dict) and "error" in data:
        err = data["error"]
        raise RuntimeError(f"Clarity API error {err.get('code')}: {err.get('text')}")
    return data


def search_clarity_person_info(person_hash: str, timeout: float = 10.0) -> Dict[str, Any]:
    """
    persons.info/{hash} — детальна інформація про фізичну особу.
    """
    base_url, api_key = _get_base_and_key()

    url = f"{base_url}/persons.info/{person_hash}"
    params = {"key": api_key}

    resp = requests.get(url, params=params, timeout=timeout)

    try:
        data = resp.json()
    except ValueError:
        data = resp.text

    return {
        "status_code": resp.status_code,
        "data": data,
    }


def search_clarity_passport(passport_number: str, timeout: float = 10.0) -> Dict[str, Any]:
    """
    passport.check?passport=... — перевірка паспорта / ID-картки на викрадення/недійсність.
    """
    base_url, api_key = _get_base_and_key()

    url = f"{base_url}/passport.check"
    params = {
        "key": api_key,
        "passport": passport_number,
    }

    resp = requests.get(url, params=params, timeout=timeout)

    try:
        data = resp.json()
    except ValueError:
        data = resp.text

    return {
        "status_code": resp.status_code,
        "data": data,
    }


# ================== АНАЛІТИКА persons.info ==================

def build_risk_summary(info_data: Dict[str, Any], person_hash: str) -> Dict[str, Any]:
    """
    Будує структурований JSON-ризик-профіль (а не текстовий).
    На основі persons.info: корупція, борги, провадження, розшук, бізнес-ролі, декларації тощо.
    """

    if not isinstance(info_data, dict):
        return {
            "ok": False,
            "error": "Дані persons.info мають неочікуваний формат.",
        }

    persons_map = info_data.get("list") or {}
    person = persons_map.get(person_hash) or {}

    edrs = person.get("edrs") or {}
    decls = person.get("declarations") or []
    other = person.get("otherpersons") or []
    debt = person.get("debtInfo") or {}
    sec = person.get("securityInfo") or {}
    corrupt = person.get("corrupt") or []

    # --- EDР-ролі ---
    founders = edrs.get("founder") or []
    directors = edrs.get("director") or []
    signers = edrs.get("signer") or []
    work_places = edrs.get("work-place") or []

    prozorro_roles = [
        e for e in (founders + directors + signers)
        if e.get("InProzorro")
    ]

    # --- Інші реєстри ---
    fg_debtors = [o for o in other if o.get("type") == "fg-debtor" and o.get("actual")]
    deputy_helpers = [o for o in other if o.get("type") == "deputy-helper" and o.get("actual")]

    # --- Виконавчі провадження ---
    erb_list = debt.get("erb") or []
    active_erb = [e for e in erb_list if str(e.get("is_actual")) == "1"]

    # --- Розшук / безвісти зниклі ---
    wanted_list = (sec or {}).get("wanted") or []
    active_wanted = [w for w in wanted_list if str(w.get("Actual")) == "1"]

    # ---------- 1. Корупційні / кримінальні вироки ----------
    corruption_block: Dict[str, Any] = {
        "found_count": len(corrupt),
        "has_corruption": bool(corrupt),
        "first_case": None,
    }
    if corrupt:
        first = corrupt[0]
        corruption_block["first_case"] = {
            "offense_name": first.get("OffenseName") or first.get("offenseName"),
            "court": first.get("CourtName") or first.get("courtName"),
            "punishment": first.get("PunishmentType") or first.get("punishmentType"),
        }

    # ---------- 2. Боржник ФГВФО ----------
    fg_block: Dict[str, Any] = {
        "is_debtor": bool(fg_debtors),
        "bank": None,
        "debt_sum": None,
    }
    if fg_debtors:
        d = fg_debtors[0]
        ddata = d.get("data") or {}
        fg_block["bank"] = ddata.get("Bank")
        fg_block["debt_sum"] = ddata.get("Debt")

    # ---------- 3. Виконавчі провадження ----------
    erb_categories: Dict[str, int] = {}
    for e in erb_list:
        cat = e.get("category") or "невідомо"
        erb_categories[cat] = erb_categories.get(cat, 0) + 1

    erb_block: Dict[str, Any] = {
        "total": len(erb_list),
        "active": len(active_erb),
        "by_category": erb_categories,
    }

    # ---------- 4. Розшук / безвісти зниклі ----------
    wanted_block: Dict[str, Any] = {
        "total": len(wanted_list),
        "active": len(active_wanted),
        "active_sample": None,
    }
    if active_wanted:
        w = active_wanted[0]
        wanted_block["active_sample"] = {
            "category": w.get("Category"),
            "article": w.get("Article"),
            "lost_date": w.get("LostDate"),
            "lost_place": w.get("LostPlace"),
        }

    # ---------- 5. Помічник депутата ----------
    deputies: List[str] = []
    for h in deputy_helpers:
        ddata = h.get("data") or {}
        if ddata.get("Deputy"):
            deputies.append(ddata["Deputy"])

    deputy_block: Dict[str, Any] = {
        "is_helper": bool(deputy_helpers),
        "deputies": deputies[:3],
    }

    # ---------- 6. Бізнес-ролі ----------
    total_roles = len(founders) + len(directors) + len(signers)
    business_block: Dict[str, Any] = {
        "total_roles": total_roles,
        "founder_count": len(founders),
        "director_count": len(directors),
        "signer_count": len(signers),
        "prozorro_related_count": len(prozorro_roles),
    }

    # ---------- 7. Місця роботи (з ЄДР) ----------
    work_names = {e.get("EdrName") for e in work_places if e.get("EdrName")}
    work_block: Dict[str, Any] = {
        "last_work_places": list(work_names)[:4],
    }

    # ---------- 8. Декларації НАЗК ----------
    decl_list: List[Dict[str, Any]] = []
    if decls:
        def get_year(d: Dict[str, Any]) -> int:
            try:
                return int(d.get("DeclarationYear") or 0)
            except Exception:
                return 0

        decls_sorted = sorted(decls, key=get_year, reverse=True)
        for d in decls_sorted[:3]:
            decl_list.append(
                {
                    "year": d.get("DeclarationYear"),
                    "work_post": d.get("WorkPost") or "посада не вказана",
                    "work_place": d.get("WorkPlace") or "орган не вказано",
                }
            )

    decl_block: Dict[str, Any] = {
        "total": len(decls),
        "latest": decl_list,
    }

    # ---------- Фінальна структура ----------
    return {
        "ok": True,
        "person_hash": person_hash,
        "corruption": corruption_block,
        "fg_debtor": fg_block,
        "executive_proceedings": erb_block,
        "wanted": wanted_block,
        "deputy_helper": deputy_block,
        "business_roles": business_block,
        "work_places": work_block,
        "declarations": decl_block,
    }

def full_person_flow(
    full_name: str,
    ipn: Optional[str] = None,
    edrpou: Optional[str] = None,
    passport_number: Optional[str] = None,
) -> Dict[str, Any]:
    """
    FULL-пошук (без інтерактиву, повертає структурований JSON):

      1) persons.search по ПІБ → список знайдених осіб.
      2) Автоматично обираємо першого (або None, якщо нема).
      3) persons.info по hash → будуємо risk_profile (build_risk_summary).
      4) Якщо є ipn → tax.info.
      5) Якщо є edrpou → edr.info.
      6) Якщо є passport_number → passport.check.

    На виході: Dict з усіма блоками даних.
    """

    # ---------- 1. Пошук по ПІБ ----------
    try:
        search_res = search_clarity_by_pib(full_name, limit=20)
    except Exception as e:
        # Якщо навіть persons.search упало — повертаємо помилку
        return {
            "ok": False,
            "error": "persons_search_error",
            "message": f"Помилка запиту persons.search: {e}",
            "query": {
                "full_name": full_name,
                "ipn": ipn,
                "edrpou": edrpou,
                "passport_number": passport_number,
            },
        }

    persons_list: List[Dict[str, Any]] = search_res.get("list") or []

    if not persons_list:
        return {
            "ok": False,
            "error": "not_found",
            "message": f"Нічого не знайдено для ПІБ: {full_name}",
            "query": {
                "full_name": full_name,
                "ipn": ipn,
                "edrpou": edrpou,
                "passport_number": passport_number,
            },
            "persons_search": search_res,
        }

    # ---------- 1.1 Обираємо першого збіга ----------
    main_person = persons_list[0]
    chosen_idx = 1

    person_hash = main_person.get("hash")
    person_name = main_person.get("name")
    person_source = main_person.get("source")

    # ---------- 2. persons.info по hash ----------
    try:
        info_res = search_clarity_person_info(person_hash)
        info_data = info_res.get("data", {})
    except Exception as e:
        info_res = {"error": f"Помилка persons.info: {e}"}
        info_data = {}

    # ---------- 3. Побудова JSON-ризик-профілю ----------
    risk_profile = build_risk_summary(info_data, person_hash)

    # ---------- 4. tax.info ----------
    tax_res: Optional[Dict[str, Any]] = None
    if ipn and ipn != "-":
        try:
            tax_res = search_clarity_tax_info(ipn)
        except Exception as e:
            tax_res = {
                "error": f"Помилка tax.info: {e}",
            }

    # ---------- 5. edr.info ----------
    edr_res: Optional[Dict[str, Any]] = None
    if edrpou and edrpou != "-":
        try:
            edr_res = search_clarity_edr_info(edrpou)
        except Exception as e:
            edr_res = {
                "error": f"Помилка edr.info: {e}",
            }

    # ---------- 6. passport.check ----------
    passport_res: Optional[Dict[str, Any]] = None
    if passport_number and passport_number != "-":
        try:
            passport_res = search_clarity_passport(passport_number)
        except Exception as e:
            passport_res = {
                "error": f"Помилка passport.check: {e}",
            }

    # ---------- 7. Фінальний JSON ----------
    return {
        "ok": True,
        "query": {
            "full_name": full_name,
            "ipn": ipn,
            "edrpou": edrpou,
            "passport_number": passport_number,
        },
        "persons_search": {
            "raw": search_res,
            "total_found": len(persons_list),
            "chosen_index": chosen_idx,
            "chosen_person": {
                "hash": person_hash,
                "name": person_name,
                "source": person_source,
            },
        },
        "person_info": info_res,         # сирі дані persons.info
        "risk_profile": risk_profile,    # наш структурований JSON
        "tax_info": tax_res,             # може бути None або dict з error
        "edr_info": edr_res,             # може бути None
        "passport_check": passport_res,  # може бути None
    }

# def build_risk_summary(info_data: Dict[str, Any], person_hash: str) -> str:
#     """
#     Будує короткий ризик-профіль (корупція / борги / зв'язки)
#     на основі повної відповіді persons.info.
#     """
#     if not isinstance(info_data, dict):
#         return "Дані persons.info мають неочікуваний формат – не вдалось побудувати ризик-профіль."

#     persons_map = info_data.get("list") or {}
#     person = persons_map.get(person_hash) or {}

#     edrs = person.get("edrs") or {}
#     decls = person.get("declarations") or []
#     other = person.get("otherpersons") or []
#     debt = person.get("debtInfo") or {}
#     sec = person.get("securityInfo") or {}
#     corrupt = person.get("corrupt") or []

#     # --- EDР-ролі ---
#     founders = edrs.get("founder") or []
#     directors = edrs.get("director") or []
#     signers = edrs.get("signer") or []
#     work_places = edrs.get("work-place") or []

#     prozorro_roles = [
#         e for e in (founders + directors + signers)
#         if e.get("InProzorro")
#     ]

#     # --- Інші реєстри (ФГВФО, помічник депутата) ---
#     fg_debtors = [o for o in other if o.get("type") == "fg-debtor" and o.get("actual")]
#     deputy_helpers = [o for o in other if o.get("type") == "deputy-helper" and o.get("actual")]

#     # --- Виконавчі провадження ---
#     erb_list = debt.get("erb") or []
#     active_erb = [e for e in erb_list if str(e.get("is_actual")) == "1"]

#     # --- Розшук / зниклі ---
#     wanted_list = (sec or {}).get("wanted") or []
#     active_wanted = [w for w in wanted_list if str(w.get("Actual")) == "1"]

#     lines: list[str] = []
#     lines.append("=== КОРОТКИЙ РИЗИК-ПРОФІЛЬ ===")

#     # 1. Корупційні / кримінальні вироки
#     if corrupt:
#         lines.append(f"⚠️ Корупційні / кримінальні вироки: {len(corrupt)} запис(и).")
#         first = corrupt[0]
#         off_name = first.get("OffenseName") or first.get("offenseName")
#         court = first.get("CourtName") or first.get("courtName")
#         pun = first.get("PunishmentType") or first.get("punishmentType")
#         if off_name or court or pun:
#             lines.append(
#                 f"   Перша справа: {off_name or 'без назви'}, суд: {court or '—'}, "
#                 f"покарання: {pun or '—'}."
#             )
#     else:
#         lines.append("✅ Корупційні / кримінальні вироки: не знайдено у persons.info.")

#     # 2. Боржник ФГВФО
#     if fg_debtors:
#         d = fg_debtors[0]
#         ddata = d.get("data") or {}
#         bank = ddata.get("Bank")
#         debt_sum = ddata.get("Debt")
#         lines.append(
#             f"⚠️ Боржник ФГВФО: так (банк: {bank or 'невідомий'}, борг: {debt_sum or '—'})."
#         )
#     else:
#         lines.append("✅ Боржник ФГВФО: немає даних.")

#     # 3. Виконавчі провадження
#     if erb_list:
#         lines.append(
#             f"⚖️ Виконавчі провадження (ERB): всього {len(erb_list)}, "
#             f"з них актуальних {len(active_erb)}."
#         )
#         cats: Dict[str, int] = {}
#         for e in erb_list:
#             cat = e.get("category") or "невідомо"
#             cats[cat] = cats.get(cat, 0) + 1
#         top_cats = list(cats.items())[:3]
#         cat_str = "; ".join(f"{c} — {n}" for c, n in top_cats)
#         lines.append(f"   Категорії: {cat_str}.")
#     else:
#         lines.append("✅ Виконавчі провадження (ERB): не знайдено.")

#     # 4. Розшук / безвісти зниклі
#     if wanted_list:
#         lines.append(
#             f"🚨 Розшук / безвісти зниклі (МВС): всього {len(wanted_list)}, "
#             f"актуальних {len(active_wanted)}."
#         )
#         if active_wanted:
#             w = active_wanted[0]
#             cat = w.get("Category")
#             article = w.get("Article")
#             lostdate = w.get("LostDate")
#             lostplace = w.get("LostPlace")
#             lines.append(
#                 f"   Актуальний запис: {cat or '—'}, ст. {article or '—'}, "
#                 f"дата: {lostdate or '—'}, місце: {lostplace or '—'}."
#             )
#     else:
#         lines.append("✅ Розшук / безвісти зниклі: не знайдено записів.")

#     # 5. Помічник депутата
#     if deputy_helpers:
#         deps = [(h.get("data") or {}).get("Deputy") for h in deputy_helpers]
#         deps = [d for d in deps if d]
#         deps_str = "; ".join(deps[:3]) if deps else "—"
#         lines.append(f"🏛️ Помічник депутата: так (депутати: {deps_str}).")
#     else:
#         lines.append("ℹ️ Помічника депутата в реєстрах не виявлено.")

#     # 6. Бізнес-ролі
#     total_roles = len(founders) + len(directors) + len(signers)
#     if total_roles:
#         lines.append(
#             f"🏢 Бізнес-ролі в ЄДР: {total_roles} "
#             f"(засновник: {len(founders)}, директор: {len(directors)}, підписант: {len(signers)})."
#         )
#         if prozorro_roles:
#             lines.append(
#                 f"   З них компаній, повʼязаних із Prozorro: {len(prozorro_roles)}."
#             )
#     else:
#         lines.append(
#             "ℹ️ Бізнес-ролі (засновник/директор/підписант) в ЄДР не знайдено."
#         )

#     # 7. Місця роботи (з ЄДР)
#     if work_places:
#         names = {e.get("EdrName") for e in work_places if e.get("EdrName")}
#         sample = list(names)[:4]
#         lines.append("💼 Місця роботи з ЄДР (останні відомі):")
#         for n in sample:
#             lines.append(f"   • {n}")
#     else:
#         lines.append("ℹ️ Місця роботи в ЄДР не вказані.")

#     # 8. Останні декларації НАЗК
#     if decls:
#         def get_year(d: Dict[str, Any]) -> int:
#             try:
#                 return int(d.get("DeclarationYear") or 0)
#             except Exception:
#                 return 0

#         decls_sorted = sorted(decls, key=get_year, reverse=True)
#         lines.append("\n📑 Останні декларації (НАЗК):")
#         for d in decls_sorted[:3]:
#             lines.append(
#                 f"   {d.get('DeclarationYear')} — "
#                 f"{d.get('WorkPost') or 'посада не вказана'}, "
#                 f"{d.get('WorkPlace') or 'орган не вказано'}"
#             )
#     else:
#         lines.append("\n📑 Декларації НАЗК: не знайдено.")

#     return "\n".join(lines)



# ================== КОМБІНОВАНИЙ ПОШУК FULL ==================


# def full_person_flow(
#     full_name: str,
#     ipn: Optional[str] = None,
#     edrpou: Optional[str] = None,
#     passport_number: Optional[str] = None,
# ) -> str:
#     """
#     FULL-пошук (інтерактивний вибір особи):

#       1) persons.search по ПІБ → показує список знайдених осіб.
#       2) Користувач вибирає номер (1..N) → беремо hash вибраної особи.
#       3) persons.info по hash → будуємо ризик-профіль.
#       4) Якщо передано ipn → tax.info.
#       5) Якщо передано edrpou → edr.info.
#       6) Якщо передано passport_number → passport.check.
#     """

#     # 1. Пошук по ПІБ
#     search_res = search_clarity_by_pib(full_name, limit=20)
#     persons_list = search_res.get("list") or []

#     if not persons_list:
#         return f"🔎 Нічого не знайдено для ПІБ: {full_name}"

#     # 1.1 Показуємо список кандидатів
#     print("=== РЕЗУЛЬТАТИ ПОШУКУ persons.search ===")
#     for idx, p in enumerate(persons_list, start=1):
#         name = p.get("name")
#         source = p.get("source")
#         phash = p.get("hash")
#         print(f"[{idx}] {name} (source: {source}, hash: {phash})")

#     # 1.2 Вибір користувачем
#     if len(persons_list) == 1:
#         chosen_idx = 1
#         print("\nЗнайдено лише один збіг — обрано [1] автоматично.")
#     else:
#         while True:
#             choice = input(f"\nОберіть номер особи (1..{len(persons_list)}) або Enter для [1]: ").strip()
#             if choice == "":
#                 chosen_idx = 1
#                 break
#             if not choice.isdigit():
#                 print("❌ Введіть число або Enter.")
#                 continue
#             chosen_idx = int(choice)
#             if not (1 <= chosen_idx <= len(persons_list)):
#                 print("❌ Невірний номер, спробуйте ще раз.")
#                 continue
#             break

#     main_person = persons_list[chosen_idx - 1]
#     person_hash = main_person.get("hash")
#     person_name = main_person.get("name")
#     person_source = main_person.get("source")

#     # 2. Детальна інформація по hash (persons.info)
#     info_res = search_clarity_person_info(person_hash)
#     info_data = info_res.get("data", {})

#     # 3. Побудова ризик-профілю
#     risk_block = build_risk_summary(info_data, person_hash)

#     # 4. Податкова інформація (tax.info)
#     tax_block = ""
#     if ipn and ipn != "-":
#         tax_res = search_clarity_tax_info(ipn)
#         tax_status = tax_res.get("status_code")
#         tax_data = tax_res.get("data")

#         tax_block = "\n\n=== Податкова інформація (tax.info) ===\n"
#         tax_block += f"HTTP статус: {tax_status}\n"
#         if isinstance(tax_data, dict):
#             single_tax = tax_data.get("single_tax")
#             vat = tax_data.get("vat")
#             non_profit = tax_data.get("non_profit")

#             if single_tax:
#                 tax_block += (
#                     f"- Єдиний податок: група {single_tax.get('group')}, "
#                     f"ставка {single_tax.get('rate')}\n"
#                 )
#                 tax_block += (
#                     f"  Реєстрація на спрощеній системі: "
#                     f"{single_tax.get('reg_date')}\n"
#                 )
#             if vat:
#                 tax_block += (
#                     f"- ПДВ: ІПН {vat.get('vat_number')}, "
#                     f"дата реєстрації {vat.get('reg_date')}\n"
#                 )
#             if non_profit:
#                 tax_block += (
#                     f"- Неприбутковість: код {non_profit.get('non_profit_code')}, "
#                     f"назва {non_profit.get('non_profit_code_name')}\n"
#                 )
#         else:
#             tax_block += f"Сирі дані: {tax_data}\n"

#     # 5. Інформація з ЄДР (edr.info)
#     edr_block = ""
#     if edrpou and edrpou != "-":
#         try:
#             edr_res = search_clarity_edr_info(edrpou)
#             edr_name = edr_res.get("name")
#             edr_code = edr_res.get("edr")
#             edr_address = edr_res.get("address")

#             edr_block = "\n\n=== Інформація з ЄДР (edr.info) ===\n"
#             edr_block += f"Код ЄДРПОУ: {edr_code}\n"
#             edr_block += f"Назва: {edr_name}\n"
#             edr_block += f"Адреса: {edr_address}\n"
#         except Exception as e:
#             edr_block = (
#                 "\n\n=== Інформація з ЄДР (edr.info) ===\n"
#                 f"Помилка: {e}\n"
#             )

#     # 6. Перевірка паспорта (passport.check)
#     passport_block = ""
#     if passport_number and passport_number != "-":
#         pass_res = search_clarity_passport(passport_number)
#         pass_status = pass_res.get("status_code")
#         pass_data = pass_res.get("data")

#         passport_block = "\n\n=== Перевірка паспорта (passport.check) ===\n"
#         passport_block += f"HTTP статус: {pass_status}\n"

#         if isinstance(pass_data, dict):
#             results = pass_data.get("results") or []
#             if not results:
#                 passport_block += (
#                     "Паспорт/ID НЕ знайдено серед викрадених/недійсних/втрачених.\n"
#                 )
#             else:
#                 passport_block += "ЗНАЙДЕНО ЗАПИСИ:\n"
#                 for i, rec in enumerate(results, start=1):
#                     passport_block += (
#                         f"\n[{i}] {rec.get('doc_type')} — {rec.get('reason')}\n"
#                     )
#                     passport_block += f"  Номер: {rec.get('number')}\n"
#                     passport_block += (
#                         f"  Дата внесення: {rec.get('created_at')}\n"
#                     )
#                     if rec.get("department"):
#                         passport_block += (
#                             f"  Орган: {rec.get('department')}\n"
#                         )
#         else:
#             passport_block += f"Сирі дані: {pass_data}\n"

#     # 7. Формуємо підсумковий текст
#     lines: list[str] = []

#     lines.append("=== РЕЗУЛЬТАТ FULL-ПОШУКУ ===")
#     lines.append(f"Запит ПІБ: {full_name}")
#     lines.append(
#         f"Обраний збіг: {person_name} (source: {person_source}, hash: {person_hash})"
#     )
#     lines.append(f"Всього збігів у persons.search: {len(persons_list)}, обрано №{chosen_idx}")
#     lines.append("")  # порожній рядок

#     lines.append(risk_block)  # короткий ризик-профіль

#     if tax_block:
#         lines.append(tax_block)
#     if edr_block:
#         lines.append(edr_block)
#     if passport_block:
#         lines.append(passport_block)

#     return "\n".join(lines)


# # ================== CLI / ТЕРМІНАЛ ==================


# def print_usage() -> None:
#     print("Використання:")
#     print("  python clarity_project.py edr <ЄДРПОУ>")
#     print("  python clarity_project.py pib \"ПІБ повністю\"")
#     print("  python clarity_project.py tax <ЄДРПОУ_чи_РНОКПП>")
#     print("  python clarity_project.py info <hash>")
#     print("  python clarity_project.py pass <номер_паспорта_або_ID>")
#     print("  python clarity_project.py full \"ПІБ\" [ІПН/РНОКПП] [ЄДРПОУ] [ПАСПОРТ]")
#     print("")
#     print("Приклади:")
#     print("  python clarity_project.py edr 14360570")
#     print("  python clarity_project.py pib \"ГАЛУШКО ДМИТРО ЛЕОНІДОВИЧ\"")
#     print("  python clarity_project.py tax 00015622")
#     print("  python clarity_project.py info 0607a06c98a37b290a13dc65f0f308c7")
#     print("  python clarity_project.py pass AH777896")
#     print("  python clarity_project.py full \"ПІБ\"")
#     print("  python clarity_project.py full \"ПІБ\" 3900809917 14360570 AH777896")
#     print("  python clarity_project.py full \"ПІБ\" 3900809917")  # тільки ІПН, без ЄДРПОУ/паспорта


# if __name__ == "__main__":
#     if len(sys.argv) < 3:
#         print("Помилка: недостатньо аргументів.\n")
#         print_usage()
#         sys.exit(1)

#     mode = sys.argv[1].lower()
#     value = sys.argv[2]

#     try:
#         if mode == "edr":
#             result: Any = search_clarity_edr_info(value)
#         elif mode == "pib":
#             result = search_clarity_by_pib(value)
#         elif mode == "tax":
#             result = search_clarity_tax_info(value)
#         elif mode == "info":
#             result = search_clarity_person_info(value)
#         elif mode == "pass":
#             result = search_clarity_passport(value)
#         elif mode == "full":
#             # full "ПІБ" [ІПН] [ЄДРПОУ] [ПАСПОРТ]
#             ipn_arg = sys.argv[3] if len(sys.argv) >= 4 else None
#             edr_arg = sys.argv[4] if len(sys.argv) >= 5 else None
#             pass_arg = sys.argv[5] if len(sys.argv) >= 6 else None

#             result_text = full_person_flow(
#                 full_name=value,
#                 ipn=ipn_arg,
#                 edrpou=edr_arg,
#                 passport_number=pass_arg,
#             )
#             print(result_text)
#             sys.exit(0)
#         else:
#             print(f"Невідомий режим: {mode}\n")
#             print_usage()
#             sys.exit(1)

#         print(result)

#     except Exception as e:
#         print("Помилка:", e)
#         sys.exit(1)