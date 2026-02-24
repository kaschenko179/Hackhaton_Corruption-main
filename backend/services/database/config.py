import os
from pathlib import Path

from pydantic import BaseModel
from dotenv import load_dotenv

_BASE_DIR = Path(__file__).resolve().parents[2]
load_dotenv(_BASE_DIR / ".env", override=False)
load_dotenv(_BASE_DIR / "backend" / ".env", override=False)


class Settings(BaseModel):
    MONGO_URI: str = os.getenv("MONGO_URI", "mongodb://localhost:27017/")
    MONGO_DB_NAME: str = os.getenv("MONGO_DB", "hackhaton_db")


settings = Settings()
