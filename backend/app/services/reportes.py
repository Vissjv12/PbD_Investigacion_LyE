"""Generación de reportes auditables en PDF, hoja de cálculo XLSX y CSV (M6, RF-09)."""

from __future__ import annotations

import csv
import math
import re
from datetime import date
from html import escape
from io import BytesIO, StringIO
from typing import Any, Mapping, Sequence

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle


def _texto(valor: Any, predeterminado: str = "—") -> str:
    if valor is None or valor == "":
        return predeterminado
    return escape(str(valor))


def _parrafo(valor: Any, estilo: ParagraphStyle, predeterminado: str = "—") -> Paragraph:
    return Paragraph(_texto(valor, predeterminado), estilo)


def formatear_porcentaje(valor: float | None) -> str:
    """Presenta el porcentaje con un decimal, truncado y con coma decimal."""
    if valor is None:
        return "—"
    truncado = math.floor(float(valor) * 10 + 1e-9) / 10
    return f"{truncado:.1f}".replace(".", ",") + " %"


def nombre_archivo_reporte(
    resumen: Mapping[str, Any],
    fecha_reporte: date | None = None,
    extension: str = "pdf",
) -> str:
    norma = resumen.get("norma") or {}
    codigo_crudo = str(norma.get("codigo") or "sin-norma").strip()
    codigo_seguro = re.sub(r"[^A-Za-z0-9._-]+", "-", codigo_crudo).strip("-.") or "sin-norma"
    fecha = (fecha_reporte or date.today()).isoformat()
    ext = re.sub(r"[^a-z0-9]+", "", extension.lower()) or "pdf"
    return f"reporte-{codigo_seguro}-{fecha}.{ext}"


def _estilo_tabla_cabecera() -> list[tuple[Any, ...]]:
    return [
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1f4e78")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#9ca3af")),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("FONTSIZE", (0, 0), (-1, -1), 7),
        ("LEFTPADDING", (0, 0), (-1, -1), 4),
        ("RIGHTPADDING", (0, 0), (-1, -1), 4),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]


def _tabla_resumen(
    resumen: Mapping[str, Any],
    estilo: ParagraphStyle,
    fecha_reporte: date,
) -> Table:
    evaluacion = resumen.get("evaluacion") or {}
    organizacion = resumen.get("organizacion") or {}
    norma = resumen.get("norma") or {}
    estado = resumen.get("estado") or "No iniciado"
    filas = [
        [_parrafo("Proyecto / Organización", estilo), _parrafo(organizacion.get("nombre"), estilo)],
        [
            _parrafo("Perfil AA/PC", estilo),
            _parrafo(
                f"Tipo: {organizacion.get('tipo_sistema') or 'Mixto'} · Rango etario: {organizacion.get('rango_etario') or 'No especificado'} · Riesgo: {organizacion.get('perfil_riesgo') or 'Medio'}",
                estilo,
            ),
        ],
        [_parrafo("Finalidad declarada", estilo), _parrafo(organizacion.get("finalidad_declarada"), estilo)],
        [_parrafo("Marco / Norma", estilo), _parrafo(f"{norma.get('codigo') or '—'} — {norma.get('titulo_resumido') or '—'}", estilo)],
        [_parrafo("Fecha de evaluación", estilo), _parrafo(evaluacion.get("fecha"), estilo)],
        [_parrafo("Fecha de reporte", estilo), _parrafo(fecha_reporte.isoformat(), estilo)],
        [_parrafo("Responsable", estilo), _parrafo(evaluacion.get("evaluador"), estilo)],
        [_parrafo("Cumplimiento", estilo), _parrafo(formatear_porcentaje(resumen.get("porcentaje")), estilo)],
        [_parrafo("Estado", estilo), _parrafo(estado, estilo)],
    ]
    tabla = Table(filas, colWidths=[4.2 * cm, 12.3 * cm])
    tabla.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#e8eef7")),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#6b7280")),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 6),
        ("RIGHTPADDING", (0, 0), (-1, -1), 6),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
    ]))
    return tabla


def generar_reporte_pdf(
    resumen: Mapping[str, Any],
    fecha_reporte: date | None = None,
) -> bytes:
    """Genera un PDF descargable con resumen, criterios PbD, matriz de trazabilidad y anexos AA/PC."""
    fecha_actual = fecha_reporte or date.today()
    salida = BytesIO()
    documento = SimpleDocTemplate(
        salida,
        pagesize=letter,
        rightMargin=1.5 * cm,
        leftMargin=1.5 * cm,
        topMargin=1.5 * cm,
        bottomMargin=1.5 * cm,
        title="Reporte de evaluación PbD-ReqGuide AA/PC",
        author="PbD-ReqGuide AA/PC",
    )
    estilos = getSampleStyleSheet()
    cuerpo = ParagraphStyle("CuerpoReporte", parent=estilos["BodyText"], fontSize=8, leading=10)
    encabezado = ParagraphStyle("Encabezado", parent=estilos["Heading1"], alignment=TA_CENTER, fontSize=15, leading=19)
    subtitulo = ParagraphStyle("Subtitulo", parent=estilos["Heading2"], fontSize=11, leading=14, spaceBefore=10, spaceAfter=5)
    elementos: list[Any] = [
        Paragraph("Reporte de evaluación — PbD-ReqGuide AA/PC", encabezado),
        Spacer(1, 0.3 * cm),
        _tabla_resumen(resumen, cuerpo, fecha_actual),
    ]

    criterios = resumen.get("por_criterio_pbd") or []
    if criterios:
        elementos.append(Paragraph("Cumplimiento por criterio Privacy by Design", subtitulo))
        filas_crit = [[_parrafo(c, cuerpo) for c in ("Criterio PbD", "Cumplimiento", "Estado", "C / P / NC / NA")]]
        for cr in criterios:
            ct = cr.get("conteos") or {}
            filas_crit.append([
                _parrafo(cr.get("codigo"), cuerpo),
                _parrafo(formatear_porcentaje(cr.get("porcentaje")), cuerpo),
                _parrafo(cr.get("estado"), cuerpo),
                _parrafo(f"{ct.get('c', 0)} / {ct.get('p', 0)} / {ct.get('nc', 0)} / {ct.get('na', 0)}", cuerpo),
            ])
        t_crit = Table(filas_crit, repeatRows=1, colWidths=[3.5 * cm, 3.0 * cm, 5.0 * cm, 5.0 * cm])
        t_crit.setStyle(TableStyle(_estilo_tabla_cabecera()))
        elementos.append(t_crit)

    elementos.append(Paragraph("Ítems evaluados y trazabilidad", subtitulo))
    filas_items = [[_parrafo(campo, cuerpo) for campo in ("Apartado / Criterio", "Código", "Ítem", "Resp.", "Responsable", "Fecha")]]
    for apartado in resumen.get("apartados") or []:
        for item in apartado.get("items") or []:
            filas_items.append([
                _parrafo(f"{apartado.get('codigo') or '—'} — {apartado.get('nombre') or '—'}", cuerpo),
                _parrafo(item.get("codigo"), cuerpo),
                _parrafo(item.get("enunciado"), cuerpo),
                _parrafo(item.get("valor"), cuerpo),
                _parrafo(item.get("responsable"), cuerpo),
                _parrafo(item.get("fecha"), cuerpo),
            ])
    estilo_items = _estilo_tabla_cabecera()
    if len(filas_items) == 1:
        filas_items.append([_parrafo("Sin ítems evaluados.", cuerpo), "", "", "", "", ""])
        estilo_items.append(("SPAN", (0, 1), (-1, 1)))
    tabla_items = Table(filas_items, repeatRows=1, colWidths=[3.3 * cm, 2.1 * cm, 5.1 * cm, 1.5 * cm, 2.3 * cm, 2.2 * cm])
    tabla_items.setStyle(TableStyle(estilo_items))
    elementos.append(tabla_items)

    elementos.append(Paragraph("Brechas y acciones de mejora", subtitulo))
    filas_brechas = [[_parrafo(campo, cuerpo) for campo in ("Ítem", "Criterio / Causa", "Respuesta", "Acción de mejora")]]
    for brecha in resumen.get("brechas") or []:
        etiq = " / ".join(p for p in (brecha.get("criterio_pbd"), brecha.get("eje_causal")) if p) or "—"
        filas_brechas.append([
            _parrafo(brecha.get("item"), cuerpo),
            _parrafo(etiq, cuerpo),
            _parrafo(brecha.get("valor"), cuerpo),
            _parrafo(brecha.get("accion_mejora"), cuerpo),
        ])
    estilo_brechas = _estilo_tabla_cabecera()
    if len(filas_brechas) == 1:
        filas_brechas.append([_parrafo("No se registran brechas pendientes.", cuerpo), "", "", ""])
        estilo_brechas.append(("SPAN", (0, 1), (-1, 1)))
    tabla_brechas = Table(filas_brechas, repeatRows=1, colWidths=[3.2 * cm, 2.8 * cm, 2.0 * cm, 8.5 * cm])
    tabla_brechas.setStyle(TableStyle(estilo_brechas))
    elementos.append(tabla_brechas)

    # Anexos PbD del proyecto (tratamientos, SDKs y amenazas/PETs)
    resumen_pbd = resumen.get("resumen_pbd") or {}
    terceros = resumen_pbd.get("terceros") or []
    if terceros:
        elementos.append(Paragraph("Inventario de terceros y SDKs (PBD-05)", subtitulo))
        filas_sdk = [[_parrafo(c, cuerpo) for c in ("SDK / Tercero", "Tipo", "Datos transferidos", "Auditado")]]
        for s in terceros:
            filas_sdk.append([
                _parrafo(f"{s.get('nombre')} ({s.get('proveedor') or '—'})", cuerpo),
                _parrafo(s.get("tipo"), cuerpo),
                _parrafo(s.get("datos_transferidos"), cuerpo),
                _parrafo("Sí" if s.get("auditado") else "No", cuerpo),
            ])
        t_sdk = Table(filas_sdk, repeatRows=1, colWidths=[4.2 * cm, 2.8 * cm, 7.5 * cm, 2.0 * cm])
        t_sdk.setStyle(TableStyle(_estilo_tabla_cabecera()))
        elementos.append(t_sdk)

    amenazas = resumen_pbd.get("amenazas_pets") or []
    if amenazas:
        elementos.append(Paragraph("Modelado de amenazas y PETs (PBD-06)", subtitulo))
        filas_am = [[_parrafo(c, cuerpo) for c in ("Marco", "Amenaza", "PET evaluada", "Estado")]]
        for a in amenazas:
            filas_am.append([
                _parrafo(f"{a.get('metodologia')} ({a.get('severidad')})", cuerpo),
                _parrafo(a.get("descripcion_amenaza"), cuerpo),
                _parrafo(a.get("pet_evaluada"), cuerpo),
                _parrafo(a.get("estado"), cuerpo),
            ])
        t_am = Table(filas_am, repeatRows=1, colWidths=[3.2 * cm, 6.8 * cm, 4.3 * cm, 2.2 * cm])
        t_am.setStyle(TableStyle(_estilo_tabla_cabecera()))
        elementos.append(t_am)

    documento.build(elementos)
    return salida.getvalue()


def _estilizar_hoja(ws) -> None:
    relleno = PatternFill(start_color="1F4E78", end_color="1F4E78", fill_type="solid")
    fuente_cab = Font(color="FFFFFF", bold=True)
    for celda in ws[1]:
        celda.fill = relleno
        celda.font = fuente_cab
        celda.alignment = Alignment(vertical="top", wrap_text=True)
    for fila in ws.iter_rows(min_row=2):
        for celda in fila:
            celda.alignment = Alignment(vertical="top", wrap_text=True)


def generar_reporte_xlsx(
    resumen: Mapping[str, Any],
    historial: Sequence[Mapping[str, Any]] = (),
    fecha_reporte: date | None = None,
) -> bytes:
    """Genera hoja de cálculo XLSX con resumen, matriz de trazabilidad, brechas, anexos PbD e historial."""
    fecha_actual = fecha_reporte or date.today()
    wb = Workbook()

    # 1. Resumen
    ws_res = wb.active
    ws_res.title = "Resumen"
    ws_res.append(["Campo", "Valor"])
    org = resumen.get("organizacion") or {}
    ev = resumen.get("evaluacion") or {}
    norma = resumen.get("norma") or {}
    for k, v in (
        ("Proyecto / Organización", org.get("nombre", "")),
        ("Tipo de sistema", org.get("tipo_sistema", "")),
        ("Rango etario", org.get("rango_etario", "")),
        ("Perfil de riesgo", org.get("perfil_riesgo", "")),
        ("Finalidad declarada", org.get("finalidad_declarada", "")),
        ("Marco / Norma", f"{norma.get('codigo', '')} — {norma.get('titulo_resumido', '')}"),
        ("Fecha de evaluación", ev.get("fecha", "")),
        ("Fecha de reporte", fecha_actual.isoformat()),
        ("Evaluador", ev.get("evaluador", "")),
        ("Cumplimiento", formatear_porcentaje(resumen.get("porcentaje"))),
        ("Estado", resumen.get("estado", "")),
    ):
        ws_res.append([k, v])
    _estilizar_hoja(ws_res)

    # 2. Matriz de trazabilidad
    ws_mat = wb.create_sheet("Matriz_Trazabilidad")
    ws_mat.append([
        "Fuente / Obligación", "Criterio PbD", "Eje Causal", "Apartado",
        "Ítem", "Enunciado", "Respuesta", "Responsable", "Fecha", "Evidencias", "Acción de mejora",
    ])
    for fila in resumen.get("matriz_trazabilidad") or []:
        ws_mat.append([
            fila.get("fuente_regulatoria", ""),
            fila.get("criterio_pbd", ""),
            fila.get("eje_causal", ""),
            fila.get("apartado", ""),
            fila.get("item_codigo", ""),
            fila.get("enunciado", ""),
            fila.get("valor", ""),
            fila.get("responsable", ""),
            fila.get("fecha") or "",
            fila.get("evidencias", ""),
            fila.get("accion_mejora", ""),
        ])
    _estilizar_hoja(ws_mat)

    # 3. Brechas
    ws_br = wb.create_sheet("Brechas")
    ws_br.append(["Ítem", "Criterio PbD", "Eje Causal", "Fuente", "Respuesta", "Acción de mejora"])
    for b in resumen.get("brechas") or []:
        ws_br.append([
            b.get("item", ""),
            b.get("criterio_pbd", ""),
            b.get("eje_causal", ""),
            b.get("fuente_regulatoria", ""),
            b.get("valor", ""),
            b.get("accion_mejora", ""),
        ])
    _estilizar_hoja(ws_br)

    # 4. Anexos PbD
    rpbd = resumen.get("resumen_pbd") or {}
    ws_tr = wb.create_sheet("Tratamientos_Datos")
    ws_tr.append(["Categoría", "Finalidad", "Atributo mínimo", "Retención (días)", "Borrado", "Consentimiento", "Por defecto"])
    for t in rpbd.get("tratamientos") or []:
        ws_tr.append([
            t.get("categoria_dato", ""),
            t.get("finalidad", ""),
            "Sí" if t.get("atributo_minimo") else "No",
            t.get("plazo_retencion_dias") if t.get("plazo_retencion_dias") is not None else "No definido",
            t.get("mecanismo_borrado", ""),
            t.get("consentimiento_verificable", ""),
            "Sí" if t.get("privacidad_por_defecto") else "No",
        ])
    _estilizar_hoja(ws_tr)

    ws_sdk = wb.create_sheet("Terceros_SDK")
    ws_sdk.append(["Nombre", "Tipo", "Proveedor", "Datos transferidos", "Base autorización", "Auditado", "Fecha revisión"])
    for s in rpbd.get("terceros") or []:
        ws_sdk.append([
            s.get("nombre", ""),
            s.get("tipo", ""),
            s.get("proveedor", ""),
            s.get("datos_transferidos", ""),
            s.get("base_autorizacion", ""),
            "Sí" if s.get("auditado") else "No",
            s.get("fecha_revision") or "",
        ])
    _estilizar_hoja(ws_sdk)

    ws_am = wb.create_sheet("Amenazas_PET")
    ws_am.append(["Metodología", "Amenaza", "Severidad", "PET evaluada", "Métricas sesgo/umbral", "Mitigación", "Estado"])
    for a in rpbd.get("amenazas_pets") or []:
        ws_am.append([
            a.get("metodologia", ""),
            a.get("descripcion_amenaza", ""),
            a.get("severidad", ""),
            a.get("pet_evaluada", ""),
            a.get("metricas_sesgo_umbral", ""),
            a.get("mitigacion", ""),
            a.get("estado", ""),
        ])
    _estilizar_hoja(ws_am)

    # 5. Historial comparativo
    ws_hi = wb.create_sheet("Historial")
    ws_hi.append(["Evaluación ID", "Fecha", "Cumplimiento", "Estado"])
    for h in historial:
        ws_hi.append([
            h.get("id", ""),
            h.get("fecha", ""),
            formatear_porcentaje(h.get("porcentaje")),
            h.get("estado", ""),
        ])
    _estilizar_hoja(ws_hi)

    salida = BytesIO()
    wb.save(salida)
    return salida.getvalue()


def generar_reporte_csv(resumen: Mapping[str, Any]) -> bytes:
    """Exporta la matriz de trazabilidad en CSV UTF-8 (con BOM para compatibilidad Excel)."""
    buffer = StringIO()
    escritor = csv.writer(buffer)
    escritor.writerow([
        "Fuente / Obligación", "Criterio PbD", "Eje Causal", "Apartado",
        "Ítem", "Enunciado", "Respuesta", "Responsable", "Fecha", "Evidencias", "Acción de mejora",
    ])
    for fila in resumen.get("matriz_trazabilidad") or []:
        escritor.writerow([
            fila.get("fuente_regulatoria", ""),
            fila.get("criterio_pbd", ""),
            fila.get("eje_causal", ""),
            fila.get("apartado", ""),
            fila.get("item_codigo", ""),
            fila.get("enunciado", ""),
            fila.get("valor", ""),
            fila.get("responsable", ""),
            fila.get("fecha") or "",
            fila.get("evidencias", ""),
            fila.get("accion_mejora", ""),
        ])
    return ("\ufeff" + buffer.getvalue()).encode("utf-8")
