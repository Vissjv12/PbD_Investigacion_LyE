"""Inicio de sesión con protección básica contra fuerza bruta (RNF-01 / RNF-03)."""
from __future__ import annotations

import time
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.seguridad import crear_token, normalizar_correo, usuario_actual, verificar_password
from app.config import Configuracion
from app.dependencias import obtener_configuracion, obtener_db
from app.models import Usuario
from app.services.auditoria import registrar_evento

router = APIRouter(prefix="/auth", tags=["auth"])

VENTANA_RATE_LIMIT_SEG = 60.0
MAX_INTENTOS_FALLIDOS = 20


class Login(BaseModel):
    model_config = ConfigDict(extra="forbid")
    correo: str = Field(min_length=3, pattern=r"^[^@\s]+@[^@\s]+$")
    password: str = Field(min_length=1)


def usuario_publico(usuario: Usuario) -> dict[str, Any]:
    """Datos mínimos del usuario que se envían al cliente (minimización RNF-03)."""
    return {"id": usuario.id, "nombre": usuario.nombre, "correo": usuario.correo, "rol": usuario.rol}


def _verificar_rate_limit(request: Request, clave: str) -> list[float]:
    registro: dict[str, list[float]] = getattr(request.app.state, "intentos_login", {})
    ahora = time.monotonic()
    recientes = [t for t in registro.get(clave, []) if ahora - t < VENTANA_RATE_LIMIT_SEG]
    registro[clave] = recientes
    request.app.state.intentos_login = registro
    if len(recientes) >= MAX_INTENTOS_FALLIDOS:
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            "Demasiados intentos fallidos. Espere un minuto antes de reintentar.",
        )
    return recientes


@router.post("/login")
def iniciar_sesion(
    datos: Login,
    request: Request,
    db: Session = Depends(obtener_db),
    config: Configuracion = Depends(obtener_configuracion),
) -> dict[str, Any]:
    correo = normalizar_correo(datos.correo)
    recientes = _verificar_rate_limit(request, correo)
    usuario = db.scalar(select(Usuario).where(Usuario.correo == correo))
    if usuario is None or not usuario.habilitado or not verificar_password(datos.password, usuario.password_hash):
        recientes.append(time.monotonic())
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Correo o contraseña incorrectos.")
    recientes.clear()
    registrar_evento(db, usuario, "login", "usuario", usuario.id, "Inicio de sesión exitoso")
    db.commit()
    return {"access_token": crear_token(usuario, config), "token_type": "bearer", "usuario": usuario_publico(usuario)}


@router.get("/yo")
def sesion_actual(usuario: Usuario = Depends(usuario_actual)) -> dict[str, Any]:
    """Usuario de la sesión actual (lo usa el frontend al recargar la página)."""
    return usuario_publico(usuario)
