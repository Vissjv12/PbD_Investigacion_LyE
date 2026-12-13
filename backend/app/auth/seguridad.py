"""Contraseñas con bcrypt, tokens JWT y dependencias de permisos por rol.

Matriz de permisos (E07a §4): la biblioteca es pública; resumen, historial y reporte exigen sesión;
escribir organizaciones, evaluaciones, respuestas y evidencias exige rol evaluador o admin; la administración
exige admin. El rol sale siempre del usuario guardado, nunca de lo que envía el cliente.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Callable

import bcrypt
import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.dependencias import obtener_configuracion, obtener_db
from app.config import Configuracion
from app.models import Usuario

ALGORITMO = "HS256"
_portador = HTTPBearer(auto_error=False)


def normalizar_correo(correo: str) -> str:
    return correo.strip().lower()


def cifrar_password(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("ascii")


def verificar_password(password: str, password_hash: str) -> bool:
    try:
        return bcrypt.checkpw(password.encode("utf-8"), password_hash.encode("ascii"))
    except ValueError:
        return False


def crear_token(usuario: Usuario, config: Configuracion) -> str:
    expira = datetime.now(timezone.utc) + timedelta(minutes=config.token_expire_minutes)
    return jwt.encode({"sub": str(usuario.id), "exp": expira}, config.jwt_secret, algorithm=ALGORITMO)


def _no_autenticado(detalle: str = "Sesión no válida o vencida.") -> HTTPException:
    return HTTPException(status.HTTP_401_UNAUTHORIZED, detalle, headers={"WWW-Authenticate": "Bearer"})


def usuario_actual(
    credenciales: HTTPAuthorizationCredentials | None = Depends(_portador),
    db: Session = Depends(obtener_db),
    config: Configuracion = Depends(obtener_configuracion),
) -> Usuario:
    """Usuario de la sesión. 401 si no hay token, si es inválido o si el usuario está deshabilitado."""
    if credenciales is None or credenciales.scheme.lower() != "bearer":
        raise _no_autenticado("Inicie sesión para continuar.")
    try:
        datos = jwt.decode(credenciales.credentials, config.jwt_secret, algorithms=[ALGORITMO])
        usuario_id = int(datos["sub"])
    except (jwt.PyJWTError, KeyError, ValueError):
        raise _no_autenticado() from None
    usuario = db.get(Usuario, usuario_id)
    if usuario is None or not usuario.habilitado:
        raise _no_autenticado()
    return usuario


def requerir_rol(*roles: str) -> Callable[..., Usuario]:
    """Dependencia que exige uno de los roles indicados (403 si el usuario no lo tiene)."""

    def _verificar(usuario: Usuario = Depends(usuario_actual)) -> Usuario:
        if usuario.rol not in roles:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Su rol no permite esta operación.")
        return usuario

    return _verificar

