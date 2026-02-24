import logging
import os
import secrets
from pathlib import Path
from typing import Optional

from dotenv import load_dotenv
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPBasic, HTTPBasicCredentials

_BASE_DIR = Path(__file__).resolve().parent
load_dotenv(_BASE_DIR / ".env", override=False)
load_dotenv(_BASE_DIR.parent / ".env", override=False)

logger = logging.getLogger(__name__)
_basic_auth = HTTPBasic(auto_error=False)


def _get_admin_credentials() -> tuple[Optional[str], Optional[str]]:
    username = os.getenv("ADMIN_USERNAME")
    password = os.getenv("ADMIN_PASSWORD")
    if not username or not password:
        logger.warning(
            "ADMIN_USERNAME або ADMIN_PASSWORD не налаштовані. Адмін-маршрути стануть недоступними.",
        )
    return username, password


def require_admin(credentials: HTTPBasicCredentials = Depends(_basic_auth)) -> None:
    """
    HTTP Basic-захист для адмін-маршрутів.
    """
    username, password = _get_admin_credentials()
    if not username or not password:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Адмін доступ тимчасово недоступний (credentials не налаштовані).",
        )

    if credentials is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Потрібна авторизація.",
            headers={"WWW-Authenticate": "Basic"},
        )

    username_ok = secrets.compare_digest(credentials.username or "", username)
    password_ok = secrets.compare_digest(credentials.password or "", password)

    if not (username_ok and password_ok):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Невірні облікові дані.",
            headers={"WWW-Authenticate": "Basic"},
        )
