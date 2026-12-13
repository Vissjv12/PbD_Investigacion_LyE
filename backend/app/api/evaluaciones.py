"""Evaluaciones, respuestas y evidencias (M4) y su resumen e historial (M5).

Aplica RBAC + mínimo privilegio por proyecto (RNF-02), validación MIME real en cargas (RNF-03),
retención configurable de evidencias (RNF-04) y trazabilidad en auditoría (PBD-07 / RNF-05).
"""
from __future__ import annotations

import re
import uuid
from datetime import date
from pathlib import Path as Ruta
from typing import Any, Literal, Optional
from urllib.parse import urlparse

from fastapi import APIRouter, Depends, File, Form, HTTPException, Path, Query, UploadFile, status
from fastapi.responses import FileResponse
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.organizaciones import obtener_organizacion_o_404
from app.auth.seguridad import requerir_rol, usuario_actual
from app.config import Configuracion
from app.dependencias import obtener_configuracion, obtener_db
from app.models import CATEGORIAS_EVIDENCIA_PBD, Evaluacion, Evidencia, Norma, Respuesta, Usuario
from app.services import evaluaciones as servicio
from app.services.auditoria import registrar_evento
from app.services.pbd import proyectos_accesibles_ids, verificar_acceso_proyecto
from app.services.resumen import construir_resumen

router = APIRouter(tags=["evaluaciones"])

LIMITE_ARCHIVO = 10 * 1024 * 1024  # 10 MiB
BLOQUE = 1024 * 1024
LARGO_RESPONSABLE = 200

# Firmas mágicas permitidas para evidencias (RNF-03)
_FIRMAS_BINARIAS: tuple[tuple[bytes, str], ...] = (
    (b"%PDF-", "application/pdf"),
    (b"\x89PNG\r\n\x1a\n", "image/png"),
    (b"\xff\xd8\xff", "image/jpeg"),
    (b"PK\x03\x04", "application/vnd.openxmlformats-officedocument"),
)
_EXTENSIONES_TEXTO = {".txt", ".md", ".csv", ".json", ".yaml", ".yml", ".xml", ".bpmn"}
_FIRMAS_PELIGROSAS = (b"MZ", b"\x7fELF", b"#!/", b"<script", b"<?php")


def _detectar_mime_seguro(encabezado: bytes, filename: Optional[str]) -> str:
    """Valida firma real del archivo contra lista blanca segura (rechaza ejecutables/scripts)."""
    muestra_lower = encabezado[:256].lstrip().lower()
    for firma in _FIRMAS_PELIGROSAS:
        if encabezado.startswith(firma) or muestra_lower.startswith(firma.lower()):
            raise HTTPException(
                status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
                "Tipo de archivo no permitido por política de seguridad (RNF-03).",
            )
    for firma, mime in _FIRMAS_BINARIAS:
        if encabezado.startswith(firma):
            if mime.startswith("application/vnd.openxmlformats"):
                ext = Ruta(filename or "").suffix.lower()
                if ext == ".xlsx":
                    return "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
                if ext == ".docx":
                    return "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
                return "application/zip"
            return mime
    # Texto plano UTF-8 (p. ej. CSV, JSON, YAML, BPMN, TXT, MD)
    ext = Ruta(filename or "").suffix.lower()
    if b"\x00" not in encabezado:
        try:
            encabezado.decode("utf-8")
            if ext in _EXTENSIONES_TEXTO or not ext:
                return "text/plain"
        except UnicodeDecodeError:
            pass
    raise HTTPException(
        status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
        "Formato de archivo no soportado. Use PDF, PNG, JPG, DOCX, XLSX, CSV, JSON, YAML, BPMN o TXT.",
    )


# ---------------------------------------------------------------- cuerpos de entrada


class EvaluacionEntrada(BaseModel):
    model_config = ConfigDict(extra="forbid")
    organizacion_id: int = Field(ge=1)
    norma_id: int = Field(ge=1)


class RespuestaEntrada(BaseModel):
    model_config = ConfigDict(extra="forbid")
    valor: Optional[Literal["C", "P", "NC", "NA"]]
    observacion: str = ""
    responsable: str = ""
    fecha: date = None  # type: ignore[assignment]
    accion_mejora: str = ""

    @field_validator("responsable")
    @classmethod
    def _largo_responsable(cls, valor: str) -> str:
        if len(valor) > LARGO_RESPONSABLE:
            raise ValueError(f"no puede pasar de {LARGO_RESPONSABLE} caracteres")
        return valor


class EvidenciaEntrada(BaseModel):
    model_config = ConfigDict(extra="forbid")
    tipo: Literal["enlace"]
    ruta: str
    descripcion: str
    categoria_pbd: str = "otro"
    retener_hasta: Optional[date] = None

    @field_validator("ruta")
    @classmethod
    def _enlace_http(cls, valor: str) -> str:
        valor = valor.strip()
        partes = urlparse(valor)
        if partes.scheme not in ("http", "https") or not partes.netloc or re.search(r"\s", valor):
            raise ValueError("debe ser un enlace http o https válido")
        return valor

    @field_validator("descripcion")
    @classmethod
    def _descripcion_con_texto(cls, valor: str) -> str:
        if not valor.strip():
            raise ValueError("no puede estar vacía")
        return valor.strip()

    @field_validator("categoria_pbd")
    @classmethod
    def _categoria_valida(cls, valor: str) -> str:
        if valor not in CATEGORIAS_EVIDENCIA_PBD:
            raise ValueError(f"debe ser una de {CATEGORIAS_EVIDENCIA_PBD}")
        return valor


# ---------------------------------------------------------------- búsquedas con 404


def _evaluacion_o_404(db: Session, evaluacion_id: int) -> Evaluacion:
    evaluacion = db.get(Evaluacion, evaluacion_id)
    if evaluacion is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "La evaluación no existe.")
    return evaluacion


def _respuesta_o_404(db: Session, respuesta_id: int) -> Respuesta:
    respuesta = db.get(Respuesta, respuesta_id)
    if respuesta is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "La respuesta no existe.")
    return respuesta


def _evidencia_a_dict(evidencia: Evidencia) -> dict[str, Any]:
    return {
        "id": evidencia.id,
        "respuesta_id": evidencia.respuesta_id,
        "tipo": evidencia.tipo,
        "ruta": evidencia.ruta,
        "descripcion": evidencia.descripcion,
        "categoria_pbd": evidencia.categoria_pbd or "otro",
        "mime_type": evidencia.mime_type or "",
        "retener_hasta": evidencia.retener_hasta.isoformat() if evidencia.retener_hasta else None,
    }


# ---------------------------------------------------------------- evaluaciones


@router.post("/evaluaciones", status_code=status.HTTP_201_CREATED)
def crear_evaluacion(
    datos: EvaluacionEntrada,
    db: Session = Depends(obtener_db),
    usuario: Usuario = Depends(requerir_rol("admin", "evaluador")),
) -> dict[str, Any]:
    organizacion = obtener_organizacion_o_404(db, datos.organizacion_id)
    verificar_acceso_proyecto(db, usuario, organizacion.id)
    if db.get(Norma, datos.norma_id) is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "La norma no existe.")
    evaluacion = servicio.crear_evaluacion(db, organizacion, datos.norma_id, usuario)
    if evaluacion is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "La norma no tiene una versión publicada.")
    return servicio.evaluacion_a_dict(evaluacion, datos.norma_id)


@router.get("/evaluaciones")
def historial_de_evaluaciones(
    organizacion_id: Optional[int] = Query(default=None, ge=1),
    norma_id: Optional[int] = Query(default=None, ge=1),
    db: Session = Depends(obtener_db),
    usuario: Usuario = Depends(usuario_actual),
) -> list[dict[str, Any]]:
    if organizacion_id is not None:
        obtener_organizacion_o_404(db, organizacion_id)
        verificar_acceso_proyecto(db, usuario, organizacion_id)
    if norma_id is not None and db.get(Norma, norma_id) is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "La norma no existe.")
    permitidas = proyectos_accesibles_ids(db, usuario)
    return servicio.historial(db, organizacion_id, norma_id, organizaciones_permitidas=permitidas)


@router.get("/evaluaciones/{evaluacion_id}/resumen")
def resumen_de_evaluacion(
    evaluacion_id: int = Path(ge=1),
    db: Session = Depends(obtener_db),
    usuario: Usuario = Depends(usuario_actual),
) -> dict[str, Any]:
    evaluacion = _evaluacion_o_404(db, evaluacion_id)
    verificar_acceso_proyecto(db, usuario, evaluacion.organizacion_id)
    resumen = construir_resumen(db, evaluacion_id)
    if resumen is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "La evaluación no existe.")
    return resumen


# ---------------------------------------------------------------- respuestas


@router.put("/evaluaciones/{evaluacion_id}/respuestas/{item_id}")
def responder_item(
    datos: RespuestaEntrada,
    evaluacion_id: int = Path(ge=1),
    item_id: int = Path(ge=1),
    db: Session = Depends(obtener_db),
    usuario: Usuario = Depends(requerir_rol("admin", "evaluador")),
) -> dict[str, Any]:
    evaluacion = _evaluacion_o_404(db, evaluacion_id)
    verificar_acceso_proyecto(db, usuario, evaluacion.organizacion_id)
    campos = {c: getattr(datos, c) for c in servicio.CAMPOS_RESPUESTA if c in datos.model_fields_set}
    try:
        respuesta = servicio.guardar_respuesta(db, evaluacion, item_id, datos.valor, campos)
    except servicio.ItemInexistente:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "El ítem no existe.") from None
    except servicio.ItemAjeno:
        raise HTTPException(422, "item: no pertenece a la norma de esta evaluación") from None
    registrar_evento(db, usuario, "responder", "respuesta", respuesta.id, f"Evaluación {evaluacion_id}, ítem {item_id} -> {datos.valor}")
    db.commit()
    return servicio.respuesta_a_dict(respuesta)


# ---------------------------------------------------------------- evidencias


@router.post("/respuestas/{respuesta_id}/evidencias", status_code=status.HTTP_201_CREATED)
def registrar_enlace(
    datos: EvidenciaEntrada,
    respuesta_id: int = Path(ge=1),
    db: Session = Depends(obtener_db),
    usuario: Usuario = Depends(requerir_rol("admin", "evaluador")),
) -> dict[str, Any]:
    respuesta = _respuesta_o_404(db, respuesta_id)
    verificar_acceso_proyecto(db, usuario, respuesta.evaluacion.organizacion_id)
    evidencia = Evidencia(
        respuesta_id=respuesta_id,
        tipo="enlace",
        ruta=datos.ruta,
        descripcion=datos.descripcion,
        categoria_pbd=datos.categoria_pbd,
        retener_hasta=datos.retener_hasta,
    )
    db.add(evidencia)
    db.flush()
    registrar_evento(db, usuario, "adjuntar_enlace", "evidencia", evidencia.id, f"Categoría {evidencia.categoria_pbd}")
    db.commit()
    return _evidencia_a_dict(evidencia)


@router.get("/respuestas/{respuesta_id}/evidencias")
def consultar_evidencias(
    respuesta_id: int = Path(ge=1),
    db: Session = Depends(obtener_db),
    usuario: Usuario = Depends(usuario_actual),
) -> list[dict[str, Any]]:
    respuesta = _respuesta_o_404(db, respuesta_id)
    verificar_acceso_proyecto(db, usuario, respuesta.evaluacion.organizacion_id)
    evidencias = db.scalars(select(Evidencia).where(Evidencia.respuesta_id == respuesta_id).order_by(Evidencia.id))
    return [_evidencia_a_dict(e) for e in evidencias]


def _nombre_para_mostrar(nombre: Optional[str]) -> str:
    limpio = re.sub(r"[\x00-\x1f\x7f]", "", Ruta((nombre or "").replace("\\", "/")).name).strip()
    return limpio[:200]


@router.post("/respuestas/{respuesta_id}/archivos", status_code=status.HTTP_201_CREATED)
def adjuntar_archivo(
    respuesta_id: int = Path(ge=1),
    archivo: UploadFile = File(...),
    descripcion: str = Form(default=""),
    categoria_pbd: str = Form(default="otro"),
    retener_hasta: Optional[date] = Form(default=None),
    db: Session = Depends(obtener_db),
    config: Configuracion = Depends(obtener_configuracion),
    usuario: Usuario = Depends(requerir_rol("admin", "evaluador")),
) -> dict[str, Any]:
    respuesta = _respuesta_o_404(db, respuesta_id)
    verificar_acceso_proyecto(db, usuario, respuesta.evaluacion.organizacion_id)
    if categoria_pbd not in CATEGORIAS_EVIDENCIA_PBD:
        raise HTTPException(422, f"categoria_pbd: debe ser una de {CATEGORIAS_EVIDENCIA_PBD}")
    config.evidence_dir.mkdir(parents=True, exist_ok=True)
    nombre = uuid.uuid4().hex
    destino = config.evidence_dir / nombre
    total = 0
    encabezado = b""
    try:
        with destino.open("wb") as salida:
            while bloque := archivo.file.read(BLOQUE):
                if not encabezado:
                    encabezado = bloque[:4096]
                total += len(bloque)
                if total > LIMITE_ARCHIVO:
                    raise HTTPException(413, "El archivo supera el máximo de 10 MiB.")
                salida.write(bloque)
        if total == 0:
            raise HTTPException(422, "archivo: está vacío")
        mime_real = _detectar_mime_seguro(encabezado, archivo.filename)
        evidencia = Evidencia(
            respuesta_id=respuesta_id,
            tipo="archivo",
            ruta=nombre,
            descripcion=descripcion.strip() or _nombre_para_mostrar(archivo.filename) or "Archivo adjunto",
            categoria_pbd=categoria_pbd,
            mime_type=mime_real,
            retener_hasta=retener_hasta,
        )
        db.add(evidencia)
        db.flush()
        registrar_evento(db, usuario, "adjuntar_archivo", "evidencia", evidencia.id, f"{evidencia.categoria_pbd} ({mime_real})")
        db.commit()
    except BaseException:
        destino.unlink(missing_ok=True)
        db.rollback()
        raise
    return _evidencia_a_dict(evidencia)


@router.get("/evidencias/{evidencia_id}/descargar")
def descargar_evidencia(
    evidencia_id: int = Path(ge=1),
    db: Session = Depends(obtener_db),
    config: Configuracion = Depends(obtener_configuracion),
    usuario: Usuario = Depends(usuario_actual),
) -> FileResponse:
    """Descarga autenticada de archivo de evidencia (con verificación de acceso al proyecto)."""
    evidencia = db.get(Evidencia, evidencia_id)
    if evidencia is None or evidencia.tipo != "archivo":
        raise HTTPException(status.HTTP_404_NOT_FOUND, "El archivo de evidencia no existe.")
    verificar_acceso_proyecto(db, usuario, evidencia.respuesta.evaluacion.organizacion_id)
    destino = config.evidence_dir / Ruta(evidencia.ruta).name
    if not destino.is_file():
        raise HTTPException(status.HTTP_404_NOT_FOUND, "El archivo no está disponible en el almacenamiento.")
    nombre_seguro = re.sub(r"[^A-Za-z0-9._-]+", "-", evidencia.descripcion or "evidencia").strip("-.") or "evidencia"
    return FileResponse(
        path=destino,
        media_type=evidencia.mime_type or "application/octet-stream",
        filename=nombre_seguro,
    )
