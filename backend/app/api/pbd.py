"""Rutas de dominio PbD AA/PC: tratamientos de datos, terceros/SDKs, amenazas/PETs,
miembros por proyecto (RNF-02), auditoría (RNF-05) y purga por retención (RNF-04).
"""
from __future__ import annotations

from datetime import date
from typing import Any, Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Path, Query, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.seguridad import requerir_rol, usuario_actual
from app.config import Configuracion
from app.dependencias import obtener_configuracion, obtener_db
from app.models import AmenazaPet, Organizacion, TerceroSdk, TratamientoDato, Usuario
from app.services.auditoria import listar_eventos, registrar_evento
from app.services import pbd as servicio

router = APIRouter(tags=["pbd"])


def _proyecto_o_404(db: Session, organizacion_id: int) -> Organizacion:
    org = db.get(Organizacion, organizacion_id)
    if org is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "El proyecto no existe.")
    return org


# ---------------------------------------------------------------- esquemas Pydantic


class TratamientoEntrada(BaseModel):
    model_config = ConfigDict(extra="forbid")
    categoria_dato: str = Field(min_length=1, max_length=120)
    finalidad: str = Field(min_length=1)
    atributo_minimo: bool = True
    descripcion_atributo: str = Field(default="", max_length=200)
    plazo_retencion_dias: Optional[int] = Field(default=None, ge=0)
    mecanismo_borrado: str = Field(default="", max_length=200)
    consentimiento_verificable: Literal["verificable", "pendiente", "no_aplica"] = "pendiente"
    privacidad_por_defecto: bool = True


class TerceroEntrada(BaseModel):
    model_config = ConfigDict(extra="forbid")
    nombre: str = Field(min_length=1, max_length=150)
    tipo: str = Field(default="analitica", min_length=1, max_length=60)
    proveedor: str = Field(default="", max_length=150)
    datos_transferidos: str = ""
    base_autorizacion: str = Field(default="", max_length=200)
    auditado: bool = False
    fecha_revision: Optional[date] = None


class AmenazaPetEntrada(BaseModel):
    model_config = ConfigDict(extra="forbid")
    metodologia: Literal["STRIDE", "LINDDUN", "OWASP A04"] = "LINDDUN"
    descripcion_amenaza: str = Field(min_length=1)
    severidad: Literal["alta", "media", "baja"] = "alta"
    pet_evaluada: str = Field(default="", max_length=150)
    metricas_sesgo_umbral: str = ""
    mitigacion: str = ""
    estado: Literal["abierta", "mitigada", "aceptada"] = "abierta"


class MiembroEntrada(BaseModel):
    model_config = ConfigDict(extra="forbid")
    usuario_id: int = Field(ge=1)


# ---------------------------------------------------------------- tratamientos de datos (PBD-01 / PBD-04)


@router.get("/organizaciones/{organizacion_id}/tratamientos")
def listar_tratamientos(
    organizacion_id: int = Path(ge=1),
    db: Session = Depends(obtener_db),
    usuario: Usuario = Depends(usuario_actual),
) -> list[dict[str, Any]]:
    _proyecto_o_404(db, organizacion_id)
    servicio.verificar_acceso_proyecto(db, usuario, organizacion_id)
    filas = db.scalars(
        select(TratamientoDato).where(TratamientoDato.organizacion_id == organizacion_id).order_by(TratamientoDato.id)
    )
    return [servicio.tratamiento_a_dict(t) for t in filas]


@router.post("/organizaciones/{organizacion_id}/tratamientos", status_code=status.HTTP_201_CREATED)
def crear_tratamiento(
    datos: TratamientoEntrada,
    organizacion_id: int = Path(ge=1),
    db: Session = Depends(obtener_db),
    usuario: Usuario = Depends(requerir_rol("admin", "evaluador")),
) -> dict[str, Any]:
    _proyecto_o_404(db, organizacion_id)
    servicio.verificar_acceso_proyecto(db, usuario, organizacion_id)
    tratamiento = TratamientoDato(organizacion_id=organizacion_id, **datos.model_dump())
    db.add(tratamiento)
    db.flush()
    registrar_evento(db, usuario, "crear", "tratamiento_dato", tratamiento.id, f"{tratamiento.categoria_dato} ({tratamiento.finalidad[:80]})")
    db.commit()
    return servicio.tratamiento_a_dict(tratamiento)


@router.delete("/organizaciones/{organizacion_id}/tratamientos/{tratamiento_id}")
def eliminar_tratamiento(
    organizacion_id: int = Path(ge=1),
    tratamiento_id: int = Path(ge=1),
    db: Session = Depends(obtener_db),
    usuario: Usuario = Depends(requerir_rol("admin", "evaluador")),
) -> dict[str, str]:
    _proyecto_o_404(db, organizacion_id)
    servicio.verificar_acceso_proyecto(db, usuario, organizacion_id)
    item = db.get(TratamientoDato, tratamiento_id)
    if item is None or item.organizacion_id != organizacion_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "El tratamiento no existe en este proyecto.")
    db.delete(item)
    registrar_evento(db, usuario, "eliminar", "tratamiento_dato", tratamiento_id, item.categoria_dato)
    db.commit()
    return {"detail": "Tratamiento eliminado."}


# ---------------------------------------------------------------- terceros y SDKs (PBD-05 / C4)


@router.get("/organizaciones/{organizacion_id}/terceros")
def listar_terceros(
    organizacion_id: int = Path(ge=1),
    db: Session = Depends(obtener_db),
    usuario: Usuario = Depends(usuario_actual),
) -> list[dict[str, Any]]:
    _proyecto_o_404(db, organizacion_id)
    servicio.verificar_acceso_proyecto(db, usuario, organizacion_id)
    filas = db.scalars(
        select(TerceroSdk).where(TerceroSdk.organizacion_id == organizacion_id).order_by(TerceroSdk.id)
    )
    return [servicio.tercero_a_dict(s) for s in filas]


@router.post("/organizaciones/{organizacion_id}/terceros", status_code=status.HTTP_201_CREATED)
def crear_tercero(
    datos: TerceroEntrada,
    organizacion_id: int = Path(ge=1),
    db: Session = Depends(obtener_db),
    usuario: Usuario = Depends(requerir_rol("admin", "evaluador")),
) -> dict[str, Any]:
    _proyecto_o_404(db, organizacion_id)
    servicio.verificar_acceso_proyecto(db, usuario, organizacion_id)
    tercero = TerceroSdk(organizacion_id=organizacion_id, **datos.model_dump())
    db.add(tercero)
    db.flush()
    registrar_evento(db, usuario, "crear", "tercero_sdk", tercero.id, f"{tercero.nombre} (auditado={tercero.auditado})")
    db.commit()
    return servicio.tercero_a_dict(tercero)


@router.delete("/organizaciones/{organizacion_id}/terceros/{tercero_id}")
def eliminar_tercero(
    organizacion_id: int = Path(ge=1),
    tercero_id: int = Path(ge=1),
    db: Session = Depends(obtener_db),
    usuario: Usuario = Depends(requerir_rol("admin", "evaluador")),
) -> dict[str, str]:
    _proyecto_o_404(db, organizacion_id)
    servicio.verificar_acceso_proyecto(db, usuario, organizacion_id)
    item = db.get(TerceroSdk, tercero_id)
    if item is None or item.organizacion_id != organizacion_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "El tercero/SDK no existe en este proyecto.")
    db.delete(item)
    registrar_evento(db, usuario, "eliminar", "tercero_sdk", tercero_id, item.nombre)
    db.commit()
    return {"detail": "Tercero/SDK eliminado."}


# ---------------------------------------------------------------- amenazas y PETs (PBD-06 / C5)


@router.get("/organizaciones/{organizacion_id}/amenazas-pets")
def listar_amenazas_pets(
    organizacion_id: int = Path(ge=1),
    db: Session = Depends(obtener_db),
    usuario: Usuario = Depends(usuario_actual),
) -> list[dict[str, Any]]:
    _proyecto_o_404(db, organizacion_id)
    servicio.verificar_acceso_proyecto(db, usuario, organizacion_id)
    filas = db.scalars(
        select(AmenazaPet).where(AmenazaPet.organizacion_id == organizacion_id).order_by(AmenazaPet.id)
    )
    return [servicio.amenaza_a_dict(a) for a in filas]


@router.post("/organizaciones/{organizacion_id}/amenazas-pets", status_code=status.HTTP_201_CREATED)
def crear_amenaza_pet(
    datos: AmenazaPetEntrada,
    organizacion_id: int = Path(ge=1),
    db: Session = Depends(obtener_db),
    usuario: Usuario = Depends(requerir_rol("admin", "evaluador")),
) -> dict[str, Any]:
    _proyecto_o_404(db, organizacion_id)
    servicio.verificar_acceso_proyecto(db, usuario, organizacion_id)
    amenaza = AmenazaPet(organizacion_id=organizacion_id, **datos.model_dump())
    db.add(amenaza)
    db.flush()
    registrar_evento(db, usuario, "crear", "amenaza_pet", amenaza.id, f"{amenaza.metodologia}: {amenaza.descripcion_amenaza[:80]}")
    db.commit()
    return servicio.amenaza_a_dict(amenaza)


@router.delete("/organizaciones/{organizacion_id}/amenazas-pets/{amenaza_id}")
def eliminar_amenaza_pet(
    organizacion_id: int = Path(ge=1),
    amenaza_id: int = Path(ge=1),
    db: Session = Depends(obtener_db),
    usuario: Usuario = Depends(requerir_rol("admin", "evaluador")),
) -> dict[str, str]:
    _proyecto_o_404(db, organizacion_id)
    servicio.verificar_acceso_proyecto(db, usuario, organizacion_id)
    item = db.get(AmenazaPet, amenaza_id)
    if item is None or item.organizacion_id != organizacion_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "La amenaza/PET no existe en este proyecto.")
    db.delete(item)
    registrar_evento(db, usuario, "eliminar", "amenaza_pet", amenaza_id, item.metodologia)
    db.commit()
    return {"detail": "Amenaza/PET eliminada."}


# ---------------------------------------------------------------- administración: miembros, auditoría y retención


@router.get("/admin/proyectos/{organizacion_id}/miembros", dependencies=[Depends(requerir_rol("admin"))])
def listar_miembros(
    organizacion_id: int = Path(ge=1),
    db: Session = Depends(obtener_db),
) -> list[dict[str, Any]]:
    _proyecto_o_404(db, organizacion_id)
    return servicio.listar_miembros_proyecto(db, organizacion_id)


@router.post("/admin/proyectos/{organizacion_id}/miembros", status_code=status.HTTP_201_CREATED)
def agregar_miembro(
    datos: MiembroEntrada,
    organizacion_id: int = Path(ge=1),
    db: Session = Depends(obtener_db),
    actor: Usuario = Depends(requerir_rol("admin")),
) -> dict[str, Any]:
    _proyecto_o_404(db, organizacion_id)
    usuario = db.get(Usuario, datos.usuario_id)
    if usuario is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "El usuario no existe.")
    servicio.asignar_usuario_proyecto(db, organizacion_id, usuario.id, actor)
    db.commit()
    return {"organizacion_id": organizacion_id, "usuario_id": usuario.id, "correo": usuario.correo, "rol": usuario.rol}


@router.delete("/admin/proyectos/{organizacion_id}/miembros/{usuario_id}")
def quitar_miembro(
    organizacion_id: int = Path(ge=1),
    usuario_id: int = Path(ge=1),
    db: Session = Depends(obtener_db),
    actor: Usuario = Depends(requerir_rol("admin")),
) -> dict[str, str]:
    _proyecto_o_404(db, organizacion_id)
    if not servicio.remover_usuario_proyecto(db, organizacion_id, usuario_id, actor):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "El usuario no estaba asignado a este proyecto.")
    return {"detail": "Acceso al proyecto revocado."}


@router.get("/admin/auditoria", dependencies=[Depends(requerir_rol("admin"))])
def consultar_auditoria(
    entidad: Optional[str] = Query(default=None),
    limite: int = Query(default=100, ge=1, le=500),
    db: Session = Depends(obtener_db),
) -> list[dict[str, Any]]:
    return listar_eventos(db, entidad=entidad, limite=limite)


@router.post("/admin/retencion/purgar")
def ejecutar_purga_retencion(
    db: Session = Depends(obtener_db),
    config: Configuracion = Depends(obtener_configuracion),
    actor: Usuario = Depends(requerir_rol("admin")),
) -> dict[str, Any]:
    return servicio.purgar_evidencias_vencidas(db, config.evidence_dir, actor)
