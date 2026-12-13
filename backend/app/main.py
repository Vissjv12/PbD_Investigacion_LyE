"""Aplicación FastAPI de ISO-Guía 29110 (capa de lógica de negocio, E07a).

Arranque: crea las tablas, carga las fichas de ``contenido/normas`` y, si no hay usuarios, crea el
administrador inicial con ADMIN_CORREO y ADMIN_PASSWORD. Ejecutar desde ``backend/``::

    uvicorn app.main:app --reload
"""
from __future__ import annotations

import logging
import os
from pathlib import Path
from contextlib import asynccontextmanager
from typing import Optional

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import func, select
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.api import admin, auth, biblioteca, evaluaciones, organizaciones, pbd, reportes, usuarios
from app.auth.seguridad import cifrar_password, normalizar_correo
from app.config import Configuracion
from app.db import Base, asegurar_migraciones, crear_fabrica_sesiones, crear_motor
from app.models import Usuario
from app.services.importacion import cargar_directorio

log = logging.getLogger("iso_guia")


def _texto_validacion(error: RequestValidationError) -> str:
    """Normaliza el 422 de FastAPI a un solo texto (contrato: Error.detail es string)."""
    partes = []
    for detalle in error.errors():
        ubicacion = ".".join(str(p) for p in detalle.get("loc", ()) if p not in ("body", "query", "path"))
        partes.append(f"{ubicacion}: {detalle.get('msg', 'valor no válido')}" if ubicacion else detalle.get("msg", ""))
    return "; ".join(partes) or "Entrada inválida."


def _preparar_datos(app: FastAPI) -> None:
    config: Configuracion = app.state.config
    Base.metadata.create_all(app.state.motor)
    asegurar_migraciones(app.state.motor)
    with app.state.fabrica_sesiones() as db:
        if config.cargar_contenido_al_iniciar:
            informe = cargar_directorio(db, config.contenido_dir, config.esquema_norma)
            log.info(
                "Contenido: %d publicadas, %d sin cambios, %d con errores",
                len(informe["publicadas"]), len(informe["sin_cambios"]), len(informe["errores"]),
            )
            app.state.informe_carga = informe
        if not db.scalar(select(func.count(Usuario.id))):
            db.add(
                Usuario(
                    nombre="Administrador",
                    correo=normalizar_correo(config.admin_correo),
                    password_hash=cifrar_password(config.admin_password),
                    rol="admin",
                    habilitado=True,
                )
            )
            db.commit()
            log.warning("Se creó el administrador inicial %s; cambie su contraseña.", config.admin_correo)


def crear_app(config: Optional[Configuracion] = None) -> FastAPI:
    config = config or Configuracion()

    @asynccontextmanager
    async def ciclo_de_vida(app: FastAPI):
        _preparar_datos(app)
        yield
        app.state.motor.dispose()

    app = FastAPI(
        title="PbD-ReqGuide AA/PC API",
        version="1.0.0",
        description="Plataforma de apoyo a Ingeniería de Requisitos Privacy by Design para aplicaciones AA/PC (extensión sobre ISO-Guía 29110).",
        lifespan=ciclo_de_vida,
    )
    app.state.config = config
    app.state.motor = crear_motor(config.database_url)
    app.state.fabrica_sesiones = crear_fabrica_sesiones(app.state.motor)
    app.state.informe_carga = {"publicadas": [], "sin_cambios": [], "errores": []}
    app.state.intentos_login = {}

    @app.middleware("http")
    async def _cabeceras_seguridad(request: Request, call_next):
        respuesta = await call_next(request)
        respuesta.headers.setdefault("X-Content-Type-Options", "nosniff")
        respuesta.headers.setdefault("X-Frame-Options", "DENY")
        respuesta.headers.setdefault("Referrer-Policy", "no-referrer")
        return respuesta

    app.add_middleware(
        CORSMiddleware,
        allow_origins=config.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
        expose_headers=["Content-Disposition"],
    )

    @app.exception_handler(RequestValidationError)
    async def _validacion(_request: Request, error: RequestValidationError) -> JSONResponse:
        return JSONResponse(status_code=422, content={"detail": _texto_validacion(error)})

    @app.exception_handler(StarletteHTTPException)
    async def _http(_request: Request, error: StarletteHTTPException) -> JSONResponse:
        detalle = error.detail if isinstance(error.detail, str) else "Error en la solicitud."
        return JSONResponse(status_code=error.status_code, content={"detail": detalle}, headers=error.headers)

    app.include_router(auth.router)
    app.include_router(biblioteca.router)
    app.include_router(admin.router)
    app.include_router(usuarios.router)
    app.include_router(organizaciones.router)
    app.include_router(evaluaciones.router)
    app.include_router(pbd.router)
    app.include_router(reportes.router)

    @app.get("/salud", tags=["salud"])
    def salud() -> dict[str, object]:
        """Comprobación rápida de que el servidor está arriba y cuánto contenido cargó."""
        return {"estado": "ok", "carga": app.state.informe_carga}

    frontend = os.getenv("FRONTEND_DIST")
    if frontend:
        app.mount("/", StaticFiles(directory=Path(frontend), html=True), name="frontend")
    return app


app = crear_app()
