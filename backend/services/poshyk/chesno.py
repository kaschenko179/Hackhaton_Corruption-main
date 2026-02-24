# ГО "Рух ЧЕСНО"

import requests
from requests import RequestException
from bs4 import BeautifulSoup

BASE_URL = "https://www.chesno.org/traitors/"
DEFAULT_TIMEOUT = 10
HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/120.0.0.0 Safari/537.36"
    )
}


def search_person(person_name: str):
    # Параметри так само, як формує сайт
    params = {
        "n": person_name,   # ← найважливіше: передаємо ПІБ у поле n
        "new": "",
        "dead": "",
        "categories": "",
        "geoobject": "",
        "party": "",
    }

    try:
        resp = requests.get(
            BASE_URL,
            headers=HEADERS,
            params=params,
            timeout=DEFAULT_TIMEOUT,
        )
        resp.raise_for_status()
    except RequestException as exc:
        print(f"[CHESNO] Помилка звернення до API: {exc}")
        return []

    soup = BeautifulSoup(resp.text, "html.parser")

    results = []

    for a in soup.find_all("a"):
        text = a.get_text(strip=True)
        href = a.get("href") or ""

        if not text:
            continue

        # беремо тільки профілі зрадників/політиків
        if ("politician" in href or "traitor" in href):
            # додаткова перевірка, що ім'я зустрічається в тексті
            # розіб'ємо на слова, щоб було трохи розумніше
            tokens = [t for t in person_name.split() if t.strip()]
            if all(tok.lower() in text.lower() for tok in tokens):
                if href.startswith("/"):
                    full_url = "https://www.chesno.org" + href
                else:
                    full_url = href

                results.append((text, full_url))

    return results


if __name__ == "__main__":
    person = "Чава"  # сюди вписуєш кого шукаєш, або зроби input()
    matches = search_person(person)

    if not matches:
        print("Нічого не знайдено для:", person)
    else:
        for name, url in matches:
            print("ЗНАЙДЕНО:", name, "->", url)
