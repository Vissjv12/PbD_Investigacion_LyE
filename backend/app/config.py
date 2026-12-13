"""Configuración del backend, leída de variables de entorno (E07a §5).

Ningún secreto se guarda en el repositorio. Si JWT_SECRET no está definido, se genera uno aleatorio al
iniciar: sirve para desarrollo, pero las sesiones se pierden al reiniciar el servidor.
"""
from __future__ import annotations

import os
import secrets
from dataclasses import dataclass, field
from pathlib import Path

RAIZ_BACKEND = Path(__file__).resolve().parent.parent
RAIZ_REPO = RAIZ_BACKEND.parent


def _lista(valor: str) -> list[str]:
    return [parte.strip() for parte in valor.split(",") if parte.strip()]


@dataclass
class Configuracion:
    database_url: str = field(
        default_factory=lambda: os.getenv(
            "DATABASE_URL", f"sqlite:///{(RAIZ_BACKEND / 'datos' / 'iso-guia.db').as_posix()}"
        )
    )
    jwt_secret: str = field(default_factory=lambda: os.getenv("JWT_SECRET") or secrets.token_urlsafe(48))
    token_expire_minutes: int = field(default_factory=lambda: int(os.getenv("TOKEN_EXPIRE_MINUTES", "480")))
    evidence_dir: Path = field(
        default_factory=lambda: Path(os.getenv("EVIDENCE_DIR", str(RAIZ_BACKEND / "datos" / "evidencias")))
    )
    cors_origins: list[str] = field(
        default_factory=lambda: _lista(os.getenv("CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173"))
    )
    contenido_dir: Path = field(
        default_factory=lambda: Path(os.getenv("CONTENIDO_DIR", str(RAIZ_REPO / "contenido" / "normas")))
    )
    esquema_norma: Path = field(
        default_factory=lambda: Path(
            os.getenv("ESQUEMA_NORMA", str(RAIZ_REPO / "contenido" / "schema" / "norma.schema.json"))
        )
    )
    admin_correo: str = field(default_factory=lambda: os.getenv("ADMIN_CORREO", "admin@example.com"))
    admin_password: str = field(default_factory=lambda: os.getenv("ADMIN_PASSWORD", "cambiar-esta-clave"))
    cargar_contenido_al_iniciar: bool = field(
        default_factory=lambda: os.getenv("CARGAR_CONTENIDO", "1") not in ("0", "false", "no")
    )
