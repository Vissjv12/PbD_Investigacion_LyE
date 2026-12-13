"""Servicios de dominio PbD AA/PC: tratamientos de datos, terceros/SDKs, amenazas/PETs,
permisos granulares por proyecto (RNF-02) y retención de evidencias (RNF-04).
"""
from __future__ import annotations

from datetime import date
from pathlib import Path
from typing import Any, Optional

from fastapi import HTTPException, status
from sqlalchemy import delete, select
from sqlalchemy.orm import Session, selectinload

from app.models import (
    AmenazaPet,
    Evidencia,
    Organizacion,
    TerceroSdk,
    TratamientoDato,
    Usuario,
    UsuarioProyecto,
    ahora_utc,
)
from app.services.auditoria import registrar_evento


# ---------------------------------------------------------------- permisos por proyecto (RNF-02)


def proyectos_accesibles_ids(db: Session, usuario: Usuario) -> Optional[set[int]]:
    """Devuelve None para admin (acceso total) o el conjunto de ids de proyecto asignados."""
    if usuario.rol == "admin":
        return None
    filas = db.scalars(
        select(UsuarioProyecto.organizacion_id).where(UsuarioProyecto.usuario_id == usuario.id)
    ).all()
    return set(filas)


def verificar_acceso_proyecto(db: Session, usuario: Usuario, organizacion_id: int) -> None:
    """Exige pertenencia al proyecto para evaluador y consultor (403 si no está asignado)."""
    if usuario.rol == "admin":
        return
    asignado = db.scalar(
        select(UsuarioProyecto.id).where(
            UsuarioProyecto.usuario_id == usuario.id,
            UsuarioProyecto.organizacion_id == organizacion_id,
        )
    )
    if asignado is None:
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            "No tiene permiso asignado para acceder a este proyecto (mínimo privilegio RNF-02).",
        )


def asignar_usuario_proyecto(
    db: Session, organizacion_id: int, usuario_id: int, actor: Optional[Usuario] = None
) -> UsuarioProyecto:
    existente = db.scalar(
        select(UsuarioProyecto).where(
            UsuarioProyecto.usuario_id == usuario_id,
            UsuarioProyecto.organizacion_id == organizacion_id,
        )
    )
    if existente is not None:
        return existente
    relacion = UsuarioProyecto(usuario_id=usuario_id, organizacion_id=organizacion_id)
    db.add(relacion)
    if actor is not None:
        registrar_evento(
            db,
            actor,
            "asignar_miembro",
            "proyecto",
            organizacion_id,
            f"Usuario {usuario_id} asignado al proyecto {organizacion_id}",
        )
    return relacion


def listar_miembros_proyecto(db: Session, organizacion_id: int) -> list[dict[str, Any]]:
    relaciones = db.scalars(
        select(UsuarioProyecto)
        .where(UsuarioProyecto.organizacion_id == organizacion_id)
        .options(selectinload(UsuarioProyecto.usuario))
        .order_by(UsuarioProyecto.id)
    ).all()
    return [
        {
            "usuario_id": rel.usuario.id,
            "nombre": rel.usuario.nombre,
            "correo": rel.usuario.correo,
            "rol": rel.usuario.rol,
            "habilitado": rel.usuario.habilitado,
        }
        for rel in relaciones
    ]


def remover_usuario_proyecto(
    db: Session, organizacion_id: int, usuario_id: int, actor: Usuario
) -> bool:
    existente = db.scalar(
        select(UsuarioProyecto).where(
            UsuarioProyecto.usuario_id == usuario_id,
            UsuarioProyecto.organizacion_id == organizacion_id,
        )
    )
    if existente is None:
        return False
    db.delete(existente)
    registrar_evento(
        db,
        actor,
        "remover_miembro",
        "proyecto",
        organizacion_id,
        f"Usuario {usuario_id} removido del proyecto {organizacion_id}",
    )
    db.commit()
    return True


# ---------------------------------------------------------------- serializadores PbD


def tratamiento_a_dict(t: TratamientoDato) -> dict[str, Any]:
    return {
        "id": t.id,
        "organizacion_id": t.organizacion_id,
        "categoria_dato": t.categoria_dato,
        "finalidad": t.finalidad,
        "atributo_minimo": t.atributo_minimo,
        "descripcion_atributo": t.descripcion_atributo,
        "plazo_retencion_dias": t.plazo_retencion_dias,
        "mecanismo_borrado": t.mecanismo_borrado,
        "consentimiento_verificable": t.consentimiento_verificable,
        "privacidad_por_defecto": t.privacidad_por_defecto,
    }


def tercero_a_dict(s: TerceroSdk) -> dict[str, Any]:
    return {
        "id": s.id,
        "organizacion_id": s.organizacion_id,
        "nombre": s.nombre,
        "tipo": s.tipo,
        "proveedor": s.proveedor,
        "datos_transferidos": s.datos_transferidos,
        "base_autorizacion": s.base_autorizacion,
        "auditado": s.auditado,
        "fecha_revision": s.fecha_revision.isoformat() if s.fecha_revision else None,
    }


def amenaza_a_dict(a: AmenazaPet) -> dict[str, Any]:
    return {
        "id": a.id,
        "organizacion_id": a.organizacion_id,
        "metodologia": a.metodologia,
        "descripcion_amenaza": a.descripcion_amenaza,
        "severidad": a.severidad,
        "pet_evaluada": a.pet_evaluada,
        "metricas_sesgo_umbral": a.metricas_sesgo_umbral,
        "mitigacion": a.mitigacion,
        "estado": a.estado,
    }


def resumen_pbd_de_proyecto(db: Session, organizacion_id: int) -> dict[str, Any]:
    """Indicadores agregados de los registros PbD de un proyecto AA/PC (para M5 y M6)."""
    tratamientos = list(
        db.scalars(select(TratamientoDato).where(TratamientoDato.organizacion_id == organizacion_id).order_by(TratamientoDato.id))
    )
    terceros = list(
        db.scalars(select(TerceroSdk).where(TerceroSdk.organizacion_id == organizacion_id).order_by(TerceroSdk.id))
    )
    amenazas = list(
        db.scalars(select(AmenazaPet).where(AmenazaPet.organizacion_id == organizacion_id).order_by(AmenazaPet.id))
    )
    return {
        "total_tratamientos": len(tratamientos),
        "tratamientos_sin_retencion": sum(1 for t in tratamientos if t.plazo_retencion_dias is None),
        "tratamientos_sin_consentimiento": sum(1 for t in tratamientos if t.consentimiento_verificable == "pendiente"),
        "tratamientos_no_minimizados": sum(1 for t in tratamientos if not t.atributo_minimo),
        "total_terceros": len(terceros),
        "sdks_no_auditados": sum(1 for s in terceros if not s.auditado),
        "total_amenazas": len(amenazas),
        "amenazas_abiertas": sum(1 for a in amenazas if a.estado == "abierta"),
        "tratamientos": [tratamiento_a_dict(t) for t in tratamientos],
        "terceros": [tercero_a_dict(s) for s in terceros],
        "amenazas_pets": [amenaza_a_dict(a) for a in amenazas],
    }


# ---------------------------------------------------------------- política de retención (RNF-04)


def purgar_evidencias_vencidas(
    db: Session, evidence_dir: Path, actor: Usuario, fecha_corte: Optional[date] = None
) -> dict[str, Any]:
    """Elimina archivos físicos y registros de evidencias cuyo plazo retener_hasta haya vencido."""
    hoy = fecha_corte or ahora_utc().date()
    vencidas = list(
        db.scalars(
            select(Evidencia).where(Evidencia.retener_hasta.is_not(None), Evidencia.retener_hasta < hoy)
        )
    )
    archivos_eliminados = 0
    ids_eliminados: list[int] = []
    for ev in vencidas:
        ids_eliminados.append(ev.id)
        if ev.tipo == "archivo" and ev.ruta:
            destino = evidence_dir / Path(ev.ruta).name
            if destino.is_file():
                destino.unlink(missing_ok=True)
                archivos_eliminados += 1
    if ids_eliminados:
        db.execute(delete(Evidencia).where(Evidencia.id.in_(ids_eliminados)))
    registrar_evento(
        db,
        actor,
        "purgar_retencion",
        "evidencia",
        None,
        f"Purgadas {len(ids_eliminados)} evidencias vencidas (corte {hoy.isoformat()}); archivos borrados: {archivos_eliminados}",
    )
    db.commit()
    return {
        "fecha_corte": hoy.isoformat(),
        "evidencias_purgadas": len(ids_eliminados),
        "archivos_eliminados": archivos_eliminados,
    }
