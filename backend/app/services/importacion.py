"""Importación de fichas de normas (esquema v1.0) a la base de datos.

La usan dos caminos con las mismas reglas (E07a §3, «Importación»):

* al iniciar el backend, para cargar ``contenido/normas/*.json``;
* la ruta ``POST /admin/familias/{id}/normas/importar`` de M7.

Cada importación valida la ficha completa antes de guardar nada y publica una versión nueva e inmutable. Si
la norma ya existe con el mismo contenido, no se crea otra versión.
"""
from __future__ import annotations

import json
import logging
from hashlib import sha256
from functools import lru_cache
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator, FormatChecker
from sqlalchemy.orm import Session

from app.models import Apartado, Familia, Item, Norma, NormaVersion, CargaSemilla
from app.repositories import contenido as repo

log = logging.getLogger(__name__)

MINIMO_ITEMS = 5  # Sección 6 de la guía: al menos 5 ítems por norma.


class FichaNoValida(ValueError):
    """La ficha no cumple el esquema o las reglas de contenido."""

    def __init__(self, errores: list[str]):
        self.errores = errores
        super().__init__("; ".join(errores))


class FichaSinCambios(ValueError):
    """La versión vigente de la norma ya tiene exactamente este contenido."""


@lru_cache(maxsize=4)
def _validador(ruta_esquema: str) -> Draft202012Validator:
    esquema = json.loads(Path(ruta_esquema).read_text(encoding="utf-8"))
    return Draft202012Validator(esquema, format_checker=FormatChecker())


def validar_ficha(ficha: Any, ruta_esquema: Path) -> None:
    """Valida el esquema v1.0 y las reglas que JSON Schema no expresa. Lanza FichaNoValida."""
    if not isinstance(ficha, dict):
        raise FichaNoValida(["La ficha debe ser un objeto JSON."])
    errores = []
    for error in sorted(_validador(str(ruta_esquema)).iter_errors(ficha), key=lambda e: list(e.path)):
        ubicacion = "/".join(str(parte) for parte in error.path) or "(raíz)"
        errores.append(f"{ubicacion}: {error.message}")
    if errores:
        raise FichaNoValida(errores)

    codigos_apartado = [apartado["codigo"] for apartado in ficha["apartados"]]
    if len(codigos_apartado) != len(set(codigos_apartado)):
        errores.append("apartados: hay códigos de apartado repetidos")
    codigos_item = [item["codigo"] for apartado in ficha["apartados"] for item in apartado["items"]]
    if len(codigos_item) != len(set(codigos_item)):
        errores.append("apartados: hay códigos de ítem repetidos dentro de la norma")
    if len(codigos_item) < MINIMO_ITEMS:
        errores.append(f"apartados: la norma tiene {len(codigos_item)} ítems; se exigen al menos {MINIMO_ITEMS}")
    if errores:
        raise FichaNoValida(errores)


def publicar_norma(db: Session, familia: Familia, ficha: dict[str, Any], ruta_esquema: Path) -> Norma:
    """Valida la ficha y publica una versión nueva. No hace commit: lo decide quien llama.

    Lanza FichaNoValida si la ficha no es válida o es de otra familia, y FichaSinCambios si la versión
    vigente ya tiene ese contenido.
    """
    validar_ficha(ficha, ruta_esquema)
    if ficha["familia"] != familia.nombre:
        raise FichaNoValida(
            [f"familia: la ficha es de «{ficha['familia']}» y se está importando en «{familia.nombre}»"]
        )

    grupo = repo.obtener_o_crear_grupo(db, familia, ficha["grupo"])
    norma = repo.obtener_norma(db, familia.id, ficha["codigo"])
    if norma is None:
        norma = Norma(familia_id=familia.id, grupo_id=grupo.id, codigo=ficha["codigo"])
        db.add(norma)
        db.flush()
        numero = 1
    else:
        vigente = repo.ultima_version(db, norma.id)
        if vigente is not None and vigente.ficha_json == ficha:
            raise FichaSinCambios(f"La norma {ficha['codigo']} ya está cargada con este contenido.")
        norma.grupo_id = grupo.id
        numero = (vigente.numero if vigente else 0) + 1

    version = NormaVersion(norma_id=norma.id, numero=numero, ficha_json=ficha)
    db.add(version)
    db.flush()
    for apartado_json in ficha["apartados"]:
        apartado = Apartado(
            norma_version_id=version.id,
            codigo=apartado_json["codigo"],
            nombre=apartado_json["nombre"],
            orden=apartado_json["orden"],
            criterio_pbd=apartado_json.get("criterio_pbd", ""),
            eje_causal=apartado_json.get("eje_causal", ""),
            nivel_riesgo=apartado_json.get("nivel_riesgo", ""),
        )
        db.add(apartado)
        db.flush()
        for item_json in apartado_json["items"]:
            db.add(
                Item(
                    apartado_id=apartado.id,
                    codigo=item_json["codigo"],
                    enunciado=item_json["enunciado"],
                    producto_esperado=item_json["producto_esperado"],
                    rol_responsable=item_json["rol_responsable"],
                    criterio_pbd=item_json.get("criterio_pbd", apartado.criterio_pbd),
                    eje_causal=item_json.get("eje_causal", apartado.eje_causal),
                    fuente_regulatoria=item_json.get("fuente_regulatoria", ""),
                    tipo_evidencia_esperada=item_json.get("tipo_evidencia_esperada", ""),
                )
            )
    db.flush()
    db.refresh(norma)
    return norma


def cargar_directorio(db: Session, directorio: Path, ruta_esquema: Path) -> dict[str, list[str]]:
    """Carga todas las fichas de un directorio. Crea la familia si no existe.

    Cada archivo se guarda en su propia transacción: una ficha con errores se informa y se omite, sin
    impedir que el resto se cargue. Devuelve qué archivos se publicaron, cuáles no cambiaron y cuáles fallaron.
    """
    informe: dict[str, list[str]] = {"publicadas": [], "sin_cambios": [], "errores": []}
    if not directorio.is_dir():
        log.warning("No existe el directorio de contenido %s", directorio)
        return informe
    archivos = sorted(directorio.glob("*.json"), key=lambda ruta: repo.clave_codigo(ruta.stem))
    for archivo in archivos:
        huella = sha256(archivo.read_bytes()).hexdigest()
        semilla = db.get(CargaSemilla, archivo.name)
        if semilla is not None and semilla.huella == huella:
            informe["sin_cambios"].append(archivo.name)
            continue
        try:
            ficha = json.loads(archivo.read_text(encoding="utf-8"))
            nombre_familia = ficha.get("familia") if isinstance(ficha, dict) else None
            if not isinstance(nombre_familia, str) or not nombre_familia.strip():
                raise FichaNoValida(["familia: falta el nombre de la familia"])
            familia = repo.obtener_familia_por_nombre(db, nombre_familia)
            if familia is None:
                familia = Familia(nombre=nombre_familia, descripcion="")
                db.add(familia)
                db.flush()
            publicar_norma(db, familia, ficha, ruta_esquema)
            db.merge(CargaSemilla(archivo=archivo.name, huella=huella))
            db.commit()
            informe["publicadas"].append(archivo.name)
        except FichaSinCambios:
            db.rollback()
            db.merge(CargaSemilla(archivo=archivo.name, huella=huella))
            db.commit()
            informe["sin_cambios"].append(archivo.name)
        except (FichaNoValida, json.JSONDecodeError) as error:
            db.rollback()
            informe["errores"].append(f"{archivo.name}: {error}")
            log.warning("No se cargó %s: %s", archivo.name, error)
    return informe
