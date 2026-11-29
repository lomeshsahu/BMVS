import os
from dotenv import load_dotenv

load_dotenv()


def _parse_bool(value, default=False):
    if value is None:
        return default
    return str(value).strip().lower() in ("1", "true", "yes", "on")


DB_CONFIG = {
    "host": os.getenv("DB_HOST"),
    "port": int(os.getenv("DB_PORT") or 3306),
    "user": os.getenv("DB_USER"),
    "password": os.getenv("DB_PASSWORD"),
    "database": os.getenv("DB_NAME"),
    "ssl_enabled": _parse_bool(os.getenv("DB_SSL_ENABLED"), default=False),
    "ssl_ca": (os.getenv("DB_SSL_CA") or "").strip() or None,
}