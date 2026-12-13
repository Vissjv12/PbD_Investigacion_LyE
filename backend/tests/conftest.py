"""Fixtures del backend: una aplicación con base de datos temporal y el contenido real del repositorio."""
from __future__ import annotations

from datetime import date
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.auth.seguridad import cifrar_password
from app.config import RAIZ_REPO, Configuracion
from app.main import crear_app
from app.models import Evaluacion, Evidencia, Organizacion, Respuesta, Usuario

ADMIN = ("admin@prueba.local", "clave-admin-123")


@pytest.fixture
def config(tmp_path: Path) -> Configuracion:
    return Configuracion(
        database_url=f"sqlite:///{(tmp_path / 'prueba.db').as_posix()}",
        jwt_secret="secreto-de-pruebas-no-usar-en-produccion",
        token_expire_minutes=30,
        evidence_dir=tmp_path / "evidencias",
        cors_origins=["http://localhost:5173"],
        contenido_dir=RAIZ_REPO / "contenido" / "normas",
        esquema_norma=RAIZ_REPO / "contenido" / "schema" / "norma.schema.json",
        admin_correo=ADMIN[0],
        admin_password=ADMIN[1],
        cargar_contenido_al_iniciar=True,
    )


@pytest.fixture
def cliente(config: Configuracion):
    app = crear_app(config)
    with TestClient(app) as c:
        yield c


@pytest.fixture
def db(cliente):
    sesion = cliente.app.state.fabrica_sesiones()
    try:
        yield sesion
    finally:
        sesion.close()


def token(cliente: TestClient, correo: str, password: str) -> dict[str, str]:
    respuesta = cliente.post("/auth/login", json={"correo": correo, "password": password})
    assert respuesta.status_code == 200, respuesta.text
    return {"Authorization": f"Bearer {respuesta.json()['access_token']}"}


@pytest.fixture
def cabecera_admin(cliente) -> dict[str, str]:
    return token(cliente, *ADMIN)


@pytest.fixture
def crear_usuario(cliente, db):
    def _crear(rol: str, correo: str | None = None, habilitado: bool = True) -> dict[str, str]:
        correo = correo or f"{rol}@prueba.local"
        db.add(Usuario(nombre=rol.title(), correo=correo, password_hash=cifrar_password("clave-123"),
                       rol=rol, habilitado=habilitado))
        db.commit()
        return {"correo": correo, "password": "clave-123"}

    return _crear


@pytest.fixture
def evaluacion_de_ejemplo(cliente, db):
    """Evaluación de 29110-5-4 creada directamente en la BD (las rutas de M4 las construye Andrés)."""

    def _crear(valores: dict[str, str | None] | None = None) -> int:
        from app.models import Familia
        from app.repositories import contenido as repo

        familia = db.query(Familia).filter_by(nombre="ISO/IEC 29110").one()
        norma = repo.obtener_norma(db, familia.id, "29110-5-4")
        version = norma.version_vigente
        evaluador = db.query(Usuario).filter_by(correo=ADMIN[0]).one()
        organizacion = Organizacion(nombre="SoftAndes S.A.S.", numero_personas=4, perfil_objetivo="Básico")
        db.add(organizacion)
        db.flush()
        evaluacion = Evaluacion(organizacion_id=organizacion.id, norma_version_id=version.id, evaluador_id=evaluador.id)
        db.add(evaluacion)
        db.flush()
        for apartado in version.apartados:
            for item in apartado.items:
                valor = (valores or {}).get(item.codigo)
                respuesta = Respuesta(evaluacion_id=evaluacion.id, item_id=item.id, valor=valor,
                                      responsable="Andrés" if valor else "", fecha=date(2026, 12, 9) if valor else None,
                                      accion_mejora=f"Mejorar {item.codigo}" if valor in ("P", "NC") else "")
                db.add(respuesta)
                db.flush()
                if valor == "C":
                    db.add(Evidencia(respuesta_id=respuesta.id, tipo="enlace", ruta="https://example.com/evidencia"))
        db.commit()
        return evaluacion.id

    return _crear
