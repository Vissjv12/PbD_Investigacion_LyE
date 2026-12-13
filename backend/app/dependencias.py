"""Dependencias compartidas por las rutas: configuración y sesión de base de datos."""
from __future__ import annotations

from collections.abc import Iterator

from fastapi import Request
from sqlalchemy.orm import Session

from app.config import Configuracion


def obtener_configuracion(request: Request) -> Configuracion:
    return request.app.state.config


def obtener_db(request: Request) -> Iterator[Session]:
    sesion = request.app.state.fabrica_sesiones()
    try:
        yield sesion
    finally:
        sesion.close()
