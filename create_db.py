from pymongo import MongoClient
from datetime import datetime, timezone


def init_db():
    """
    Створює базу даних `hackhaton_db`,
    колекцію `candidates` і додає тестовий документ,
    який повністю відповідає моделі Candidate.
    """

    # Підключення до MongoDB
    client = MongoClient("mongodb://localhost:27017/")

    # База і колекція
    db = client["hackhaton_db"]
    candidates = db["candidates"]

    # Тестовий кандидат у правильній структурі (сумісно з моделлю)
    test_candidate = {
        "fullName": "Тестовий Кандидат",
        "birthDate": "1990-05-12",
        "registeredAddress": "м. Київ, вул. Хрещатик, 1",
        "actualAddress": "м. Київ, вул. Хрещатик, 1",
        "position": "Фахівець з безпеки",
        "phone": "+380501234567",
        "email": "test@example.com",
        "rnokpp": "1234567890",
        "social": "@testcandidat",

        "passport": {
            "docType": "book",
            "passportSeries": "AB",
            "passportNumber": "123456"
        },

        "education": [
            {
                "series": "AA",
                "number": "123456",
                "date_issued": "2020-06-01",
                "specialty_code": "6.160101",
                "specialty_name": "Право"
            },
            {
                "series": "BB",
                "number": "654321",
                "date_issued": "2018-05-20",
                "specialty_code": "6.100000",
                "specialty_name": "Економіка"
            }
        ],

        # Довгі питання (обовʼязкові у Candidate)
        "fopInfo": "Не маю ФОП",
        "beneficiaryInfo": "Не є КБВ",
        "antiCorruption": "Не обіймав посад за законом",
        "corruptionCases": "Ні",
        "criminalInfo": "Не притягувався",
        "references": "Готовий надати за запитом",

        # createdAt — правильний формат, без deprecated warning
        "createdAt": datetime.now(timezone.utc)
    }

    # Вставка в MongoDB
    result = candidates.insert_one(test_candidate)

    print("✅ База даних:", db.name)
    print("✅ Колекція:", candidates.name)
    print("✅ Документ вставлено (_id):", result.inserted_id)
    print("Колекції:", db.list_collection_names())


if __name__ == "__main__":
    init_db()
