import re
import sys
import requests
import xml.etree.ElementTree as ET

# === Налаштування API SMIDA ===

INDEX_URL = "https://www.smida.gov.ua/db/api/v1/feed-index.xml"

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/120.0.0.0 Safari/537.36"
    )
}

# Неймспейс із кореневого тегу: {http://smida.gov.ua/api/v1/feed-index.xsd}index
NS = {"f": "http://smida.gov.ua/api/v1/feed-index.xsd"}


# === Допоміжні функції ===

def is_edrpou(text: str) -> bool:
    """
    Перевіряє, чи рядок виглядає як код ЄДРПОУ: рівно 8 цифр.
    """
    return bool(re.fullmatch(r"\d{8}", text.strip()))


def fetch_index(
    edrpou: str | None = None,
    period: str | None = None,
    date: str | None = None,
    fdate: str | None = None,
    sdate: str | None = None,
    limit: int | None = None,
    idlast: int | None = None,
) -> tuple[bytes, str]:
    """
    Виконує запит до feed-index.xml з фільтрами з документації SMIDA.
    Повертає (xml_bytes, final_url).
    """
    params: dict[str, str | int] = {}

    if edrpou:
        params["edrpou"] = edrpou
    if period:
        # d – daily; m – monthly; q – quarterly; y – yearly; i – irregular
        params["period"] = period
    if date:
        # 'YYYY-MM-DD' або 'YYYY-MM-DD,YYYY-MM-DD'
        params["date"] = date
    if fdate:
        params["fdate"] = fdate
    if sdate:
        params["sdate"] = sdate
    if limit is not None:
        params["limit"] = limit
    if idlast is not None:
        params["idlast"] = idlast

    resp = requests.get(INDEX_URL, headers=HEADERS, params=params, timeout=30)
    resp.raise_for_status()
    return resp.content, resp.url


def parse_items_with_params(xml_bytes: bytes) -> list[dict]:
    """
    Парсить XML індексу SMIDA та повертає список item-ів у вигляді словників:
    {
        "id": int,                  # ID звіту
        "timestamp": str | None,    # час розміщення
        "href": str | None,         # посилання на report.xml/pdf/txt
        "edrpou": str | None,       # D_EDRPOU
        "name": str | None,         # D_NAME
        "signatures": [str, ...],   # список посилань на .p7s
    }
    """
    root = ET.fromstring(xml_bytes)
    items: list[dict] = []

    # item з неймспейсом
    for item in root.findall("f:item", NS):
        item_id_raw = item.attrib.get("id")
        try:
            item_id = int(item_id_raw) if item_id_raw is not None else None
        except ValueError:
            item_id = None

        timestamp = item.attrib.get("timestamp")
        href = item.attrib.get("href")

        # <param name="...">...</param>
        params: dict[str, str] = {}
        for p in item.findall("f:param", NS):
            pname = p.attrib.get("name")
            pval = (p.text or "").strip()
            if pname:
                params[pname] = pval

        d_edrpou = params.get("D_EDRPOU")
        d_name = params.get("D_NAME")

        # <signatures><signature href="..."/></signatures>
        signatures: list[str] = []
        for sig in item.findall("f:signatures/f:signature", NS):
            shref = sig.attrib.get("href")
            if shref:
                signatures.append(shref)

        items.append(
            {
                "id": item_id,
                "timestamp": timestamp,
                "href": href,
                "edrpou": d_edrpou,
                "name": d_name,
                "signatures": signatures,
            }
        )

    return items


def search_items_locally(items: list[dict], query: str) -> list[dict]:
    """
    Пошук по локальному списку item-ів:
    - якщо query виглядає як ЄДРПОУ (8 цифр) → точний фільтр по edrpou;
    - інакше → пошук за назвою компанії (D_NAME, підрядок, case-insensitive).
    """
    q = query.strip()
    q_lower = q.lower()

    if is_edrpou(q):
        # Пошук по коду ЄДРПОУ
        return [
            it
            for it in items
            if (it.get("edrpou") or "").strip() == q
        ]
    else:
        # Пошук по назві компанії
        return [
            it
            for it in items
            if it.get("name") and q_lower in it["name"].lower()
        ]


def search_smida(
    query: str,
    limit: int = 200,
    period: str | None = None,
    date: str | None = None,
    fdate: str | None = None,
    sdate: str | None = None,
) -> dict:
    """
    Загальна функція:
    1) стягує з SMIDA останні `limit` записів (з опц. фільтрами period/date/fdate/sdate);
    2) парсить item-и (id, timestamp, href, D_EDRPOU, D_NAME, signatures);
    3) фільтрує по query (назва або ЄДРПОУ).

    Повертає словник:
    {
        "query": str,
        "request_url": str,   # фактичний URL запиту до SMIDA
        "total": int,         # скільки item-ів було в індексі (з урахуванням limit)
        "matched": int,       # скільки з них підходить під query
        "items": [ { ... }, ... ]  # список знайдених item-ів
    }
    """
    xml_bytes, url = fetch_index(
        edrpou=None,      # не фільтруємо на рівні SMIDA, шукаємо локально
        period=period,
        date=date,
        fdate=fdate,
        sdate=sdate,
        limit=limit,
        idlast=None,
    )

    items = parse_items_with_params(xml_bytes)
    matched = search_items_locally(items, query)

    return {
        "query": query,
        "request_url": url,
        "total": len(items),
        "matched": len(matched),
        "items": matched,
    }


def print_item(item: dict) -> None:
    """
    Гарний вивід одного item-а в консоль.
    """
    print("-" * 80)
    print(f"ID:         {item.get('id')}")
    print(f"Timestamp:  {item.get('timestamp')}")
    print(f"EDRPOU:     {item.get('edrpou')}")
    print(f"Name:       {item.get('name')}")
    print(f"Report URL: {item.get('href')}")
    if item.get("signatures"):
        print("Signatures:")
        for s in item["signatures"]:
            print(f"  - {s}")


def main():
    """
    CLI-режим:
    - якщо аргументи передані → беремо їх як query;
    - якщо ні → питаємо користувача через input().
    """
    if len(sys.argv) > 1:
        query = " ".join(sys.argv[1:])
    else:
        query = input("Введіть назву компанії або ЄДРПОУ: ").strip()

    if not query:
        print("Порожній запит. Завершення.")
        return

    print(f"Пошук у SMIDA за запитом: {query!r}")
    try:
        # За замовчуванням тягнемо останні 200 записів без додаткових фільтрів
        result = search_smida(query, limit=200)

        print(f"\nURL запиту до SMIDA:\n{result['request_url']}")
        print(f"Отримано записів з індексу: {result['total']}")
        print(f"Знайдено збігів за запитом: {result['matched']}")

        if not result["items"]:
            print("\nНічого не знайдено по цьому запиту.")
            return

        print("\nРезультати:")
        for item in result["items"]:
            print_item(item)

    except requests.HTTPError as e:
        print(f"Помилка HTTP при запиті до SMIDA: {e}")
    except Exception as e:
        print(f"Невідома помилка: {e}")


if __name__ == "__main__":
    main()
