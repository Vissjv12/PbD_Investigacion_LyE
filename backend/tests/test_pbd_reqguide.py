"""Pruebas integrales de la arquitectura PbD-ReqGuide AA/PC (M1-M7, RNF-01..RNF-06)."""
from __future__ import annotations

from datetime import date, timedelta
from io import BytesIO

from openpyxl import load_workbook

from tests.conftest import token


def test_catalogo_pbd_coexiste_con_iso_y_filtra_por_causa(cliente):
    familias = cliente.get("/familias").json()
    nombres = {f["nombre"]: f["id"] for f in familias}
    assert "ISO/IEC 29110" in nombres
    assert "PbD-ReqGuide AA/PC" in nombres

    pbd_id = nombres["PbD-ReqGuide AA/PC"]
    todas = cliente.get(f"/familias/{pbd_id}/normas").json()
    codigos = {n["codigo"] for n in todas}
    assert {"pbd-aapc-base", "iso-29100", "owasp-a04", "gdpr-menores"}.issubset(codigos)

    c4 = cliente.get(f"/familias/{pbd_id}/normas", params={"causa": "C4", "aplicabilidad": "AA"}).json()
    assert {n["codigo"] for n in c4} == {"pbd-aapc-base", "gdpr-menores"}

    ficha = cliente.get(f"/familias/{pbd_id}/normas/pbd-aapc-base").json()
    assert len(ficha["apartados"]) == 7
    assert len(ficha["glosario"]) >= 3


def test_permisos_granulares_por_proyecto_rnf02(cliente, cabecera_admin, crear_usuario):
    eval_cred = crear_usuario("evaluador", "eval1@pbd.local")
    cons_cred = crear_usuario("consultor", "cons1@pbd.local")
    h_eval = token(cliente, **eval_cred)
    h_cons = token(cliente, **cons_cred)

    # Admin crea un proyecto AA/PC
    r_org = cliente.post(
        "/organizaciones",
        headers=cabecera_admin,
        json={
            "nombre": "KidSafe Verifier",
            "numero_personas": 6,
            "perfil_objetivo": "Básico",
            "tipo_sistema": "AA",
            "rango_etario": "<13 años",
            "finalidad_declarada": "Verificar umbral >=13 sin biometría persistente",
            "perfil_riesgo": "Alto",
        },
    )
    assert r_org.status_code == 201, r_org.text
    org_id = r_org.json()["id"]
    assert r_org.json()["tipo_sistema"] == "AA"

    # Sin asignación, consultor y evaluador no ven el proyecto y reciben 403
    assert cliente.get("/organizaciones", headers=h_cons).json() == []
    assert cliente.get(f"/organizaciones/{org_id}/resumen", headers=h_cons).status_code == 403
    assert cliente.get(f"/organizaciones/{org_id}/tratamientos", headers=h_eval).status_code == 403

    # Admin obtiene id de usuarios y asigna a ambos
    usuarios = {u["correo"]: u["id"] for u in cliente.get("/admin/usuarios", headers=cabecera_admin).json()}
    assert cliente.post(
        f"/admin/proyectos/{org_id}/miembros", headers=cabecera_admin, json={"usuario_id": usuarios["cons1@pbd.local"]}
    ).status_code == 201
    assert cliente.post(
        f"/admin/proyectos/{org_id}/miembros", headers=cabecera_admin, json={"usuario_id": usuarios["eval1@pbd.local"]}
    ).status_code == 201

    # Ahora consultor lee pero no escribe; evaluador lee y escribe
    assert len(cliente.get("/organizaciones", headers=h_cons).json()) == 1
    assert cliente.get(f"/organizaciones/{org_id}/resumen", headers=h_cons).status_code == 200
    assert cliente.post(
        f"/organizaciones/{org_id}/terceros",
        headers=h_cons,
        json={"nombre": "AnalyticsX", "tipo": "analitica"},
    ).status_code == 403
    assert cliente.post(
        f"/organizaciones/{org_id}/terceros",
        headers=h_eval,
        json={"nombre": "AnalyticsX", "tipo": "analitica", "auditado": False},
    ).status_code == 201

    # Revocar acceso vuelve a 403
    assert cliente.delete(
        f"/admin/proyectos/{org_id}/miembros/{usuarios['cons1@pbd.local']}", headers=cabecera_admin
    ).status_code == 200
    assert cliente.get(f"/organizaciones/{org_id}/resumen", headers=h_cons).status_code == 403


def test_flujo_completo_pbd_evidencias_mime_retencion_y_reportes_xlsx_csv(cliente, cabecera_admin):
    # 1. Crear proyecto AA/PC y registros PbD
    org = cliente.post(
        "/organizaciones",
        headers=cabecera_admin,
        json={
            "nombre": "TeenGuard PC",
            "numero_personas": 5,
            "tipo_sistema": "PC",
            "rango_etario": "13–15 años",
            "finalidad_declarada": "Control parental proporcional centrado en autonomía",
            "perfil_riesgo": "Alto",
        },
    ).json()
    org_id = org["id"]

    assert cliente.post(
        f"/organizaciones/{org_id}/tratamientos",
        headers=cabecera_admin,
        json={
            "categoria_dato": "Ubicación",
            "finalidad": "Alerta de emergencia",
            "atributo_minimo": False,
            "plazo_retencion_dias": None,
            "consentimiento_verificable": "pendiente",
            "privacidad_por_defecto": False,
        },
    ).status_code == 201

    assert cliente.post(
        f"/organizaciones/{org_id}/terceros",
        headers=cabecera_admin,
        json={
            "nombre": "TrackerSDK",
            "tipo": "analitica",
            "proveedor": "ThirdParty Inc",
            "datos_transferidos": "ID dispositivo",
            "auditado": False,
        },
    ).status_code == 201

    assert cliente.post(
        f"/organizaciones/{org_id}/amenazas-pets",
        headers=cabecera_admin,
        json={
            "metodologia": "LINDDUN",
            "descripcion_amenaza": "Perfilado de hábitos del menor",
            "severidad": "alta",
            "pet_evaluada": "ZKP/DID",
            "metricas_sesgo_umbral": "0% fuga de fecha de nacimiento",
            "mitigacion": "Token efímero",
            "estado": "abierta",
        },
    ).status_code == 201

    # 2. Crear evaluación sobre pbd-aapc-base
    familias = {f["nombre"]: f["id"] for f in cliente.get("/familias").json()}
    normas = {n["codigo"]: n["id"] for n in cliente.get(f"/familias/{familias['PbD-ReqGuide AA/PC']}/normas").json()}
    ev = cliente.post(
        "/evaluaciones",
        headers=cabecera_admin,
        json={"organizacion_id": org_id, "norma_id": normas["pbd-aapc-base"]},
    ).json()
    ev_id = ev["id"]

    resumen_inicial = cliente.get(f"/evaluaciones/{ev_id}/resumen", headers=cabecera_admin).json()
    assert len(resumen_inicial["por_criterio_pbd"]) == 7
    assert resumen_inicial["resumen_pbd"]["sdks_no_auditados"] == 1
    assert resumen_inicial["resumen_pbd"]["tratamientos_sin_retencion"] == 1
    assert resumen_inicial["resumen_pbd"]["amenazas_abiertas"] == 1

    # 3. Responder un ítem y probar MIME + retención + descarga
    primer_item_id = resumen_inicial["apartados"][0]["items"][0]["id"]
    resp = cliente.put(
        f"/evaluaciones/{ev_id}/respuestas/{primer_item_id}",
        headers=cabecera_admin,
        json={"valor": "C", "responsable": "DPO", "observacion": "Matriz aprobada"},
    ).json()
    resp_id = resp["id"]

    # Rechazar ejecutable (MZ) por validación MIME (RNF-03)
    r_bad = cliente.post(
        f"/respuestas/{resp_id}/archivos",
        headers=cabecera_admin,
        files={"archivo": ("malware.exe", b"MZ\x90\x00\x03\x00", "application/octet-stream")},
    )
    assert r_bad.status_code == 415

    # Subir PDF válido con fecha vencida para probar purga de retención (RNF-04)
    ayer = (date.today() - timedelta(days=1)).isoformat()
    r_ok = cliente.post(
        f"/respuestas/{resp_id}/archivos",
        headers=cabecera_admin,
        files={"archivo": ("matriz.pdf", b"%PDF-1.4\n%evidencia\n", "application/pdf")},
        data={"descripcion": "Matriz de datos", "categoria_pbd": "inventario_datos", "retener_hasta": ayer},
    )
    assert r_ok.status_code == 201, r_ok.text
    evidencia_id = r_ok.json()["id"]
    assert r_ok.json()["categoria_pbd"] == "inventario_datos"

    # Descargar evidencia autenticada
    r_dl = cliente.get(f"/evidencias/{evidencia_id}/descargar", headers=cabecera_admin)
    assert r_dl.status_code == 200
    assert r_dl.content.startswith(b"%PDF-")

    # 4. Reportes PDF, XLSX y CSV (M6)
    r_pdf = cliente.get(f"/evaluaciones/{ev_id}/reporte", headers=cabecera_admin)
    assert r_pdf.status_code == 200
    assert r_pdf.headers["content-type"].startswith("application/pdf")
    assert r_pdf.headers.get("x-content-type-options") == "nosniff"
    assert r_pdf.headers.get("x-frame-options") == "DENY"

    r_xlsx = cliente.get(f"/evaluaciones/{ev_id}/reporte", params={"formato": "xlsx"}, headers=cabecera_admin)
    assert r_xlsx.status_code == 200
    wb = load_workbook(BytesIO(r_xlsx.content))
    assert {"Resumen", "Matriz_Trazabilidad", "Brechas", "Tratamientos_Datos", "Terceros_SDK", "Amenazas_PET", "Historial"}.issubset(
        set(wb.sheetnames)
    )

    r_csv = cliente.get(f"/evaluaciones/{ev_id}/reporte", params={"formato": "csv"}, headers=cabecera_admin)
    assert r_csv.status_code == 200
    assert "PBD-01" in r_csv.text

    # 5. Ejecutar purga por retención y verificar auditoría (PBD-07 / RNF-05)
    r_purga = cliente.post("/admin/retencion/purgar", headers=cabecera_admin)
    assert r_purga.status_code == 200
    assert r_purga.json()["evidencias_purgadas"] == 1
    assert r_purga.json()["archivos_eliminados"] == 1

    auditoria = cliente.get("/admin/auditoria", headers=cabecera_admin).json()
    acciones = {e["accion"] for e in auditoria}
    assert {"login", "crear", "responder", "adjuntar_archivo", "purgar_retencion"}.issubset(acciones)
