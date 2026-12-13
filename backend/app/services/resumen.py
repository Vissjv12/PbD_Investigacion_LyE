"""Resumen de una evaluación (M5 y M6), enriquecido con criterios PbD, trazabilidad y contexto AA/PC.

Conserva intacto el motor de cumplimiento puro (ADR 0002) y agrega desglose por criterio PBD-01..PBD-07,
matriz de trazabilidad obligación–requisito–evidencia y alertas de tratamientos, SDKs y amenazas/PETs.
"""
from __future__ import annotations

from collections import defaultdict
from typing import Any, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.models import Apartado, Evaluacion, Evidencia, NormaVersion, Respuesta
from app.repositories.contenido import indice_de
from app.services.cumplimiento import calcular_cumplimiento
from app.services.pbd import resumen_pbd_de_proyecto

ORDEN_BRECHAS = {"NC": 0, "P": 1}


def construir_resumen(db: Session, evaluacion_id: int) -> Optional[dict[str, Any]]:
    """Devuelve el resumen listo para M5 y M6, o None si la evaluación no existe."""
    evaluacion = db.scalar(
        select(Evaluacion)
        .where(Evaluacion.id == evaluacion_id)
        .options(
            selectinload(Evaluacion.organizacion),
            selectinload(Evaluacion.evaluador),
            selectinload(Evaluacion.version)
            .selectinload(NormaVersion.apartados)
            .selectinload(Apartado.items),
        )
    )
    if evaluacion is None:
        return None

    respuestas = {
        respuesta.item_id: respuesta
        for respuesta in db.scalars(select(Respuesta).where(Respuesta.evaluacion_id == evaluacion.id))
    }
    evidencias_por_respuesta: dict[int, list[dict[str, Any]]] = defaultdict(list)
    for ev in db.scalars(
        select(Evidencia)
        .join(Respuesta, Respuesta.id == Evidencia.respuesta_id)
        .where(Respuesta.evaluacion_id == evaluacion.id)
        .order_by(Evidencia.id)
    ):
        evidencias_por_respuesta[ev.respuesta_id].append(
            {
                "id": ev.id,
                "tipo": ev.tipo,
                "descripcion": ev.descripcion,
                "categoria_pbd": ev.categoria_pbd or "otro",
            }
        )

    todos_los_valores: list[Optional[str]] = []
    valores_por_criterio: dict[str, list[Optional[str]]] = defaultdict(list)
    apartados = []
    brechas = []
    matriz_trazabilidad = []

    for apartado in evaluacion.version.apartados:
        items = []
        valores_apartado: list[Optional[str]] = []
        for item in apartado.items:
            respuesta = respuestas.get(item.id)
            valor = respuesta.valor if respuesta else None
            valores_apartado.append(valor)
            criterio = item.criterio_pbd or apartado.criterio_pbd or ""
            eje = item.eje_causal or apartado.eje_causal or ""
            if criterio:
                valores_por_criterio[criterio].append(valor)
            evs = evidencias_por_respuesta.get(respuesta.id, []) if respuesta else []
            items.append(
                {
                    "id": item.id,
                    "codigo": item.codigo,
                    "enunciado": item.enunciado,
                    "producto_esperado": item.producto_esperado,
                    "criterio_pbd": criterio,
                    "eje_causal": eje,
                    "fuente_regulatoria": item.fuente_regulatoria or "",
                    "tipo_evidencia_esperada": item.tipo_evidencia_esperada or "",
                    "valor": valor,
                    "observacion": respuesta.observacion if respuesta else "",
                    "responsable": respuesta.responsable if respuesta else "",
                    "fecha": respuesta.fecha.isoformat() if respuesta and respuesta.fecha else None,
                    "respuesta_id": respuesta.id if respuesta else None,
                    "evidencias": len(evs),
                    "evidencias_detalle": evs,
                    "accion_mejora": respuesta.accion_mejora if respuesta else "",
                }
            )
            matriz_trazabilidad.append(
                {
                    "fuente_regulatoria": item.fuente_regulatoria or evaluacion.version.ficha_json.get("codigo_oficial", ""),
                    "criterio_pbd": criterio or apartado.codigo,
                    "eje_causal": eje or "—",
                    "apartado": f"{apartado.codigo} — {apartado.nombre}",
                    "item_codigo": item.codigo,
                    "enunciado": item.enunciado,
                    "valor": valor or "Sin responder",
                    "responsable": respuesta.responsable if respuesta else "",
                    "fecha": respuesta.fecha.isoformat() if respuesta and respuesta.fecha else None,
                    "evidencias": "; ".join(f"[{e['categoria_pbd']}] {e['descripcion']}" for e in evs) if evs else "Sin evidencia",
                    "accion_mejora": respuesta.accion_mejora if respuesta else "",
                }
            )
            if valor in ORDEN_BRECHAS:
                brechas.append(
                    {
                        "item": item.codigo,
                        "valor": valor,
                        "criterio_pbd": criterio,
                        "eje_causal": eje,
                        "fuente_regulatoria": item.fuente_regulatoria or "",
                        "accion_mejora": respuesta.accion_mejora if respuesta else "",
                    }
                )
        todos_los_valores.extend(valores_apartado)
        apartados.append(
            {
                "codigo": apartado.codigo,
                "nombre": apartado.nombre,
                "criterio_pbd": apartado.criterio_pbd or "",
                "eje_causal": apartado.eje_causal or "",
                "nivel_riesgo": apartado.nivel_riesgo or "",
                "porcentaje": calcular_cumplimiento(valores_apartado).porcentaje,
                "items": items,
            }
        )

    por_criterio_pbd = []
    for codigo_criterio in sorted(valores_por_criterio.keys()):
        res_criterio = calcular_cumplimiento(valores_por_criterio[codigo_criterio])
        por_criterio_pbd.append(
            {
                "codigo": codigo_criterio,
                "porcentaje": res_criterio.porcentaje,
                "estado": res_criterio.estado,
                "conteos": {
                    "c": res_criterio.c,
                    "p": res_criterio.p,
                    "nc": res_criterio.nc,
                    "na": res_criterio.na,
                    "sin_responder": res_criterio.sin_responder,
                },
            }
        )

    resultado = calcular_cumplimiento(todos_los_valores)
    brechas.sort(key=lambda brecha: ORDEN_BRECHAS[brecha["valor"]])
    organizacion = evaluacion.organizacion
    return {
        "evaluacion": {
            "id": evaluacion.id,
            "fecha": evaluacion.fecha.date().isoformat(),
            "evaluador": evaluacion.evaluador.nombre,
        },
        "organizacion": {
            "id": organizacion.id,
            "nombre": organizacion.nombre,
            "numero_personas": organizacion.numero_personas,
            "perfil_objetivo": organizacion.perfil_objetivo,
            "tipo_sistema": organizacion.tipo_sistema,
            "rango_etario": organizacion.rango_etario,
            "finalidad_declarada": organizacion.finalidad_declarada,
            "perfil_riesgo": organizacion.perfil_riesgo,
        },
        "norma": indice_de(evaluacion.version.norma_id, evaluacion.version.ficha_json),
        "porcentaje": resultado.porcentaje,
        "estado": resultado.estado,
        "conteos": {
            "c": resultado.c,
            "p": resultado.p,
            "nc": resultado.nc,
            "na": resultado.na,
            "sin_responder": resultado.sin_responder,
        },
        "apartados": apartados,
        "por_criterio_pbd": por_criterio_pbd,
        "brechas": brechas,
        "matriz_trazabilidad": matriz_trazabilidad,
        "resumen_pbd": resumen_pbd_de_proyecto(db, organizacion.id),
    }
