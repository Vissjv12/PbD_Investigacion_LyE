"""Bitácora de auditoría de cambios (PBD-07 / RNF-05)."""
from __future__ import annotations

from datetime import timezone
from typing import Any, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import AuditoriaEvento, Usuario, ahora_utc


def _iso_utc(momento) -> str:
    if momento.tzinfo is None:
        momento = momento.replace(tzinfo=timezone.utc)
    return momento.isoformat()


def registrar_evento(
    db: Session,
    usuario: Optional[Usuario],
    accion: str,
    entidad: str,
    entidad_id: Optional[int] = None,
    detalle: str = "",
) -> AuditoriaEvento:
    """Agrega un evento a la bitácora en la transacción actual (no hace commit)."""
    evento = AuditoriaEvento(
        fecha_utc=ahora_utc(),
        usuario_id=usuario.id if usuario else None,
        usuario_correo=usuario.correo if usuario else "sistema",
        accion=accion,
        entidad=entidad,
        entidad_id=entidad_id,
        detalle=detalle[:1000],
    )
    db.add(evento)
    return evento


def evento_a_dict(evento: AuditoriaEvento) -> dict[str, Any]:
    return {
        "id": evento.id,
        "fecha_utc": _iso_utc(evento.fecha_utc),
        "usuario_id": evento.usuario_id,
        "usuario_correo": evento.usuario_correo,
        "accion": evento.accion,
        "entidad": evento.entidad,
        "entidad_id": evento.entidad_id,
        "detalle": evento.detalle,
    }


def listar_eventos(
    db: Session,
    entidad: Optional[str] = None,
    limite: int = 100,
) -> list[dict[str, Any]]:
    consulta = select(AuditoriaEvento)
    if entidad:
        consulta = consulta.where(AuditoriaEvento.entidad == entidad)
    eventos = db.scalars(consulta.order_by(AuditoriaEvento.id.desc()).limit(min(max(limite, 1), 500)))
    return [evento_a_dict(e) for e in eventos]
