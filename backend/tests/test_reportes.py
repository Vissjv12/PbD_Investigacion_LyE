import copy
from datetime import date
import json
from io import BytesIO
from pathlib import Path

import pytest
from pypdf import PdfReader

from app.services.reportes import (
    formatear_porcentaje,
    generar_reporte_pdf,
    nombre_archivo_reporte,
)


DATOS = Path(__file__).parent / "datos" / "evaluacion_ejemplo.json"


def cargar_evaluacion() -> dict:
    return json.loads(DATOS.read_text(encoding="utf-8"))


def texto_pdf(contenido: bytes) -> str:
    lector = PdfReader(BytesIO(contenido))
    return "\n".join(pagina.extract_text() or "" for pagina in lector.pages)


def porcentaje_segun_guia(items: list[dict]) -> float | None:
    """Fórmula de la sección 4.5 de la guía, solo para comprobar que los datos simulados son coherentes."""
    total = len(items)
    c = sum(i["valor"] == "C" for i in items)
    p = sum(i["valor"] == "P" for i in items)
    na = sum(i["valor"] == "NA" for i in items)
    if total == na:
        return None
    return (c + 0.5 * p) / (total - na) * 100


def test_datos_de_ejemplo_coherentes_con_la_formula():
    """Evita que el ejemplo declare un porcentaje que sus respuestas no producen (observación de Ricardo)."""
    resumen = cargar_evaluacion()
    items = [item for apartado in resumen["apartados"] for item in apartado["items"]]
    assert resumen["porcentaje"] == pytest.approx(porcentaje_segun_guia(items))
    for apartado in resumen["apartados"]:
        assert apartado["porcentaje"] == pytest.approx(porcentaje_segun_guia(apartado["items"]))


def test_cp_m6_01_genera_reporte_con_resumen_items_y_brechas():
    contenido = generar_reporte_pdf(cargar_evaluacion())
    texto = texto_pdf(contenido)

    assert contenido.startswith(b"%PDF-")
    assert "Organización de ejemplo" in texto
    assert "29110-5-4" in texto
    assert "62,5 %" in texto
    assert "En progreso" in texto
    assert "TE.PM.1.1" in texto
    assert "TE.PM.2.3" in texto
    assert "Registrar y revisar los riesgos" in texto


def test_cp_m6_02_reporte_sin_respuestas_muestra_cero_y_no_iniciado():
    resumen = copy.deepcopy(cargar_evaluacion())
    resumen["porcentaje"] = 0.0
    resumen["estado"] = "No iniciado"
    resumen["brechas"] = []
    for apartado in resumen["apartados"]:
        apartado["porcentaje"] = 0.0
        apartado["items"] = []

    texto = texto_pdf(generar_reporte_pdf(resumen))

    assert "0,0 %" in texto
    assert "No iniciado" in texto


def test_cp_m6_04_todos_no_aplica_genera_reporte_sin_porcentaje():
    resumen = copy.deepcopy(cargar_evaluacion())
    resumen["porcentaje"] = None
    resumen["estado"] = "No aplica"
    resumen["brechas"] = []
    for apartado in resumen["apartados"]:
        apartado["porcentaje"] = None
        for item in apartado["items"]:
            item["valor"] = "NA"

    contenido = generar_reporte_pdf(resumen)
    texto = texto_pdf(contenido)

    assert contenido.startswith(b"%PDF-")
    assert "No aplica" in texto
    assert "%" not in texto.split("Cumplimiento", 1)[1].split("Estado", 1)[0]
    assert "—" in texto.split("Cumplimiento", 1)[1].split("Estado", 1)[0]


@pytest.mark.parametrize(
    ("valor", "esperado"),
    [
        (39.96, "39,9 %"),
        (79.96, "79,9 %"),
        (99.96, "99,9 %"),
        (100.0, "100,0 %"),
        (62.5, "62,5 %"),
        (0.0, "0,0 %"),
        (28.999999999999996, "29,0 %"),  # error de coma flotante de 0,29 × 100
        (None, "—"),
    ],
)
def test_cp_m6_05_porcentaje_truncado_no_alcanza_umbrales(valor, esperado):
    assert formatear_porcentaje(valor) == esperado


def test_cp_m6_05_reporte_no_muestra_40_cuando_el_estado_es_en_inicio():
    resumen = copy.deepcopy(cargar_evaluacion())
    resumen["porcentaje"] = 39.96
    resumen["estado"] = "En inicio"

    texto = texto_pdf(generar_reporte_pdf(resumen))

    assert "39,9 %" in texto
    assert "40,0 %" not in texto
    assert "En inicio" in texto


def test_cp_m6_02_muestra_mensajes_de_tablas_vacias_y_soporta_nulos():
    resumen = {
        "evaluacion": None,
        "organizacion": None,
        "norma": None,
        "porcentaje": 0.0,
        "estado": None,
        "apartados": None,
        "brechas": None,
    }

    contenido = generar_reporte_pdf(resumen, fecha_reporte=date(2026, 12, 1))
    texto = texto_pdf(contenido)

    assert contenido.startswith(b"%PDF-")
    assert "2026-12-01" in texto
    assert "0,0 %" in texto
    assert "No iniciado" in texto
    assert "Sin ítems evaluados." in texto
    assert "No se registran brechas pendientes." in texto


def test_nombre_archivo_reporte_cumple_formato_adr_0003():
    resumen = cargar_evaluacion()
    assert nombre_archivo_reporte(resumen, fecha_reporte=date(2026, 12, 9)) == "reporte-29110-5-4-2026-12-09.pdf"
    assert (
        nombre_archivo_reporte({"norma": {"codigo": "29110-5-6-1 / 5-6-2"}}, fecha_reporte=date(2026, 12, 9))
        == "reporte-29110-5-6-1-5-6-2-2026-12-09.pdf"
    )
    assert nombre_archivo_reporte({}, fecha_reporte=date(2026, 12, 9)) == "reporte-sin-norma-2026-12-09.pdf"
