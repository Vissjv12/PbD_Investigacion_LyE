"""Gestión de usuarios M7. Se deshabilita en lugar de borrar la autoría histórica."""
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Path
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.auth.seguridad import cifrar_password, normalizar_correo, requerir_rol
from app.dependencias import obtener_db
from app.models import Usuario
from app.services.auditoria import registrar_evento

router = APIRouter(prefix="/admin/usuarios", tags=["admin"], dependencies=[Depends(requerir_rol("admin"))])


class UsuarioEntrada(BaseModel):
    model_config = ConfigDict(extra="forbid")
    nombre: str = Field(min_length=1, max_length=200)
    correo: str = Field(min_length=3, max_length=254, pattern=r"^[^@\s]+@[^@\s]+$")
    rol: Literal["admin", "evaluador", "consultor"]
    habilitado: bool = True
    password: str | None = None

    @field_validator("nombre")
    @classmethod
    def nombre_valido(cls, valor):
        if not valor.strip():
            raise ValueError("El nombre no puede estar vacío")
        return valor.strip()

    @field_validator("password")
    @classmethod
    def password_valido(cls, valor):
        if valor is not None and not (8 <= len(valor) and len(valor.encode("utf-8")) <= 72):
            raise ValueError("La contraseña debe tener al menos 8 caracteres y no superar 72 bytes UTF-8")
        return valor


def publico(u: Usuario):
    return {"id": u.id, "nombre": u.nombre, "correo": u.correo, "rol": u.rol, "habilitado": u.habilitado}


def guardar(db: Session):
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "El correo ya está registrado.") from None


@router.get("")
def listar(db: Session = Depends(obtener_db)):
    return [publico(u) for u in db.scalars(select(Usuario).order_by(Usuario.id))]


@router.post("", status_code=201)
def crear(datos: UsuarioEntrada, db: Session = Depends(obtener_db), actor: Usuario = Depends(requerir_rol("admin"))):
    if datos.password is None:
        raise HTTPException(422, "La contraseña es obligatoria al crear un usuario.")
    u = Usuario(nombre=datos.nombre, correo=normalizar_correo(datos.correo), rol=datos.rol,
                habilitado=datos.habilitado, password_hash=cifrar_password(datos.password))
    db.add(u)
    try:
        db.flush()
        registrar_evento(db, actor, "crear", "usuario", u.id, f"{u.correo} ({u.rol})")
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "El correo ya está registrado.") from None
    guardar(db)
    return publico(u)


@router.put("/{usuario_id}")
def editar(datos: UsuarioEntrada, usuario_id: int = Path(ge=1), db: Session = Depends(obtener_db),
           actor: Usuario = Depends(requerir_rol("admin"))):
    u = db.get(Usuario, usuario_id)
    if u is None:
        raise HTTPException(404, "El usuario no existe.")
    if u.id == actor.id and (not datos.habilitado or datos.rol != "admin"):
        raise HTTPException(409, "No puede retirar su propio acceso de administrador.")
    u.nombre, u.correo, u.rol, u.habilitado = datos.nombre, normalizar_correo(datos.correo), datos.rol, datos.habilitado
    if datos.password is not None:
        u.password_hash = cifrar_password(datos.password)
    registrar_evento(db, actor, "editar", "usuario", u.id, f"{u.correo} ({u.rol}, habilitado={u.habilitado})")
    guardar(db)
    return publico(u)


@router.delete("/{usuario_id}")
def deshabilitar(usuario_id: int = Path(ge=1), db: Session = Depends(obtener_db),
                 actor: Usuario = Depends(requerir_rol("admin"))):
    u = db.get(Usuario, usuario_id)
    if u is None:
        raise HTTPException(404, "El usuario no existe.")
    if u.id == actor.id:
        raise HTTPException(409, "No puede deshabilitar su propia cuenta.")
    u.habilitado = False
    registrar_evento(db, actor, "deshabilitar", "usuario", u.id, u.correo)
    guardar(db)
    return publico(u)
