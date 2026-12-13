"""Consultas de la biblioteca: familias, normas y su versión vigente (M1, M2, M3)."""
from __future__ import annotations

import re
from typing import Any, Optional

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.models import Familia, GrupoDocumento, Norma, NormaVersion

CAMPOS_INDICE = ("codigo", "codigo_oficial", "titulo", "titulo_resumido", "grupo", "edicion")


def clave_codigo(codigo: str) -> list[Any]:
    """Orden natural de códigos: 5-1-2 antes que 5-1-10."""
    return [int(parte) if parte.isdigit() else parte for parte in re.split(r"(\d+)", codigo)]


def listar_familias(db: Session) -> list[Familia]:
    return list(db.scalars(select(Familia).order_by(Familia.nombre)))


def obtener_familia(db: Session, familia_id: int) -> Optional[Familia]:
    return db.get(Familia, familia_id)


def obtener_familia_por_nombre(db: Session, nombre: str) -> Optional[Familia]:
    return db.scalar(select(Familia).where(Familia.nombre == nombre))


def listar_normas(db: Session, familia_id: int) -> list[Norma]:
    normas = db.scalars(
        select(Norma)
        .where(Norma.familia_id == familia_id)
        .options(selectinload(Norma.versiones), selectinload(Norma.grupo))
    ).all()
    normas = [norma for norma in normas if norma.versiones]
    return sorted(normas, key=lambda n: (n.grupo.orden, clave_codigo(n.codigo)))


def obtener_norma(db: Session, familia_id: int, codigo: str) -> Optional[Norma]:
    norma = db.scalar(
        select(Norma)
        .where(Norma.familia_id == familia_id, Norma.codigo == codigo)
        .options(selectinload(Norma.versiones))
    )
    if norma is None or not norma.versiones:
        return None
    return norma


def indice_de(norma_id: int, ficha: dict[str, Any]) -> dict[str, Any]:
    """Fila del índice: id interno, seis campos base y metadatos PbD opcionales."""
    base: dict[str, Any] = {"id": norma_id, **{campo: ficha[campo] for campo in CAMPOS_INDICE}}
    if "causas_relacionadas" in ficha:
        base["causas_relacionadas"] = ficha["causas_relacionadas"]
    if "aplicabilidad_aapc" in ficha:
        base["aplicabilidad_aapc"] = ficha["aplicabilidad_aapc"]
    return base


def obtener_o_crear_grupo(db: Session, familia: Familia, nombre: str) -> GrupoDocumento:
    grupo = db.scalar(
        select(GrupoDocumento).where(GrupoDocumento.familia_id == familia.id, GrupoDocumento.nombre == nombre)
    )
    if grupo is None:
        ultimo = db.scalar(
            select(func.max(GrupoDocumento.orden)).where(GrupoDocumento.familia_id == familia.id)
        )
        grupo = GrupoDocumento(familia_id=familia.id, nombre=nombre, orden=(ultimo or 0) + 1)
        db.add(grupo)
        db.flush()
    return grupo


def ultima_version(db: Session, norma_id: int) -> Optional[NormaVersion]:
    return db.scalar(
        select(NormaVersion).where(NormaVersion.norma_id == norma_id).order_by(NormaVersion.numero.desc()).limit(1)
    )
