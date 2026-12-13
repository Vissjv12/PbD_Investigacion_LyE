"""Pruebas del backend base: arranque, biblioteca, login, permisos, importación, resumen y reporte (M6).

Los identificadores CP-BASE-NN se registran en docs/pruebas/casos.md.
"""
from __future__ import annotations

import json
from io import BytesIO

import yaml
from pypdf import PdfReader

from app.config import RAIZ_REPO
from app.services.resumen import construir_resumen

from .conftest import ADMIN, token

CONTENIDO = RAIZ_REPO / "contenido" / "normas"


def familia_id(cliente) -> int:
    familias = cliente.get("/familias").json()
    return next(f["id"] for f in familias if f["nombre"] == "ISO/IEC 29110")


def ficha(codigo: str) -> dict:
    return json.loads((CONTENIDO / f"{codigo}.json").read_text(encoding="utf-8"))


# ---------------------------------------------------------------- arranque y biblioteca


def test_cp_base_01_arranque_carga_todas_las_normas_validas(cliente):
    salud = cliente.get("/salud").json()
    archivos = sorted(p.name for p in CONTENIDO.glob("*.json"))
    assert salud["estado"] == "ok"
    assert sorted(salud["carga"]["publicadas"]) == archivos
    assert salud["carga"]["errores"] == []


def test_cp_base_02_familias_es_publica_y_sin_hash(cliente):
    respuesta = cliente.get("/familias")
    assert respuesta.status_code == 200
    nombres = {f["nombre"] for f in respuesta.json()}
    assert {"ISO/IEC 29110", "PbD-ReqGuide AA/PC"}.issubset(nombres)


def test_cp_base_03_indice_con_id_y_seis_campos_ordenado_por_grupo(cliente):
    normas = cliente.get(f"/familias/{familia_id(cliente)}/normas").json()
    assert len(normas) == len(list(CONTENIDO.glob("29110-*.json")))
    assert set(normas[0]) == {"id", "codigo", "codigo_oficial", "titulo", "titulo_resumido", "grupo", "edicion"}
    grupos = [n["grupo"] for n in normas]
    assert grupos[0] == "Visión general"
    assert grupos == sorted(grupos, key=grupos.index)  # cada grupo aparece en un bloque continuo


def test_cp_base_04_ficha_igual_al_json_del_repositorio(cliente):
    respuesta = cliente.get(f"/familias/{familia_id(cliente)}/normas/29110-5-4")
    assert respuesta.status_code == 200
    assert respuesta.json() == ficha("29110-5-4")


def test_cp_base_05_errores_404_con_detail_de_texto(cliente):
    fid = familia_id(cliente)
    for ruta in ("/familias/999/normas", f"/familias/{fid}/normas/no-existe", "/familias/999/normas/29110-5-4"):
        respuesta = cliente.get(ruta)
        assert respuesta.status_code == 404
        assert isinstance(respuesta.json()["detail"], str)


def test_cp_base_06_validacion_422_normalizada_a_texto(cliente):
    respuesta = cliente.get("/familias/0/normas")
    assert respuesta.status_code == 422
    assert isinstance(respuesta.json()["detail"], str)


def test_cp_base_07_reiniciar_no_duplica_versiones(cliente, config):
    from fastapi.testclient import TestClient

    from app.main import crear_app

    with TestClient(crear_app(config)) as otro:
        carga = otro.get("/salud").json()["carga"]
        assert carga["publicadas"] == []
        assert len(carga["sin_cambios"]) == len(list(CONTENIDO.glob("*.json")))


# ---------------------------------------------------------------- login y permisos


def test_cp_base_08_login_correcto_devuelve_token_y_usuario_sin_hash(cliente):
    respuesta = cliente.post("/auth/login", json={"correo": ADMIN[0].upper(), "password": ADMIN[1]})
    assert respuesta.status_code == 200
    datos = respuesta.json()
    assert datos["token_type"] == "bearer" and datos["access_token"]
    assert set(datos["usuario"]) == {"id", "nombre", "correo", "rol"}
    assert datos["usuario"]["rol"] == "admin"
    assert "hash" not in respuesta.text


def test_cp_base_09_login_incorrecto_o_deshabilitado_401(cliente, crear_usuario):
    assert cliente.post("/auth/login", json={"correo": ADMIN[0], "password": "otra"}).status_code == 401
    assert cliente.post("/auth/login", json={"correo": "nadie@prueba.local", "password": "x"}).status_code == 401
    inactivo = crear_usuario("evaluador", "inactivo@prueba.local", habilitado=False)
    assert cliente.post("/auth/login", json=inactivo).status_code == 401


def test_cp_base_10_sesion_actual_y_token_invalido(cliente, cabecera_admin):
    assert cliente.get("/auth/yo", headers=cabecera_admin).json()["correo"] == ADMIN[0]
    assert cliente.get("/auth/yo").status_code == 401
    assert cliente.get("/auth/yo", headers={"Authorization": "Bearer basura"}).status_code == 401


def test_cp_base_11_admin_exige_rol_admin(cliente, crear_usuario):
    ruta = "/admin/familias"
    cuerpo = {"nombre": "ISO/IEC 25010", "descripcion": "Calidad del producto"}
    assert cliente.post(ruta, json=cuerpo).status_code == 401
    for rol in ("consultor", "evaluador"):
        cabecera = token(cliente, **crear_usuario(rol))
        respuesta = cliente.post(ruta, json=cuerpo, headers=cabecera)
        assert respuesta.status_code == 403
        assert isinstance(respuesta.json()["detail"], str)


# ---------------------------------------------------------------- administración (base de M7)


def test_cp_base_12_crear_familia_e_importar_norma_sin_recompilar(cliente, cabecera_admin):
    nueva = cliente.post("/admin/familias", json={"nombre": "ISO/IEC 25010", "descripcion": "Calidad"},
                         headers=cabecera_admin)
    assert nueva.status_code == 201
    fid = nueva.json()["id"]
    assert cliente.post("/admin/familias", json={"nombre": "ISO/IEC 25010", "descripcion": ""},
                        headers=cabecera_admin).status_code == 422

    norma = ficha("29110-1-1")
    norma["familia"] = "ISO/IEC 25010"
    norma["codigo"] = "25010"
    respuesta = cliente.post(f"/admin/familias/{fid}/normas/importar", json=norma, headers=cabecera_admin)
    assert respuesta.status_code == 201, respuesta.text
    assert respuesta.json()["codigo"] == "25010"
    assert [n["codigo"] for n in cliente.get(f"/familias/{fid}/normas").json()] == ["25010"]


def test_cp_base_13_importacion_invalida_no_deja_carga_parcial(cliente, cabecera_admin):
    fid = familia_id(cliente)
    antes = cliente.get(f"/familias/{fid}/normas").json()
    mala = ficha("29110-5-3")
    mala["codigo"] = "29110-9-9"
    mala["apartados"][0]["items"][0].pop("enunciado")
    respuesta = cliente.post(f"/admin/familias/{fid}/normas/importar", json=mala, headers=cabecera_admin)
    assert respuesta.status_code == 422
    assert "enunciado" in respuesta.json()["detail"]
    assert cliente.get(f"/familias/{fid}/normas").json() == antes


def test_cp_base_14_reglas_extra_familia_distinta_y_minimo_de_items(cliente, cabecera_admin):
    fid = familia_id(cliente)
    otra = ficha("29110-5-3")
    otra["familia"] = "Otra familia"
    assert cliente.post(f"/admin/familias/{fid}/normas/importar", json=otra, headers=cabecera_admin).status_code == 422

    corta = ficha("29110-5-3")
    corta["codigo"] = "29110-9-8"
    corta["apartados"] = [{**corta["apartados"][0], "items": corta["apartados"][0]["items"][:1]}]
    respuesta = cliente.post(f"/admin/familias/{fid}/normas/importar", json=corta, headers=cabecera_admin)
    assert respuesta.status_code == 422
    assert "al menos 5" in respuesta.json()["detail"]


def test_cp_base_15_editar_publica_version_nueva_y_repetir_da_409(cliente, cabecera_admin, db):
    from app.repositories import contenido as repo

    fid = familia_id(cliente)
    ruta = f"/admin/familias/{fid}/normas/importar"
    assert cliente.post(ruta, json=ficha("29110-5-3"), headers=cabecera_admin).status_code == 409

    editada = ficha("29110-5-3")
    editada["proposito"] = editada["proposito"] + " (revisado)"
    texto_yaml = yaml.safe_dump(editada, allow_unicode=True)
    respuesta = cliente.post(ruta, content=texto_yaml.encode("utf-8"),
                             headers={**cabecera_admin, "Content-Type": "application/yaml"})
    assert respuesta.status_code == 201, respuesta.text
    norma = repo.obtener_norma(db, fid, "29110-5-3")
    assert [v.numero for v in norma.versiones] == [1, 2]
    assert cliente.get(f"/familias/{fid}/normas/29110-5-3").json()["proposito"].endswith("(revisado)")


# ---------------------------------------------------------------- resumen y reporte (M5/M6)


def test_cp_base_16_resumen_aplica_el_motor_de_calculo(cliente, db, evaluacion_de_ejemplo):
    items = [i["codigo"] for a in ficha("29110-5-4")["apartados"] for i in a["items"]]
    valores = {items[0]: "C", items[1]: "P", items[2]: "NC", items[3]: "NA"}
    resumen = construir_resumen(db, evaluacion_de_ejemplo(valores))

    total = len(items)
    esperado = (1 + 0.5) / (total - 1) * 100
    assert resumen["conteos"] == {"c": 1, "p": 1, "nc": 1, "na": 1, "sin_responder": total - 4}
    assert abs(resumen["porcentaje"] - esperado) < 0.1
    assert resumen["estado"] == "En inicio"
    assert [b["valor"] for b in resumen["brechas"]] == ["NC", "P"]
    assert resumen["norma"]["codigo"] == "29110-5-4"
    assert resumen["organizacion"]["nombre"] == "SoftAndes S.A.S."
    primer_item = resumen["apartados"][0]["items"][0]
    assert primer_item["evidencias"] == 1 and primer_item["responsable"] == "Andrés"


def test_cp_base_17_resumen_sin_respuestas_y_todo_na(cliente, db, evaluacion_de_ejemplo):
    vacio = construir_resumen(db, evaluacion_de_ejemplo())
    assert (vacio["porcentaje"], vacio["estado"]) == (0, "No iniciado")
    items = [i["codigo"] for a in ficha("29110-5-4")["apartados"] for i in a["items"]]
    todo_na = construir_resumen(db, evaluacion_de_ejemplo({codigo: "NA" for codigo in items}))
    assert (todo_na["porcentaje"], todo_na["estado"]) == (None, "No aplica")


def test_cp_m6_03_reporte_pdf_por_api(cliente, db, cabecera_admin, crear_usuario, evaluacion_de_ejemplo):
    from app.models import Evaluacion, Usuario, UsuarioProyecto

    items = [i["codigo"] for a in ficha("29110-5-4")["apartados"] for i in a["items"]]
    eid = evaluacion_de_ejemplo({items[0]: "C", items[1]: "NC"})
    ruta = f"/evaluaciones/{eid}/reporte"

    assert cliente.get(ruta).status_code == 401
    assert cliente.get("/evaluaciones/9999/reporte", headers=cabecera_admin).status_code == 404

    cred_cons = crear_usuario("consultor")
    consultor = token(cliente, **cred_cons)
    # RNF-02: sin asignación explícita al proyecto, el consultor recibe 403
    assert cliente.get(ruta, headers=consultor).status_code == 403
    ev = db.get(Evaluacion, eid)
    u_cons = db.query(Usuario).filter_by(correo=cred_cons["correo"]).one()
    db.add(UsuarioProyecto(usuario_id=u_cons.id, organizacion_id=ev.organizacion_id))
    db.commit()

    respuesta = cliente.get(ruta, headers=consultor)
    assert respuesta.status_code == 200
    assert respuesta.headers["content-type"] == "application/pdf"
    assert respuesta.headers["content-disposition"].startswith('attachment; filename="reporte-29110-5-4-')
    texto = "".join(pagina.extract_text() or "" for pagina in PdfReader(BytesIO(respuesta.content)).pages)
    assert "SoftAndes S.A.S." in texto
    assert items[1] in texto  # la brecha NC aparece en el reporte


def test_cp_base_18_cors_permite_el_frontend_de_desarrollo(cliente):
    respuesta = cliente.options(
        "/familias",
        headers={"Origin": "http://localhost:5173", "Access-Control-Request-Method": "GET"},
    )
    assert respuesta.headers.get("access-control-allow-origin") == "http://localhost:5173"


def test_cp_base_19_el_codigo_no_depende_de_la_familia_29110():
    """Guía 4.1 y E07a §6: ningún componente del backend referencia «29110» en el código."""
    from app.config import RAIZ_BACKEND

    archivos = [p for p in (RAIZ_BACKEND / "app").rglob("*.py")]
    con_29110 = [p.name for p in archivos if "29110" in p.read_text(encoding="utf-8").replace("ISO-Guía 29110", "")]
    assert con_29110 == []

