"""Biblioteca pública: familias, índice y ficha de normas (M1, M2, M3; RF-01 a RF-04, RF-16)."""
from __future__ import annotations

from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException, Path, Query, status
from sqlalchemy.orm import Session

from app.dependencias import obtener_db
from app.repositories import contenido as repo

router = APIRouter(tags=["biblioteca"])


@router.get("/familias")
def listar_familias(db: Session = Depends(obtener_db)) -> list[dict[str, Any]]:
    """Pública; lista vacía si no hay familias."""
    return [
        {"id": familia.id, "nombre": familia.nombre, "descripcion": familia.descripcion or ""}
        for familia in repo.listar_familias(db)
    ]


@router.get("/familias/{familia_id}/normas")
def listar_normas(
    familia_id: int = Path(ge=1),
    causa: Optional[str] = Query(default=None),
    aplicabilidad: Optional[str] = Query(default=None),
    db: Session = Depends(obtener_db),
) -> list[dict[str, Any]]:
    """Índice de la familia con filtros opcionales por causa (C1..C6) y aplicabilidad (AA/PC/Mixto)."""
    if repo.obtener_familia(db, familia_id) is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "La familia no existe.")
    resultado = []
    for norma in repo.listar_normas(db, familia_id):
        ficha = norma.version_vigente.ficha_json
        if causa and causa not in (ficha.get("causas_relacionadas") or []):
            continue
        if aplicabilidad and aplicabilidad not in (ficha.get("aplicabilidad_aapc") or []):
            continue
        resultado.append(repo.indice_de(norma.id, ficha))
    return resultado


@router.get("/familias/{familia_id}/normas/{codigo}")
def obtener_ficha(codigo: str, familia_id: int = Path(ge=1), db: Session = Depends(obtener_db)) -> dict[str, Any]:
    """Ficha completa (esquema v1.0) de la versión vigente. 404 si la familia o el código no existen."""
    if repo.obtener_familia(db, familia_id) is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "La familia no existe.")
    norma = repo.obtener_norma(db, familia_id, codigo)
    if norma is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "La norma no existe en esta familia.")
    return norma.version_vigente.ficha_json
