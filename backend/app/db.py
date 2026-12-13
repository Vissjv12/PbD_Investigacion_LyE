"""Conexión a la base de datos con SQLAlchemy (capa de datos, E07a §1)."""
from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

from sqlalchemy import create_engine, event, inspect, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker


class Base(DeclarativeBase):
    """Base de todos los modelos."""


_COLUMNAS_MIGRACION: dict[str, list[tuple[str, str]]] = {
    "apartado": [
        ("criterio_pbd", "VARCHAR(40) NOT NULL DEFAULT ''"),
        ("eje_causal", "VARCHAR(40) NOT NULL DEFAULT ''"),
        ("nivel_riesgo", "VARCHAR(20) NOT NULL DEFAULT ''"),
    ],
    "item": [
        ("criterio_pbd", "VARCHAR(40) NOT NULL DEFAULT ''"),
        ("eje_causal", "VARCHAR(40) NOT NULL DEFAULT ''"),
        ("fuente_regulatoria", "VARCHAR(200) NOT NULL DEFAULT ''"),
        ("tipo_evidencia_esperada", "VARCHAR(60) NOT NULL DEFAULT ''"),
    ],
    "organizacion": [
        ("tipo_sistema", "VARCHAR(20) NOT NULL DEFAULT 'Mixto'"),
        ("rango_etario", "VARCHAR(60) NOT NULL DEFAULT 'No especificado'"),
        ("finalidad_declarada", "TEXT NOT NULL DEFAULT ''"),
        ("perfil_riesgo", "VARCHAR(30) NOT NULL DEFAULT 'Medio'"),
    ],
    "evidencia": [
        ("categoria_pbd", "VARCHAR(60) NOT NULL DEFAULT 'otro'"),
        ("mime_type", "VARCHAR(120) NOT NULL DEFAULT ''"),
        ("creada_en", "DATETIME"),
        ("retener_hasta", "DATE"),
    ],
}


def asegurar_migraciones(motor: Engine) -> None:
    """Agrega columnas nuevas a tablas preexistentes (idempotente para SQLite/SQLAlchemy)."""
    inspector = inspect(motor)
    tablas = set(inspector.get_table_names())
    with motor.begin() as conexion:
        for tabla, columnas in _COLUMNAS_MIGRACION.items():
            if tabla not in tablas:
                continue
            existentes = {col["name"] for col in inspector.get_columns(tabla)}
            for nombre, definicion in columnas:
                if nombre not in existentes:
                    conexion.execute(text(f"ALTER TABLE {tabla} ADD COLUMN {nombre} {definicion}"))


def crear_motor(database_url: str) -> Engine:
    """Crea el motor. En SQLite activa las claves foráneas en cada conexión (E07b §2)."""
    argumentos = {}
    if database_url.startswith("sqlite"):
        argumentos["connect_args"] = {"check_same_thread": False}
        ruta = database_url.removeprefix("sqlite:///")
        if ruta and ruta != ":memory:" and not ruta.startswith("file:"):
            Path(ruta).parent.mkdir(parents=True, exist_ok=True)
    motor = create_engine(database_url, **argumentos)
    if database_url.startswith("sqlite"):

        @event.listens_for(motor, "connect")
        def _activar_claves_foraneas(conexion, _registro):  # pragma: no cover - lo ejecuta SQLAlchemy
            cursor = conexion.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.close()

    return motor


def crear_fabrica_sesiones(motor: Engine) -> sessionmaker[Session]:
    return sessionmaker(bind=motor, autoflush=False, expire_on_commit=False)


def sesiones(fabrica: sessionmaker[Session]) -> Iterator[Session]:
    sesion = fabrica()
    try:
        yield sesion
    finally:
        sesion.close()
