"""Reporte descargable de una evaluación en PDF, XLSX o CSV (M6, RF-09).

Exige sesión y acceso al proyecto (RNF-02).
"""
from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Path, Query, status
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.auth.seguridad import usuario_actual
from app.dependencias import obtener_db
from app.models import Evaluacion, Usuario
from app.services import evaluaciones as servicio_eval
from app.services.pbd import verificar_acceso_proyecto
from app.services.reportes import (
    generar_reporte_csv,
    generar_reporte_pdf,
    generar_reporte_xlsx,
    nombre_archivo_reporte,
)
from app.services.resumen import construir_resumen

router = APIRouter(tags=["reportes"])


@router.get(
    "/evaluaciones/{evaluacion_id}/reporte",
    response_class=Response,
    responses={
        200: {
            "content": {
                "application/pdf": {},
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet": {},
                "text/csv": {},
            }
        }
    },
)
def descargar_reporte(
    evaluacion_id: int = Path(ge=1),
    formato: Literal["pdf", "xlsx", "csv"] = Query(default="pdf"),
    db: Session = Depends(obtener_db),
    usuario: Usuario = Depends(usuario_actual),
) -> Response:
    """Genera PDF, XLSX o CSV a partir del mismo resumen que muestra M5, sin recalcular."""
    evaluacion = db.get(Evaluacion, evaluacion_id)
    if evaluacion is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "La evaluación no existe.")
    verificar_acceso_proyecto(db, usuario, evaluacion.organizacion_id)
    resumen = construir_resumen(db, evaluacion_id)
    if resumen is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "La evaluación no existe.")

    nombre = nombre_archivo_reporte(resumen, extension=formato)
    if formato == "xlsx":
        norma_id = (resumen.get("norma") or {}).get("id")
        hist = servicio_eval.historial(db, evaluacion.organizacion_id, norma_id)
        return Response(
            content=generar_reporte_xlsx(resumen, hist),
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={"Content-Disposition": f'attachment; filename="{nombre}"'},
        )
    if formato == "csv":
        return Response(
            content=generar_reporte_csv(resumen),
            media_type="text/csv; charset=utf-8",
            headers={"Content-Disposition": f'attachment; filename="{nombre}"'},
        )
    return Response(
        content=generar_reporte_pdf(resumen),
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{nombre}"'},
    )
