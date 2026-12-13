"""Proyectos AA/PC (Organizaciones) y su resumen de cumplimiento (M4 y M5; RF-04, RF-07, RNF-02).

Leer exige sesión y pertenencia al proyecto (o rol admin); registrar exige evaluador o admin.
"""
from __future__ import annotations

from typing import Any, Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Path, Query, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from app.auth.seguridad import requerir_rol, usuario_actual
from app.dependencias import obtener_db
from app.models import Organizacion, Usuario
from app.repositories import contenido as repo
from app.services import evaluaciones as servicio
from app.services.pbd import verificar_acceso_proyecto

router = APIRouter(tags=["organizaciones"])

LECTURA = Depends(requerir_rol("admin", "evaluador", "consultor"))
ESCRITURA = Depends(requerir_rol("admin", "evaluador"))


class OrganizacionEntrada(BaseModel):
    model_config = ConfigDict(extra="forbid")
    nombre: str = Field(min_length=1, max_length=300)
    numero_personas: int = Field(default=1, ge=1)
    perfil_objetivo: str = Field(default="Básico", max_length=100)
    tipo_sistema: Literal["AA", "PC", "Mixto", "General"] = "Mixto"
    rango_etario: str = Field(default="No especificado", max_length=60)
    finalidad_declarada: str = ""
    perfil_riesgo: Literal["Bajo", "Medio", "Alto", "Crítico"] = "Medio"


def obtener_organizacion_o_404(db: Session, organizacion_id: int) -> Organizacion:
    organizacion = db.get(Organizacion, organizacion_id)
    if organizacion is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "La organización no existe.")
    return organizacion


@router.get("/organizaciones")
def listar_organizaciones(
    db: Session = Depends(obtener_db),
    usuario: Usuario = Depends(usuario_actual),
) -> list[dict[str, Any]]:
    """Proyectos accesibles para el usuario actual (todos para admin; asignados para evaluador/consultor)."""
    return [servicio.organizacion_a_dict(o) for o in servicio.listar_organizaciones(db, usuario)]


@router.post("/organizaciones", status_code=status.HTTP_201_CREATED)
def registrar_organizacion(
    datos: OrganizacionEntrada,
    db: Session = Depends(obtener_db),
    usuario: Usuario = Depends(requerir_rol("admin", "evaluador")),
) -> dict[str, Any]:
    nombre = datos.nombre.strip()
    if not nombre:
        raise HTTPException(422, "nombre: no puede estar vacío")
    organizacion = servicio.crear_organizacion(
        db,
        nombre=nombre,
        numero_personas=datos.numero_personas,
        perfil_objetivo=datos.perfil_objetivo.strip() or "Básico",
        tipo_sistema=datos.tipo_sistema,
        rango_etario=datos.rango_etario.strip() or "No especificado",
        finalidad_declarada=datos.finalidad_declarada.strip(),
        perfil_riesgo=datos.perfil_riesgo,
        creador=usuario,
    )
    return servicio.organizacion_a_dict(organizacion)


@router.get("/organizaciones/{organizacion_id}/resumen")
def resumen_de_organizacion(
    organizacion_id: int = Path(ge=1),
    familia_id: Optional[int] = Query(default=None, ge=1),
    db: Session = Depends(obtener_db),
    usuario: Usuario = Depends(usuario_actual),
) -> dict[str, Any]:
    """Promedio simple de los marcos evaluados, con la evaluación más reciente de cada uno."""
    organizacion = obtener_organizacion_o_404(db, organizacion_id)
    verificar_acceso_proyecto(db, usuario, organizacion.id)
    if familia_id is not None and repo.obtener_familia(db, familia_id) is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "La familia no existe.")
    return servicio.resumen_organizacion(db, organizacion, familia_id)
