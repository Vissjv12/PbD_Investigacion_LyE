"""Modelos de datos de PbD-ReqGuide AA/PC (extensión sobre la base ISO-Guía 29110).

Conserva el núcleo extensible por familias y versiones inmutables (NormaVersion) e incorpora las
entidades de dominio Privacy by Design para aplicaciones Age Assurance (AA) y Parental Control (PC):
Proyecto AA/PC (Organizacion extendida), TratamientoDato, TerceroSdk, AmenazaPet,
UsuarioProyecto (RNF-02 mínimo privilegio por proyecto) y AuditoriaEvento (PBD-07 / RNF-05).
"""
from __future__ import annotations

from datetime import date, datetime, timezone
from typing import Any, Optional

from sqlalchemy import Boolean, Date, DateTime, ForeignKey, Integer, JSON, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base

ROLES = ("admin", "evaluador", "consultor")
VALORES_RESPUESTA = ("C", "P", "NC", "NA")
TIPOS_SISTEMA = ("AA", "PC", "Mixto", "General")
PERFILES_RIESGO = ("Bajo", "Medio", "Alto", "Crítico")
CATEGORIAS_EVIDENCIA_PBD = (
    "inventario_datos",
    "flujo_consentimiento",
    "inventario_sdk",
    "modelo_amenazas",
    "prueba_defecto",
    "matriz_trazabilidad",
    "acta_interesados",
    "otro",
)


def ahora_utc() -> datetime:
    return datetime.now(timezone.utc)


# ---------------------------------------------------------------- contenido


class Familia(Base):
    __tablename__ = "familia"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    nombre: Mapped[str] = mapped_column(String(200), unique=True)
    descripcion: Mapped[str] = mapped_column(Text, default="")

    grupos: Mapped[list["GrupoDocumento"]] = relationship(back_populates="familia")
    normas: Mapped[list["Norma"]] = relationship(back_populates="familia")


class CargaSemilla(Base):
    """Huella de archivos ya importados: reiniciar no revierte ediciones/borrados de M7."""

    __tablename__ = "carga_semilla"
    archivo: Mapped[str] = mapped_column(String(300), primary_key=True)
    huella: Mapped[str] = mapped_column(String(64))


class GrupoDocumento(Base):
    __tablename__ = "grupo_documento"
    __table_args__ = (UniqueConstraint("familia_id", "nombre"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    familia_id: Mapped[int] = mapped_column(ForeignKey("familia.id", ondelete="RESTRICT"))
    nombre: Mapped[str] = mapped_column(String(200))
    orden: Mapped[int] = mapped_column(Integer, default=1)

    familia: Mapped[Familia] = relationship(back_populates="grupos")


class Norma(Base):
    __tablename__ = "norma"
    __table_args__ = (UniqueConstraint("familia_id", "codigo"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    familia_id: Mapped[int] = mapped_column(ForeignKey("familia.id", ondelete="RESTRICT"))
    grupo_id: Mapped[int] = mapped_column(ForeignKey("grupo_documento.id", ondelete="RESTRICT"))
    codigo: Mapped[str] = mapped_column(String(100))

    familia: Mapped[Familia] = relationship(back_populates="normas")
    grupo: Mapped[GrupoDocumento] = relationship()
    versiones: Mapped[list["NormaVersion"]] = relationship(
        back_populates="norma", order_by="NormaVersion.numero"
    )

    @property
    def version_vigente(self) -> "NormaVersion":
        return self.versiones[-1]


class NormaVersion(Base):
    __tablename__ = "norma_version"
    __table_args__ = (UniqueConstraint("norma_id", "numero"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    norma_id: Mapped[int] = mapped_column(ForeignKey("norma.id", ondelete="RESTRICT"))
    numero: Mapped[int] = mapped_column(Integer)
    creada_en: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=ahora_utc)
    ficha_json: Mapped[dict[str, Any]] = mapped_column(JSON)

    norma: Mapped[Norma] = relationship(back_populates="versiones")
    apartados: Mapped[list["Apartado"]] = relationship(back_populates="version", order_by="Apartado.orden")


class Apartado(Base):
    __tablename__ = "apartado"
    __table_args__ = (UniqueConstraint("norma_version_id", "codigo"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    norma_version_id: Mapped[int] = mapped_column(ForeignKey("norma_version.id", ondelete="RESTRICT"))
    codigo: Mapped[str] = mapped_column(String(100))
    nombre: Mapped[str] = mapped_column(String(300))
    orden: Mapped[int] = mapped_column(Integer)
    criterio_pbd: Mapped[str] = mapped_column(String(40), default="")
    eje_causal: Mapped[str] = mapped_column(String(40), default="")
    nivel_riesgo: Mapped[str] = mapped_column(String(20), default="")

    version: Mapped[NormaVersion] = relationship(back_populates="apartados")
    items: Mapped[list["Item"]] = relationship(back_populates="apartado", order_by="Item.id")


class Item(Base):
    __tablename__ = "item"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    apartado_id: Mapped[int] = mapped_column(ForeignKey("apartado.id", ondelete="RESTRICT"))
    codigo: Mapped[str] = mapped_column(String(100))
    enunciado: Mapped[str] = mapped_column(Text)
    producto_esperado: Mapped[str] = mapped_column(Text)
    rol_responsable: Mapped[str] = mapped_column(String(200))
    criterio_pbd: Mapped[str] = mapped_column(String(40), default="")
    eje_causal: Mapped[str] = mapped_column(String(40), default="")
    fuente_regulatoria: Mapped[str] = mapped_column(String(200), default="")
    tipo_evidencia_esperada: Mapped[str] = mapped_column(String(60), default="")

    apartado: Mapped[Apartado] = relationship(back_populates="items")


# ---------------------------------------------------------------- usuarios y permisos por proyecto


class Usuario(Base):
    __tablename__ = "usuario"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    nombre: Mapped[str] = mapped_column(String(200))
    correo: Mapped[str] = mapped_column(String(254), unique=True)
    password_hash: Mapped[str] = mapped_column(String(200))
    rol: Mapped[str] = mapped_column(String(20))
    habilitado: Mapped[bool] = mapped_column(Boolean, default=True)


class UsuarioProyecto(Base):
    """Asignación explícita de mínimo privilegio por proyecto (RNF-02)."""

    __tablename__ = "usuario_proyecto"
    __table_args__ = (UniqueConstraint("usuario_id", "organizacion_id"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    usuario_id: Mapped[int] = mapped_column(ForeignKey("usuario.id", ondelete="CASCADE"))
    organizacion_id: Mapped[int] = mapped_column(ForeignKey("organizacion.id", ondelete="CASCADE"))
    creado_en: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=ahora_utc)

    usuario: Mapped[Usuario] = relationship()
    organizacion: Mapped["Organizacion"] = relationship(back_populates="miembros")


# ---------------------------------------------------------------- proyectos AA/PC y evaluaciones


class Organizacion(Base):
    """Entidad Proyecto AA/PC (conserva nombre de tabla organizacion para compatibilidad)."""

    __tablename__ = "organizacion"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    nombre: Mapped[str] = mapped_column(String(300))
    numero_personas: Mapped[int] = mapped_column(Integer, default=1)
    perfil_objetivo: Mapped[str] = mapped_column(String(100), default="Básico")
    tipo_sistema: Mapped[str] = mapped_column(String(20), default="Mixto")
    rango_etario: Mapped[str] = mapped_column(String(60), default="No especificado")
    finalidad_declarada: Mapped[str] = mapped_column(Text, default="")
    perfil_riesgo: Mapped[str] = mapped_column(String(30), default="Medio")

    miembros: Mapped[list["UsuarioProyecto"]] = relationship(back_populates="organizacion")
    tratamientos: Mapped[list["TratamientoDato"]] = relationship(back_populates="organizacion")
    terceros: Mapped[list["TerceroSdk"]] = relationship(back_populates="organizacion")
    amenazas_pets: Mapped[list["AmenazaPet"]] = relationship(back_populates="organizacion")


class Evaluacion(Base):
    __tablename__ = "evaluacion"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    organizacion_id: Mapped[int] = mapped_column(ForeignKey("organizacion.id", ondelete="RESTRICT"))
    norma_version_id: Mapped[int] = mapped_column(ForeignKey("norma_version.id", ondelete="RESTRICT"))
    evaluador_id: Mapped[int] = mapped_column(ForeignKey("usuario.id", ondelete="RESTRICT"))
    fecha: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=ahora_utc)

    organizacion: Mapped[Organizacion] = relationship()
    version: Mapped[NormaVersion] = relationship()
    evaluador: Mapped[Usuario] = relationship()
    respuestas: Mapped[list["Respuesta"]] = relationship(back_populates="evaluacion")


class Respuesta(Base):
    __tablename__ = "respuesta"
    __table_args__ = (UniqueConstraint("evaluacion_id", "item_id"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    evaluacion_id: Mapped[int] = mapped_column(ForeignKey("evaluacion.id", ondelete="RESTRICT"))
    item_id: Mapped[int] = mapped_column(ForeignKey("item.id", ondelete="RESTRICT"))
    valor: Mapped[Optional[str]] = mapped_column(String(2), nullable=True)
    observacion: Mapped[str] = mapped_column(Text, default="")
    responsable: Mapped[str] = mapped_column(String(200), default="")
    fecha: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    accion_mejora: Mapped[str] = mapped_column(Text, default="")

    evaluacion: Mapped[Evaluacion] = relationship(back_populates="respuestas")
    item: Mapped[Item] = relationship()
    evidencias: Mapped[list["Evidencia"]] = relationship(back_populates="respuesta")


class Evidencia(Base):
    __tablename__ = "evidencia"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    respuesta_id: Mapped[int] = mapped_column(ForeignKey("respuesta.id", ondelete="RESTRICT"))
    tipo: Mapped[str] = mapped_column(String(20))  # «archivo» o «enlace»
    ruta: Mapped[str] = mapped_column(Text)
    descripcion: Mapped[str] = mapped_column(Text, default="")
    categoria_pbd: Mapped[str] = mapped_column(String(60), default="otro")
    mime_type: Mapped[str] = mapped_column(String(120), default="")
    creada_en: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=ahora_utc)
    retener_hasta: Mapped[Optional[date]] = mapped_column(Date, nullable=True)

    respuesta: Mapped[Respuesta] = relationship(back_populates="evidencias")


# ---------------------------------------------------------------- dominio PbD AA/PC


class TratamientoDato(Base):
    """Inventario de datos, finalidad, retención y consentimiento verificable (PBD-01, PBD-03, PBD-04)."""

    __tablename__ = "tratamiento_dato"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    organizacion_id: Mapped[int] = mapped_column(ForeignKey("organizacion.id", ondelete="CASCADE"))
    categoria_dato: Mapped[str] = mapped_column(String(120))
    finalidad: Mapped[str] = mapped_column(Text)
    atributo_minimo: Mapped[bool] = mapped_column(Boolean, default=True)
    descripcion_atributo: Mapped[str] = mapped_column(String(200), default="")
    plazo_retencion_dias: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    mecanismo_borrado: Mapped[str] = mapped_column(String(200), default="")
    consentimiento_verificable: Mapped[str] = mapped_column(String(30), default="pendiente")
    privacidad_por_defecto: Mapped[bool] = mapped_column(Boolean, default=True)

    organizacion: Mapped[Organizacion] = relationship(back_populates="tratamientos")


class TerceroSdk(Base):
    """Control de dependencias, terceros y SDKs (PBD-05, C4)."""

    __tablename__ = "tercero_sdk"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    organizacion_id: Mapped[int] = mapped_column(ForeignKey("organizacion.id", ondelete="CASCADE"))
    nombre: Mapped[str] = mapped_column(String(150))
    tipo: Mapped[str] = mapped_column(String(60), default="analitica")
    proveedor: Mapped[str] = mapped_column(String(150), default="")
    datos_transferidos: Mapped[str] = mapped_column(Text, default="")
    base_autorizacion: Mapped[str] = mapped_column(String(200), default="")
    auditado: Mapped[bool] = mapped_column(Boolean, default=False)
    fecha_revision: Mapped[Optional[date]] = mapped_column(Date, nullable=True)

    organizacion: Mapped[Organizacion] = relationship(back_populates="terceros")


class AmenazaPet(Base):
    """Modelado de amenazas (STRIDE/LINDDUN) y evaluación crítica de PETs (PBD-06, C5)."""

    __tablename__ = "amenaza_pet"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    organizacion_id: Mapped[int] = mapped_column(ForeignKey("organizacion.id", ondelete="CASCADE"))
    metodologia: Mapped[str] = mapped_column(String(30), default="LINDDUN")
    descripcion_amenaza: Mapped[str] = mapped_column(Text)
    severidad: Mapped[str] = mapped_column(String(20), default="alta")
    pet_evaluada: Mapped[str] = mapped_column(String(150), default="")
    metricas_sesgo_umbral: Mapped[str] = mapped_column(Text, default="")
    mitigacion: Mapped[str] = mapped_column(Text, default="")
    estado: Mapped[str] = mapped_column(String(20), default="abierta")

    organizacion: Mapped[Organizacion] = relationship(back_populates="amenazas_pets")


# ---------------------------------------------------------------- auditoría (PBD-07 / RNF-05)


class AuditoriaEvento(Base):
    """Bitácora inmutable de cambios y acciones relevantes para trazabilidad continua."""

    __tablename__ = "auditoria_evento"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    fecha_utc: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=ahora_utc)
    usuario_id: Mapped[Optional[int]] = mapped_column(ForeignKey("usuario.id", ondelete="SET NULL"), nullable=True)
    usuario_correo: Mapped[str] = mapped_column(String(254), default="")
    accion: Mapped[str] = mapped_column(String(80))
    entidad: Mapped[str] = mapped_column(String(80))
    entidad_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    detalle: Mapped[str] = mapped_column(Text, default="")
