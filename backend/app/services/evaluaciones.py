"""Lógica de M4 y M5: organizaciones, evaluaciones, respuestas, historial y resumen de organización.

El porcentaje y el estado nunca se guardan: se calculan al leer, con el motor de cumplimiento (ADR 0002), a partir
de **todos** los ítems de la versión evaluada. Un ítem sin respuesta cuenta como ``None`` (sin responder).
Las rutas (``app.api.evaluaciones`` y ``app.api.organizaciones``) solo validan la petición y llaman a estas funciones.
"""
from __future__ import annotations

from collections import defaultdict
from datetime import date, datetime, timezone
from typing import Any, Optional, Sequence

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.models import (
    Apartado,
    Evaluacion,
    Item,
    NormaVersion,
    Organizacion,
    Respuesta,
    Usuario,
    ahora_utc,
)
from app.repositories.contenido import clave_codigo, ultima_version
from app.services.auditoria import registrar_evento
from app.services.cumplimiento import (
    ResultadoCumplimiento,
    calcular_cumplimiento,
    calcular_cumplimiento_organizacion,
)
from app.services.pbd import asignar_usuario_proyecto, proyectos_accesibles_ids

CAMPOS_RESPUESTA = ("observacion", "responsable", "accion_mejora", "fecha")


class ItemAjeno(Exception):
    """El ítem existe, pero no pertenece a la versión de norma que se está evaluando."""


class ItemInexistente(Exception):
    """El identificador de ítem no existe."""


def fecha_hora_utc(momento: datetime) -> str:
    """ISO 8601 con zona: SQLite devuelve las fechas sin zona, pero todas se guardan en UTC."""
    if momento.tzinfo is None:
        momento = momento.replace(tzinfo=timezone.utc)
    return momento.isoformat()


# ---------------------------------------------------------------- organizaciones


def organizacion_a_dict(organizacion: Organizacion) -> dict[str, Any]:
    return {
        "id": organizacion.id,
        "nombre": organizacion.nombre,
        "numero_personas": organizacion.numero_personas,
        "perfil_objetivo": organizacion.perfil_objetivo,
        "tipo_sistema": organizacion.tipo_sistema,
        "rango_etario": organizacion.rango_etario,
        "finalidad_declarada": organizacion.finalidad_declarada,
        "perfil_riesgo": organizacion.perfil_riesgo,
    }


def listar_organizaciones(db: Session, usuario: Optional[Usuario] = None) -> list[Organizacion]:
    consulta = select(Organizacion).order_by(Organizacion.id)
    if usuario is not None:
        permitidos = proyectos_accesibles_ids(db, usuario)
        if permitidos is not None:
            if not permitidos:
                return []
            consulta = consulta.where(Organizacion.id.in_(permitidos))
    return list(db.scalars(consulta))


def crear_organizacion(
    db: Session,
    nombre: str,
    numero_personas: int = 1,
    perfil_objetivo: str = "Básico",
    tipo_sistema: str = "Mixto",
    rango_etario: str = "No especificado",
    finalidad_declarada: str = "",
    perfil_riesgo: str = "Medio",
    creador: Optional[Usuario] = None,
) -> Organizacion:
    organizacion = Organizacion(
        nombre=nombre,
        numero_personas=numero_personas,
        perfil_objetivo=perfil_objetivo,
        tipo_sistema=tipo_sistema,
        rango_etario=rango_etario,
        finalidad_declarada=finalidad_declarada,
        perfil_riesgo=perfil_riesgo,
    )
    db.add(organizacion)
    db.flush()
    if creador is not None:
        if creador.rol != "admin":
            asignar_usuario_proyecto(db, organizacion.id, creador.id)
        registrar_evento(
            db,
            creador,
            "crear",
            "proyecto",
            organizacion.id,
            f"{organizacion.nombre} ({organizacion.tipo_sistema}, riesgo {organizacion.perfil_riesgo})",
        )
    db.commit()
    return organizacion


# ---------------------------------------------------------------- evaluaciones


def crear_evaluacion(db: Session, organizacion: Organizacion, norma_id: int, evaluador: Usuario) -> Optional[Evaluacion]:
    """Crea una evaluación sobre la versión vigente de la norma, o devuelve None si la norma no tiene versión.

    La fecha y el evaluador salen del servidor y de la sesión, nunca del cliente. Cada evaluación es nueva:
    las anteriores de la misma organización y norma no se tocan (RF-14).
    """
    version = ultima_version(db, norma_id)
    if version is None:
        return None
    evaluacion = Evaluacion(
        organizacion_id=organizacion.id,
        norma_version_id=version.id,
        evaluador_id=evaluador.id,
        fecha=ahora_utc(),
    )
    db.add(evaluacion)
    db.flush()
    registrar_evento(db, evaluador, "crear", "evaluacion", evaluacion.id, f"Proyecto {organizacion.id}, norma {norma_id}")
    db.commit()
    return evaluacion


def evaluacion_a_dict(evaluacion: Evaluacion, norma_id: int) -> dict[str, Any]:
    return {
        "id": evaluacion.id,
        "organizacion_id": evaluacion.organizacion_id,
        "norma_id": norma_id,
        "norma_version_id": evaluacion.norma_version_id,
        "fecha": fecha_hora_utc(evaluacion.fecha),
        "evaluador_id": evaluacion.evaluador_id,
    }


def norma_id_de(db: Session, evaluacion: Evaluacion) -> int:
    return db.scalar(select(NormaVersion.norma_id).where(NormaVersion.id == evaluacion.norma_version_id))


# ---------------------------------------------------------------- respuestas


def guardar_respuesta(
    db: Session, evaluacion: Evaluacion, item_id: int, valor: Optional[str], campos: dict[str, Any]
) -> Respuesta:
    """Crea o actualiza la respuesta de un ítem (una sola por ítem y evaluación).

    ``valor`` ``None`` quita la marca pero conserva la fila (su id, sus evidencias y sus notas). Los campos que
    no vienen en ``campos`` conservan su valor anterior; en el alta quedan con texto vacío y la fecha del día.
    """
    fila = db.execute(
        select(Item, Apartado.norma_version_id).join(Apartado, Apartado.id == Item.apartado_id).where(Item.id == item_id)
    ).first()
    if fila is None:
        raise ItemInexistente(item_id)
    if fila[1] != evaluacion.norma_version_id:
        raise ItemAjeno(item_id)

    respuesta = db.scalar(
        select(Respuesta).where(Respuesta.evaluacion_id == evaluacion.id, Respuesta.item_id == item_id)
    )
    if respuesta is None:
        respuesta = Respuesta(
            evaluacion_id=evaluacion.id,
            item_id=item_id,
            observacion="",
            responsable="",
            accion_mejora="",
            fecha=ahora_utc().date(),
        )
        db.add(respuesta)
    respuesta.valor = valor
    for campo in CAMPOS_RESPUESTA:
        if campo in campos:
            setattr(respuesta, campo, campos[campo])
    db.commit()
    return respuesta


def respuesta_a_dict(respuesta: Respuesta) -> dict[str, Any]:
    fecha: Optional[date] = respuesta.fecha
    return {
        "id": respuesta.id,
        "evaluacion_id": respuesta.evaluacion_id,
        "item_id": respuesta.item_id,
        "valor": respuesta.valor,
        "observacion": respuesta.observacion,
        "responsable": respuesta.responsable,
        "fecha": fecha.isoformat() if fecha else None,
        "accion_mejora": respuesta.accion_mejora,
    }


# ---------------------------------------------------------------- historial y resumen de organización


def _valores_por_evaluacion(db: Session, evaluaciones: Sequence[Evaluacion]) -> dict[int, list[Optional[str]]]:
    """Un valor por ítem de la versión evaluada (``None`` si no se respondió), con dos consultas en total."""
    if not evaluaciones:
        return {}
    items_por_version: dict[int, list[int]] = defaultdict(list)
    versiones = {evaluacion.norma_version_id for evaluacion in evaluaciones}
    for version_id, item_id in db.execute(
        select(Apartado.norma_version_id, Item.id)
        .join(Item, Item.apartado_id == Apartado.id)
        .where(Apartado.norma_version_id.in_(versiones))
        .order_by(Apartado.orden, Item.id)
    ):
        items_por_version[version_id].append(item_id)

    respondidos: dict[int, dict[int, Optional[str]]] = defaultdict(dict)
    for evaluacion_id, item_id, valor in db.execute(
        select(Respuesta.evaluacion_id, Respuesta.item_id, Respuesta.valor).where(
            Respuesta.evaluacion_id.in_([evaluacion.id for evaluacion in evaluaciones])
        )
    ):
        respondidos[evaluacion_id][item_id] = valor

    return {
        evaluacion.id: [respondidos[evaluacion.id].get(item_id) for item_id in items_por_version[evaluacion.norma_version_id]]
        for evaluacion in evaluaciones
    }


def _fila_historial(evaluacion: Evaluacion, resultado: ResultadoCumplimiento) -> dict[str, Any]:
    return {
        "id": evaluacion.id,
        "organizacion_id": evaluacion.organizacion_id,
        "norma_id": evaluacion.version.norma_id,
        "norma_version_id": evaluacion.norma_version_id,
        "fecha": fecha_hora_utc(evaluacion.fecha),
        "evaluador_id": evaluacion.evaluador_id,
        "porcentaje": resultado.porcentaje,
        "estado": resultado.estado,
    }


def _evaluaciones_recientes_primero(
    db: Session,
    organizacion_id: Optional[int] = None,
    norma_id: Optional[int] = None,
    organizaciones_permitidas: Optional[set[int]] = None,
) -> list[Evaluacion]:
    consulta = select(Evaluacion).options(selectinload(Evaluacion.version).selectinload(NormaVersion.norma))
    if organizaciones_permitidas is not None:
        if not organizaciones_permitidas:
            return []
        consulta = consulta.where(Evaluacion.organizacion_id.in_(organizaciones_permitidas))
    if organizacion_id is not None:
        consulta = consulta.where(Evaluacion.organizacion_id == organizacion_id)
    if norma_id is not None:
        consulta = consulta.join(NormaVersion, NormaVersion.id == Evaluacion.norma_version_id).where(
            NormaVersion.norma_id == norma_id
        )
    return list(db.scalars(consulta.order_by(Evaluacion.fecha.desc(), Evaluacion.id.desc())))


def historial(
    db: Session,
    organizacion_id: Optional[int] = None,
    norma_id: Optional[int] = None,
    organizaciones_permitidas: Optional[set[int]] = None,
) -> list[dict[str, Any]]:
    """Evaluaciones de la más reciente a la más antigua (fecha e id descendentes), con su porcentaje y estado."""
    evaluaciones = _evaluaciones_recientes_primero(db, organizacion_id, norma_id, organizaciones_permitidas)
    valores = _valores_por_evaluacion(db, evaluaciones)
    return [_fila_historial(e, calcular_cumplimiento(valores[e.id])) for e in evaluaciones]


def resumen_organizacion(db: Session, organizacion: Organizacion, familia_id: Optional[int] = None) -> dict[str, Any]:
    """Cumplimiento de una organización: promedio simple de sus normas (ADR 0002, sección 4).

    De cada norma cuenta su evaluación más reciente (por fecha y, si empatan, por id). Con ``familia_id`` solo
    entran las normas de esa familia, para no mezclar familias distintas.
    """
    ultima_por_norma: dict[int, Evaluacion] = {}
    for evaluacion in _evaluaciones_recientes_primero(db, organizacion_id=organizacion.id):
        if familia_id is not None and evaluacion.version.norma.familia_id != familia_id:
            continue
        ultima_por_norma.setdefault(evaluacion.version.norma_id, evaluacion)  # la primera es la más reciente

    elegidas = sorted(ultima_por_norma.values(), key=lambda e: clave_codigo(e.version.norma.codigo))
    valores = _valores_por_evaluacion(db, elegidas)
    total = calcular_cumplimiento_organizacion([valores[e.id] for e in elegidas])
    return {
        "organizacion": organizacion_a_dict(organizacion),
        "porcentaje": total.porcentaje,
        "estado": total.estado,
        "conteos": {"c": total.c, "p": total.p, "nc": total.nc, "na": total.na, "sin_responder": total.sin_responder},
        "normas": [_fila_historial(e, calcular_cumplimiento(valores[e.id])) for e in elegidas],
    }
