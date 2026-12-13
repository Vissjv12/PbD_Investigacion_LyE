"""Administración de contenido, base de M7 (RF-15, RF-16). Solo rol admin.

Crear/editar/eliminar familias y publicar o retirar contenido; las evaluaciones bloquean el borrado
y las modificaciones publican versiones para conservar el historial.
"""
from __future__ import annotations

import json
from copy import deepcopy
from typing import Any

import yaml
from fastapi import APIRouter, Depends, HTTPException, Path, Request, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session
from sqlalchemy import select, delete
from sqlalchemy.exc import IntegrityError

from app.auth.seguridad import requerir_rol
from app.config import Configuracion
from app.dependencias import obtener_configuracion, obtener_db
from app.models import Familia, Norma, NormaVersion, GrupoDocumento, Apartado, Item, Evaluacion, Usuario
from app.repositories import contenido as repo
from app.services.auditoria import registrar_evento
from app.services.importacion import FichaNoValida, FichaSinCambios, publicar_norma

router = APIRouter(prefix="/admin", tags=["admin"], dependencies=[Depends(requerir_rol("admin"))])


class FamiliaEntrada(BaseModel):
    model_config = ConfigDict(extra="forbid")
    nombre: str = Field(min_length=1)
    descripcion: str


def familia_existente(db, familia_id):
    familia = db.get(Familia, familia_id)
    if familia is None:
        raise HTTPException(404, "La familia no existe.")
    return familia


def eliminar_normas(db, normas):
    ids = [n.id for n in normas]
    versiones = list(db.scalars(select(NormaVersion.id).where(NormaVersion.norma_id.in_(ids))))
    if db.scalar(select(Evaluacion.id).where(Evaluacion.norma_version_id.in_(versiones)).limit(1)):
        raise HTTPException(409, "El contenido tiene evaluaciones; se conserva el historial.")
    apartados = list(db.scalars(select(Apartado.id).where(Apartado.norma_version_id.in_(versiones))))
    db.execute(delete(Item).where(Item.apartado_id.in_(apartados)))
    db.execute(delete(Apartado).where(Apartado.id.in_(apartados)))
    db.execute(delete(NormaVersion).where(NormaVersion.id.in_(versiones)))
    db.execute(delete(Norma).where(Norma.id.in_(ids)))


@router.put("/familias/{familia_id}")
def editar_familia(datos: "FamiliaEntrada", familia_id: int = Path(ge=1),
                   db: Session = Depends(obtener_db), config: Configuracion = Depends(obtener_configuracion)):
    familia = familia_existente(db, familia_id)
    nombre = datos.nombre.strip()
    if not nombre:
        raise HTTPException(422, "El nombre no puede estar vacío.")
    repetida = repo.obtener_familia_por_nombre(db, nombre)
    if repetida and repetida.id != familia.id:
        raise HTTPException(409, "Ya existe una familia con ese nombre.")
    normas = repo.listar_normas(db, familia.id)
    fichas = [deepcopy(n.version_vigente.ficha_json) for n in normas] if nombre != familia.nombre else []
    familia.nombre, familia.descripcion = nombre, datos.descripcion
    try:
        for ficha in fichas:
            ficha["familia"] = nombre
            publicar_norma(db, familia, ficha, config.esquema_norma)
        db.commit()
    except FichaNoValida as e:
        db.rollback()
        raise HTTPException(422, "; ".join(e.errores)) from None
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Conflicto al actualizar la familia.") from None
    return {"id": familia.id, "nombre": familia.nombre, "descripcion": familia.descripcion}


@router.delete("/familias/{familia_id}")
def eliminar_familia(familia_id: int = Path(ge=1), db: Session = Depends(obtener_db)):
    familia_existente(db, familia_id)
    eliminar_normas(db, repo.listar_normas(db, familia_id))
    db.execute(delete(GrupoDocumento).where(GrupoDocumento.familia_id == familia_id))
    db.execute(delete(Familia).where(Familia.id == familia_id))
    db.commit()
    return {"detail": "Familia y contenido no evaluado eliminados."}


@router.delete("/familias/{familia_id}/normas/{codigo}")
def eliminar_norma(familia_id: int = Path(ge=1), codigo: str = Path(min_length=1), db: Session = Depends(obtener_db)):
    familia_existente(db, familia_id)
    norma = repo.obtener_norma(db, familia_id, codigo)
    if norma is None:
        raise HTTPException(404, "La norma no existe en esta familia.")
    eliminar_normas(db, [norma])
    db.commit()
    return {"detail": "Norma no evaluada eliminada."}


def retirar_contenido(db, config, familia_id, codigo, apartado, item=None):
    familia = familia_existente(db, familia_id)
    norma = repo.obtener_norma(db, familia_id, codigo)
    if norma is None:
        raise HTTPException(404, "La norma no existe.")
    ficha = deepcopy(norma.version_vigente.ficha_json)
    ap = next((a for a in ficha["apartados"] if a["codigo"] == apartado), None)
    if ap is None or (item is not None and not any(i["codigo"] == item for i in ap["items"])):
        raise HTTPException(404, "El apartado o ítem no existe en esta norma.")
    versiones = select(NormaVersion.id).where(NormaVersion.norma_id == norma.id)
    if db.scalar(select(Evaluacion.id).where(Evaluacion.norma_version_id.in_(versiones)).limit(1)):
        raise HTTPException(409, "La norma tiene evaluaciones; no se retira contenido utilizado.")
    if item is None:
        ficha["apartados"] = [a for a in ficha["apartados"] if a["codigo"] != apartado]
    else:
        ap["items"] = [i for i in ap["items"] if i["codigo"] != item]
    try:
        publicar_norma(db, familia, ficha, config.esquema_norma)
        db.commit()
    except FichaNoValida as e:
        db.rollback()
        raise HTTPException(422, "; ".join(e.errores)) from None
    return {"detail": "Nueva versión publicada sin el contenido seleccionado."}


@router.delete("/familias/{familia_id}/normas/{codigo}/apartados/{apartado}")
def eliminar_apartado(familia_id: int = Path(ge=1), codigo: str = Path(min_length=1), apartado: str = Path(min_length=1), db: Session = Depends(obtener_db),
                      config: Configuracion = Depends(obtener_configuracion)):
    return retirar_contenido(db, config, familia_id, codigo, apartado)


@router.delete("/familias/{familia_id}/normas/{codigo}/apartados/{apartado}/items/{item}")
def eliminar_item(familia_id: int = Path(ge=1), codigo: str = Path(min_length=1), apartado: str = Path(min_length=1), item: str = Path(min_length=1), db: Session = Depends(obtener_db),
                  config: Configuracion = Depends(obtener_configuracion)):
    return retirar_contenido(db, config, familia_id, codigo, apartado, item)




@router.post("/familias", status_code=status.HTTP_201_CREATED)
def crear_familia(datos: FamiliaEntrada, db: Session = Depends(obtener_db)) -> dict[str, Any]:
    nombre = datos.nombre.strip()
    if not nombre:
        raise HTTPException(422, "nombre: no puede estar vacío")
    if repo.obtener_familia_por_nombre(db, nombre) is not None:
        raise HTTPException(422, "nombre: ya existe una familia con ese nombre")
    familia = Familia(nombre=nombre, descripcion=datos.descripcion)
    db.add(familia)
    db.commit()
    return {"id": familia.id, "nombre": familia.nombre, "descripcion": familia.descripcion}


@router.post("/familias/{familia_id}/normas/importar", status_code=status.HTTP_201_CREATED)
async def importar_norma(
    request: Request,
    familia_id: int = Path(ge=1),
    db: Session = Depends(obtener_db),
    config: Configuracion = Depends(obtener_configuracion),
    actor: Usuario = Depends(requerir_rol("admin")),
) -> dict[str, Any]:
    """Importa una ficha JSON o YAML en una transacción atómica y publica una versión nueva."""
    familia = repo.obtener_familia(db, familia_id)
    if familia is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "La familia no existe.")
    cuerpo = await request.body()
    tipo = request.headers.get("content-type", "").split(";")[0].strip().lower()
    try:
        if tipo in ("application/yaml", "application/x-yaml", "text/yaml"):
            ficha = yaml.safe_load(cuerpo.decode("utf-8"))
        else:
            ficha = json.loads(cuerpo.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError, yaml.YAMLError):
        raise HTTPException(422, "El cuerpo no es un JSON o YAML válido.") from None
    try:
        norma = publicar_norma(db, familia, ficha, config.esquema_norma)
        registrar_evento(db, actor, "importar", "norma", norma.id, f"{familia.nombre} / {norma.codigo}")
        db.commit()
    except FichaNoValida as error:
        db.rollback()
        raise HTTPException(422, "; ".join(error.errores)) from None
    except FichaSinCambios as error:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, str(error)) from None
    return repo.indice_de(norma.id, ficha)
