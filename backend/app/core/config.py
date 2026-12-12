import os
import re

# Entorno de ejecución: "development" | "production"
VEKTOR_ENV = os.getenv("VEKTOR_ENV", "development").strip().lower()

# La SEC exige Nombre y un Email válido en User-Agent (configurar en SEC_USER_AGENT)
SEC_USER_AGENT = os.getenv(
    "SEC_USER_AGENT", "VektorTerminal contact@vektorterminal.local"
)

# URL de base de datos: SQLite local por defecto; PostgreSQL en producción
_RAW_DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./financial_data.db").strip()
if _RAW_DATABASE_URL.startswith("postgres://"):
    _RAW_DATABASE_URL = _RAW_DATABASE_URL.replace("postgres://", "postgresql+psycopg2://", 1)
elif _RAW_DATABASE_URL.startswith("postgresql://"):
    _RAW_DATABASE_URL = _RAW_DATABASE_URL.replace("postgresql://", "postgresql+psycopg2://", 1)
DATABASE_URL = _RAW_DATABASE_URL

# Seguridad y JWT
_DEFAULT_SECRET = "vektor-dev-secret-key-change-in-production-2026"
VEKTOR_SECRET_KEY = os.getenv("VEKTOR_SECRET_KEY", _DEFAULT_SECRET)
JWT_ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = int(
    os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", "720")
)

_DEFAULT_ADMIN_PASSWORD = "Admin1234!"

if VEKTOR_ENV == "production":
    if VEKTOR_SECRET_KEY == _DEFAULT_SECRET:
        raise RuntimeError(
            "VEKTOR_SECRET_KEY está usando el valor por defecto en producción. "
            "Configurá una clave aleatoria fuerte en las variables de entorno."
        )

# Orígenes CORS permitidos (separados por coma en producción)
_RAW_ORIGINS = os.getenv(
    "ALLOWED_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173"
)
ALLOWED_ORIGINS = [
    origin.strip() for origin in _RAW_ORIGINS.split(",") if origin.strip()
]

# Credenciales iniciales del Superadmin (bootstrap idempotente al arrancar)
VEKTOR_ADMIN_EMAIL = os.getenv(
    "VEKTOR_ADMIN_EMAIL", "admin@vektorterminal.local"
).strip().lower()
VEKTOR_ADMIN_PASSWORD = os.getenv("VEKTOR_ADMIN_PASSWORD", _DEFAULT_ADMIN_PASSWORD)
VEKTOR_ADMIN_NAME = os.getenv("VEKTOR_ADMIN_NAME", "Administrador Vektor")

if VEKTOR_ENV == "production" and VEKTOR_ADMIN_PASSWORD == _DEFAULT_ADMIN_PASSWORD:
    raise RuntimeError(
        "VEKTOR_ADMIN_PASSWORD está usando el valor por defecto en producción. "
        "Configurá una contraseña segura en las variables de entorno."
    )

# Código de invitación opcional para registro público:
# - Si está definido -> registration_mode = "invite"
# - Si está vacío en producción -> registration_mode = "closed"
# - Si está vacío en desarrollo -> registration_mode = "open"
VEKTOR_INVITE_CODE = os.getenv("VEKTOR_INVITE_CODE", "").strip()


def get_registration_mode() -> str:
    if VEKTOR_INVITE_CODE:
        return "invite"
    if VEKTOR_ENV == "production":
        return "closed"
    return "open"

def _clean_url(raw: str, default: str) -> str:
    """Limpia URLs de entorno, incluso si fueron pegadas en formato Markdown [url](url)."""
    val = (raw or default).strip()
    md_match = re.match(r"^\[([^\]]+)\]\((https?://[^)]+)\)$", val)
    if md_match:
        val = md_match.group(2).strip()
    return val.rstrip("/")


# --- Configuración OAuth 2.0 y Correo (Etapa 13 - Opcional / Tier Gratuito) ---
FRONTEND_APP_URL = _clean_url(os.getenv("FRONTEND_APP_URL", ""), "http://localhost:5173")
BACKEND_PUBLIC_URL = _clean_url(os.getenv("BACKEND_PUBLIC_URL", ""), "http://127.0.0.1:8000")

GOOGLE_CLIENT_ID = os.getenv("GOOGLE_CLIENT_ID", "").strip()
GOOGLE_CLIENT_SECRET = os.getenv("GOOGLE_CLIENT_SECRET", "").strip()

GITHUB_CLIENT_ID = os.getenv("GITHUB_CLIENT_ID", "").strip()
GITHUB_CLIENT_SECRET = os.getenv("GITHUB_CLIENT_SECRET", "").strip()

# Envío de correos (opcional: SMTP Gmail App Password o Resend API Key)
SMTP_HOST = os.getenv("SMTP_HOST", "").strip()
SMTP_PORT = int(os.getenv("SMTP_PORT", "587"))
SMTP_USER = os.getenv("SMTP_USER", "").strip()
SMTP_PASSWORD = os.getenv("SMTP_PASSWORD", "").strip()
SMTP_FROM_EMAIL = os.getenv("SMTP_FROM_EMAIL", SMTP_USER or "no-reply@vektorterminal.local").strip()
RESEND_API_KEY = os.getenv("RESEND_API_KEY", "").strip()