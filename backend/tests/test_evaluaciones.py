"""Pruebas de M4 y M5: organizaciones, evaluaciones, respuestas, evidencias, resumen e historial.

Los identificadores CP-EVAL-NN y CP-M5-NN se registran en docs/pruebas/casos.md. Para controlar los conteos,
casi todas las pruebas evalúan una norma sintética creada en la base temporal (``crear_norma``); las que
necesitan una ficha real usan 29110-5-4.
"""
from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from itertools import count

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app.config import RAIZ_REPO
from app.main import crear_app
from app.models import Apartado, Evaluacion, Evidencia, Familia, Item, Norma, NormaVersion, Respuesta
from app.repositories.contenido import CAMPOS_INDICE, obtener_o_crear_grupo

from .conftest import ADMIN, token

CONTENIDO = RAIZ_REPO / "contenido" / "normas"
_numero = count(1)


# ---------------------------------------------------------------- ayudas


@pytest.fixture
def evaluador(cliente, crear_usuario) -> dict[str, str]:
    credenciales = crear_usuario("evaluador")
    return token(cliente, credenciales["correo"], credenciales["password"])


@pytest.fixture
def consultor(cliente, crear_usuario) -> dict[str, str]:
    credenciales = crear_usuario("consultor")
    return token(cliente, credenciales["correo"], credenciales["password"])


def crear_norma(db, tamanos: list[int]) -> tuple[int, list[list[int]]]:
    """Norma sintética con un apartado por cada tamaño. Devuelve su id y los ids de ítem de cada apartado."""
    familia = db.scalar(select(Familia).where(Familia.nombre == "ISO/IEC 29110"))
    grupo = obtener_o_crear_grupo(db, familia, "Pruebas")
    codigo = f"29110-T-{next(_numero)}"
    norma = Norma(familia_id=familia.id, grupo_id=grupo.id, codigo=codigo)
    db.add(norma)
    db.flush()
    ficha = {campo: codigo for campo in CAMPOS_INDICE}
    version = NormaVersion(norma_id=norma.id, numero=1, ficha_json=ficha)
    db.add(version)
    db.flush()
    por_apartado: list[list[int]] = []
    for orden, cantidad in enumerate(tamanos, start=1):
        apartado = Apartado(norma_version_id=version.id, codigo=f"A{orden}", nombre=f"Apartado {orden}", orden=orden)
        db.add(apartado)
        db.flush()
        ids = []
        for numero in range(1, cantidad + 1):
            item = Item(
                apartado_id=apartado.id,
                codigo=f"A{orden}.{numero}",
                enunciado=f"Ítem {orden}.{numero}",
                producto_esperado="producto",
                rol_responsable="rol",
            )
            db.add(item)
            db.flush()
            ids.append(item.id)
        por_apartado.append(ids)
    db.commit()
    return norma.id, por_apartado


def crear_organizacion(cliente, cabecera, nombre: str = "SoftAndes S.A.S.") -> int:
    respuesta = cliente.post(
        "/organizaciones", json={"nombre": nombre, "numero_personas": 4, "perfil_objetivo": "Básico"}, headers=cabecera
    )
    assert respuesta.status_code == 201, respuesta.text
    return respuesta.json()["id"]


def crear_evaluacion(cliente, cabecera, organizacion_id: int, norma_id: int) -> int:
    respuesta = cliente.post(
        "/evaluaciones", json={"organizacion_id": organizacion_id, "norma_id": norma_id}, headers=cabecera
    )
    assert respuesta.status_code == 201, respuesta.text
    return respuesta.json()["id"]


def responder(cliente, cabecera, evaluacion_id: int, item_id: int, valor, **extra):
    return cliente.put(
        f"/evaluaciones/{evaluacion_id}/respuestas/{item_id}", json={"valor": valor, **extra}, headers=cabecera
    )


def marcar(cliente, cabecera, evaluacion_id: int, item_ids: list[int], valores: list) -> None:
    for item_id, valor in zip(item_ids, valores):
        assert responder(cliente, cabecera, evaluacion_id, item_id, valor).status_code == 200


def resumen(cliente, cabecera, evaluacion_id: int) -> dict:
    respuesta = cliente.get(f"/evaluaciones/{evaluacion_id}/resumen", headers=cabecera)
    assert respuesta.status_code == 200, respuesta.text
    return respuesta.json()


def evaluacion_lista(cliente, db, cabecera, tamanos: list[int], valores: list) -> tuple[int, int, list[int]]:
    """Organización y evaluación nuevas, con ``valores`` ya marcados en los primeros ítems."""
    norma_id, apartados = crear_norma(db, tamanos)
    ids = [item for apartado in apartados for item in apartado]
    organizacion = crear_organizacion(cliente, cabecera)
    evaluacion = crear_evaluacion(cliente, cabecera, organizacion, norma_id)
    marcar(cliente, cabecera, evaluacion, ids, valores)
    return organizacion, evaluacion, ids


def fijar_fecha(db, evaluacion_id: int, fecha: datetime) -> None:
    db.get(Evaluacion, evaluacion_id).fecha = fecha
    db.commit()


def dia(anio: int, mes: int, dia_: int) -> datetime:
    return datetime(anio, mes, dia_, 12, 0, tzinfo=timezone.utc)


# ---------------------------------------------------------------- M4: organizaciones y evaluaciones


def test_cp_eval_01_registrar_organizacion_y_verla_en_la_lista(cliente, evaluador):
    assert cliente.get("/organizaciones", headers=evaluador).json() == []
    respuesta = cliente.post(
        "/organizaciones",
        json={"nombre": "SoftAndes S.A.S.", "numero_personas": 4, "perfil_objetivo": "Básico"},
        headers=evaluador,
    )
    assert respuesta.status_code == 201
    creada = respuesta.json()
    assert set(creada) == {
        "id",
        "nombre",
        "numero_personas",
        "perfil_objetivo",
        "tipo_sistema",
        "rango_etario",
        "finalidad_declarada",
        "perfil_riesgo",
    }
    assert creada["id"] >= 1
    assert cliente.get("/organizaciones", headers=evaluador).json() == [creada]
    assert creada["nombre"] == "SoftAndes S.A.S." and creada["numero_personas"] == 4


@pytest.mark.parametrize(
    "cuerpo",
    [
        {"numero_personas": 4, "perfil_objetivo": "Básico"},
        {"nombre": "", "numero_personas": 4, "perfil_objetivo": "Básico"},
        {"nombre": "   ", "numero_personas": 4, "perfil_objetivo": "Básico"},
        {"nombre": "Org", "numero_personas": 0, "perfil_objetivo": "Básico"},
        {"nombre": "Org", "numero_personas": "cuatro", "perfil_objetivo": "Básico"},
        {"nombre": "Org", "numero_personas": 4, "tipo_sistema": "Invalido"},
        {"nombre": "Org", "numero_personas": 4, "perfil_objetivo": "Básico", "rol": "admin"},
    ],
)
def test_cp_eval_02_organizacion_invalida_da_422_y_no_se_crea(cliente, evaluador, cuerpo):
    respuesta = cliente.post("/organizaciones", json=cuerpo, headers=evaluador)
    assert respuesta.status_code == 422
    assert isinstance(respuesta.json()["detail"], str)
    assert cliente.get("/organizaciones", headers=evaluador).json() == []


def test_cp_eval_03_crear_evaluacion_con_ficha_real_deja_todo_sin_responder(cliente, evaluador):
    familia = next(f["id"] for f in cliente.get("/familias").json() if f["nombre"] == "ISO/IEC 29110")
    norma = next(n for n in cliente.get(f"/familias/{familia}/normas").json() if n["codigo"] == "29110-5-4")
    ficha = json.loads((CONTENIDO / "29110-5-4.json").read_text(encoding="utf-8"))
    organizacion = crear_organizacion(cliente, evaluador)

    respuesta = cliente.post(
        "/evaluaciones", json={"organizacion_id": organizacion, "norma_id": norma["id"]}, headers=evaluador
    )
    assert respuesta.status_code == 201
    creada = respuesta.json()
    assert set(creada) == {"id", "organizacion_id", "norma_id", "norma_version_id", "fecha", "evaluador_id"}
    assert creada["norma_id"] == norma["id"] and creada["organizacion_id"] == organizacion
    assert datetime.fromisoformat(creada["fecha"]).tzinfo is not None  # date-time con zona (contrato)

    vista = resumen(cliente, evaluador, creada["id"])
    del_json = sorted(ficha["apartados"], key=lambda a: a["orden"])
    assert [a["codigo"] for a in vista["apartados"]] == [a["codigo"] for a in del_json]
    total = sum(len(a["items"]) for a in del_json)
    assert [len(a["items"]) for a in vista["apartados"]] == [len(a["items"]) for a in del_json]
    assert vista["conteos"] == {"c": 0, "p": 0, "nc": 0, "na": 0, "sin_responder": total}
    assert vista["porcentaje"] == 0.0 and vista["estado"] == "No iniciado"
    assert all(i["valor"] is None for a in vista["apartados"] for i in a["items"])


def test_cp_eval_17_evaluador_y_fecha_salen_de_la_sesion_y_no_del_cliente(cliente, db, evaluador):
    norma_id, _ = crear_norma(db, [2])
    organizacion = crear_organizacion(cliente, evaluador)
    intento = cliente.post(
        "/evaluaciones",
        json={"organizacion_id": organizacion, "norma_id": norma_id, "evaluador_id": 1, "fecha": "2000-01-01T00:00:00Z"},
        headers=evaluador,
    )
    assert intento.status_code == 422  # el contrato solo admite organizacion_id y norma_id
    evaluacion = cliente.post(
        "/evaluaciones", json={"organizacion_id": organizacion, "norma_id": norma_id}, headers=evaluador
    ).json()
    mi_id = cliente.post("/auth/login", json={"correo": "evaluador@prueba.local", "password": "clave-123"}).json()[
        "usuario"
    ]["id"]
    assert evaluacion["evaluador_id"] == mi_id
    assert datetime.fromisoformat(evaluacion["fecha"]).year >= 2026


def test_cp_eval_17_evaluacion_con_organizacion_o_norma_inexistente_da_404(cliente, db, evaluador):
    norma_id, _ = crear_norma(db, [2])
    organizacion = crear_organizacion(cliente, evaluador)
    for cuerpo in (
        {"organizacion_id": 999999, "norma_id": norma_id},
        {"organizacion_id": organizacion, "norma_id": 999999},
    ):
        respuesta = cliente.post("/evaluaciones", json=cuerpo, headers=evaluador)
        assert respuesta.status_code == 404 and isinstance(respuesta.json()["detail"], str)
    assert cliente.post(
        "/evaluaciones", json={"organizacion_id": 0, "norma_id": norma_id}, headers=evaluador
    ).status_code == 422
    assert cliente.get("/evaluaciones", headers=evaluador).json() == []


# ---------------------------------------------------------------- M4: respuestas


def test_cp_eval_04_cada_valor_se_ve_en_el_resumen_y_null_lo_quita(cliente, db, evaluador):
    norma_id, apartados = crear_norma(db, [3])
    item = apartados[0][0]
    evaluacion = crear_evaluacion(cliente, evaluador, crear_organizacion(cliente, evaluador), norma_id)
    for valor in ("C", "P", "NC", "NA", None):
        respuesta = responder(cliente, evaluador, evaluacion, item, valor)
        assert respuesta.status_code == 200
        assert respuesta.json()["valor"] == valor
        mostrado = resumen(cliente, evaluador, evaluacion)["apartados"][0]["items"][0]["valor"]
        assert mostrado == valor
    final = resumen(cliente, evaluador, evaluacion)
    assert final["conteos"]["sin_responder"] == 3 and final["estado"] == "No iniciado"


@pytest.mark.parametrize("valor", ["X", "c", "nc", "Na", "", 1, True, ["C"]])
def test_cp_eval_05_valor_invalido_da_422_y_conserva_el_anterior(cliente, db, evaluador, valor):
    _, evaluacion, ids = evaluacion_lista(cliente, db, evaluador, [2], ["C"])
    respuesta = responder(cliente, evaluador, evaluacion, ids[0], valor)
    assert respuesta.status_code == 422
    assert resumen(cliente, evaluador, evaluacion)["apartados"][0]["items"][0]["valor"] == "C"


def test_cp_eval_15_valor_obligatorio_y_sin_campos_extra(cliente, db, evaluador):
    _, evaluacion, ids = evaluacion_lista(cliente, db, evaluador, [2], ["C"])
    url = f"/evaluaciones/{evaluacion}/respuestas/{ids[0]}"
    assert cliente.put(url, json={}, headers=evaluador).status_code == 422
    assert cliente.put(url, json={"observacion": "sin valor"}, headers=evaluador).status_code == 422
    assert cliente.put(url, json={"valor": "P", "evaluacion_id": 99}, headers=evaluador).status_code == 422
    assert resumen(cliente, evaluador, evaluacion)["apartados"][0]["items"][0]["valor"] == "C"


def test_cp_eval_06_una_sola_respuesta_por_item_con_el_ultimo_valor(cliente, db, evaluador):
    _, evaluacion, ids = evaluacion_lista(cliente, db, evaluador, [2], ["C"])
    primera = responder(cliente, evaluador, evaluacion, ids[0], "C").json()
    segunda = responder(cliente, evaluador, evaluacion, ids[0], "NC").json()
    assert primera["id"] == segunda["id"]
    assert segunda["valor"] == "NC"
    assert set(segunda) == {
        "id", "evaluacion_id", "item_id", "valor", "observacion", "responsable", "fecha", "accion_mejora"
    }
    assert db.scalar(select(func.count(Respuesta.id)).where(Respuesta.evaluacion_id == evaluacion)) == 1


def test_cp_eval_07_responsable_fecha_y_observacion_se_guardan_y_se_ven(cliente, db, evaluador):
    _, evaluacion, ids = evaluacion_lista(cliente, db, evaluador, [3], [])
    completa = responder(
        cliente, evaluador, evaluacion, ids[0], "P",
        responsable="Ana Pérez", fecha="2026-12-02", observacion="Falta aprobar el plan", accion_mejora="Aprobar el plan",
    )
    assert completa.status_code == 200
    sin_fecha = responder(cliente, evaluador, evaluacion, ids[1], "C")
    assert sin_fecha.json()["fecha"] == datetime.now(timezone.utc).date().isoformat()
    assert sin_fecha.json()["responsable"] == "" and sin_fecha.json()["observacion"] == ""

    items = {i["id"]: i for a in resumen(cliente, evaluador, evaluacion)["apartados"] for i in a["items"]}
    assert items[ids[0]]["responsable"] == "Ana Pérez"
    assert items[ids[0]]["fecha"] == "2026-12-02"
    assert items[ids[0]]["observacion"] == "Falta aprobar el plan"
    assert items[ids[0]]["accion_mejora"] == "Aprobar el plan"


def test_cp_eval_15_campos_omitidos_conservan_su_valor_anterior(cliente, db, evaluador):
    _, evaluacion, ids = evaluacion_lista(cliente, db, evaluador, [2], [])
    responder(cliente, evaluador, evaluacion, ids[0], "P", responsable="Ana", fecha="2026-12-02", observacion="nota")
    actualizada = responder(cliente, evaluador, evaluacion, ids[0], "C").json()
    assert (actualizada["responsable"], actualizada["fecha"], actualizada["observacion"]) == ("Ana", "2026-12-02", "nota")
    editada = responder(cliente, evaluador, evaluacion, ids[0], "C", observacion="").json()
    assert editada["observacion"] == "" and editada["responsable"] == "Ana"  # lo enviado vacío sí se borra


@pytest.mark.parametrize(
    "extra",
    [{"fecha": None}, {"fecha": "02/12/2026"}, {"responsable": None}, {"observacion": None}, {"responsable": "x" * 201}],
)
def test_cp_eval_15_campos_de_respuesta_invalidos_dan_422(cliente, db, evaluador, extra):
    _, evaluacion, ids = evaluacion_lista(cliente, db, evaluador, [2], [])
    assert responder(cliente, evaluador, evaluacion, ids[0], "C", **extra).status_code == 422


def test_cp_eval_10_item_de_otra_norma_da_422_y_item_inexistente_da_404(cliente, db, evaluador):
    norma_a, apartados_a = crear_norma(db, [2])
    _, apartados_b = crear_norma(db, [2])
    evaluacion = crear_evaluacion(cliente, evaluador, crear_organizacion(cliente, evaluador), norma_a)

    ajeno = responder(cliente, evaluador, evaluacion, apartados_b[0][0], "C")
    assert ajeno.status_code == 422 and "norma" in ajeno.json()["detail"]
    inexistente = responder(cliente, evaluador, evaluacion, 999999, "C")
    assert inexistente.status_code == 404
    sin_evaluacion = responder(cliente, evaluador, 999999, apartados_a[0][0], "C")
    assert sin_evaluacion.status_code == 404
    assert db.scalar(select(func.count(Respuesta.id))) == 0


# ---------------------------------------------------------------- M4: evidencias


def test_cp_eval_08_enlace_de_evidencia_se_guarda_y_el_item_lo_cuenta(cliente, db, evaluador):
    _, evaluacion, ids = evaluacion_lista(cliente, db, evaluador, [2], [])
    respuesta = responder(cliente, evaluador, evaluacion, ids[0], "C").json()

    nueva = cliente.post(
        f"/respuestas/{respuesta['id']}/evidencias",
        json={"tipo": "enlace", "ruta": "https://ejemplo.org/acta?id=7#final", "descripcion": "Acta de arranque"},
        headers=evaluador,
    )
    assert nueva.status_code == 201
    assert set(nueva.json()) == {"id", "respuesta_id", "tipo", "ruta", "descripcion"}
    assert nueva.json()["ruta"] == "https://ejemplo.org/acta?id=7#final"  # tal como se envió
    assert cliente.get(f"/respuestas/{respuesta['id']}/evidencias", headers=evaluador).json() == [nueva.json()]
    assert resumen(cliente, evaluador, evaluacion)["apartados"][0]["items"][0]["evidencias"] == 1


@pytest.mark.parametrize(
    "cuerpo",
    [
        {"tipo": "enlace", "ruta": "https://ejemplo.org"},
        {"tipo": "enlace", "ruta": "https://ejemplo.org", "descripcion": "   "},
        {"tipo": "enlace", "ruta": "ftp://ejemplo.org/a", "descripcion": "d"},
        {"tipo": "enlace", "ruta": "javascript:alert(1)", "descripcion": "d"},
        {"tipo": "enlace", "ruta": "no es un enlace", "descripcion": "d"},
        {"tipo": "enlace", "ruta": "https://", "descripcion": "d"},
        {"tipo": "archivo", "ruta": "https://ejemplo.org", "descripcion": "d"},
    ],
)
def test_cp_eval_09_evidencia_invalida_da_422_y_no_se_crea(cliente, db, evaluador, cuerpo):
    _, evaluacion, ids = evaluacion_lista(cliente, db, evaluador, [2], [])
    respuesta = responder(cliente, evaluador, evaluacion, ids[0], "C").json()
    assert cliente.post(f"/respuestas/{respuesta['id']}/evidencias", json=cuerpo, headers=evaluador).status_code == 422
    assert db.scalar(select(func.count(Evidencia.id))) == 0


def test_cp_eval_09_evidencia_de_una_respuesta_inexistente_da_404(cliente, evaluador):
    cuerpo = {"tipo": "enlace", "ruta": "https://ejemplo.org", "descripcion": "Acta"}
    assert cliente.post("/respuestas/999999/evidencias", json=cuerpo, headers=evaluador).status_code == 404
    assert cliente.get("/respuestas/999999/evidencias", headers=evaluador).status_code == 404


def test_cp_eval_16_adjuntar_archivo_con_nombre_generado_sin_exponer_la_ruta(cliente, db, evaluador, config):
    _, evaluacion, ids = evaluacion_lista(cliente, db, evaluador, [2], [])
    respuesta = responder(cliente, evaluador, evaluacion, ids[0], "C").json()
    contenido = b"%PDF-1.4 acta de arranque"

    subida = cliente.post(
        f"/respuestas/{respuesta['id']}/archivos",
        files={"archivo": ("..\\..\\acta de arranque.pdf", contenido, "application/pdf")},
        data={"descripcion": ""},
        headers=evaluador,
    )
    assert subida.status_code == 201, subida.text
    evidencia = subida.json()
    assert evidencia["tipo"] == "archivo"
    assert re.fullmatch(r"[0-9a-f]{32}", evidencia["ruta"])  # nombre interno, sin carpetas ni extensión
    assert evidencia["descripcion"] == "acta de arranque.pdf"  # sin las carpetas del nombre original
    assert str(config.evidence_dir) not in json.dumps(evidencia)
    assert (config.evidence_dir / evidencia["ruta"]).read_bytes() == contenido
    assert [p.name for p in config.evidence_dir.iterdir()] == [evidencia["ruta"]]
    assert resumen(cliente, evaluador, evaluacion)["apartados"][0]["items"][0]["evidencias"] == 1
    assert cliente.get(f"/respuestas/{respuesta['id']}/evidencias", headers=evaluador).json() == [evidencia]


def test_cp_eval_16_adjuntar_archivo_con_descripcion_propia(cliente, db, evaluador):
    _, evaluacion, ids = evaluacion_lista(cliente, db, evaluador, [2], ["C"])
    respuesta = responder(cliente, evaluador, evaluacion, ids[0], "C").json()
    subida = cliente.post(
        f"/respuestas/{respuesta['id']}/archivos",
        files={"archivo": ("a.txt", b"hola", "text/plain")},
        data={"descripcion": "Captura de la reunión"},
        headers=evaluador,
    )
    assert subida.status_code == 201 and subida.json()["descripcion"] == "Captura de la reunión"


def test_cp_eval_16_archivo_de_mas_de_10_mib_da_413_y_no_deja_rastro(cliente, db, evaluador, config):
    _, evaluacion, ids = evaluacion_lista(cliente, db, evaluador, [2], ["C"])
    respuesta = responder(cliente, evaluador, evaluacion, ids[0], "C").json()
    url = f"/respuestas/{respuesta['id']}/archivos"
    justo = cliente.post(url, files={"archivo": ("justo.txt", b"x" * (10 * 1024 * 1024), "text/plain")}, headers=evaluador)
    assert justo.status_code == 201  # exactamente 10 MiB sí entra
    grande = cliente.post(url, files={"archivo": ("grande.txt", b"x" * (10 * 1024 * 1024 + 1), "text/plain")}, headers=evaluador)
    assert grande.status_code == 413 and isinstance(grande.json()["detail"], str)
    assert db.scalar(select(func.count(Evidencia.id))) == 1
    assert len(list(config.evidence_dir.iterdir())) == 1


def test_cp_eval_16_archivo_vacio_ausente_o_en_respuesta_inexistente(cliente, db, evaluador, config):
    _, evaluacion, ids = evaluacion_lista(cliente, db, evaluador, [2], ["C"])
    respuesta = responder(cliente, evaluador, evaluacion, ids[0], "C").json()
    url = f"/respuestas/{respuesta['id']}/archivos"
    assert cliente.post(url, files={"archivo": ("vacio.txt", b"", "text/plain")}, headers=evaluador).status_code == 422
    assert cliente.post(url, data={"descripcion": "sin archivo"}, headers=evaluador).status_code == 422
    inexistente = cliente.post("/respuestas/999999/archivos", files={"archivo": ("a.txt", b"x", "text/plain")}, headers=evaluador)
    assert inexistente.status_code == 404
    assert db.scalar(select(func.count(Evidencia.id))) == 0
    assert not config.evidence_dir.exists() or list(config.evidence_dir.iterdir()) == []


def test_cp_eval_19_enlace_exige_descripcion_con_texto_y_la_guarda_sin_espacios_sobrantes(cliente, db, evaluador):
    # RF-08: un enlace sin descripción se rechaza. Vacía y con solo espacios también; con texto se guarda recortada.
    _, evaluacion, ids = evaluacion_lista(cliente, db, evaluador, [2], [])
    respuesta = responder(cliente, evaluador, evaluacion, ids[0], "C").json()
    url = f"/respuestas/{respuesta['id']}/evidencias"
    enlace = {"tipo": "enlace", "ruta": "https://ejemplo.org/acta"}
    assert cliente.post(url, json=enlace, headers=evaluador).status_code == 422  # sin el campo
    assert cliente.post(url, json={**enlace, "descripcion": ""}, headers=evaluador).status_code == 422
    assert cliente.post(url, json={**enlace, "descripcion": " \t "}, headers=evaluador).status_code == 422
    assert db.scalar(select(func.count(Evidencia.id))) == 0

    guardada = cliente.post(url, json={**enlace, "descripcion": "  Acta  "}, headers=evaluador)
    assert guardada.status_code == 201 and guardada.json()["descripcion"] == "Acta"
    assert db.scalar(select(func.count(Evidencia.id))) == 1


def test_cp_eval_19_archivo_sin_descripcion_se_guarda_con_su_nombre_o_con_archivo_adjunto(cliente, db, evaluador):
    # RF-08: a diferencia del enlace, un archivo sin descripción NO se rechaza. Se usa el nombre del archivo sin carpetas
    # y, si ese nombre queda vacío, «Archivo adjunto». Cubre el campo omitido, vacío y con solo espacios.
    _, evaluacion, ids = evaluacion_lista(cliente, db, evaluador, [2], [])
    respuesta = responder(cliente, evaluador, evaluacion, ids[0], "C").json()
    url = f"/respuestas/{respuesta['id']}/archivos"

    omitido = cliente.post(url, files={"archivo": ("carpeta/informe.pdf", b"a", "application/pdf")}, headers=evaluador)
    en_blanco = cliente.post(url, files={"archivo": ("otro.txt", b"b", "text/plain")}, data={"descripcion": "   "}, headers=evaluador)
    sin_nombre = cliente.post(url, files={"archivo": ("/", b"c", "application/octet-stream")}, headers=evaluador)

    assert [r.status_code for r in (omitido, en_blanco, sin_nombre)] == [201, 201, 201]
    assert omitido.json()["descripcion"] == "informe.pdf"  # sin la carpeta
    assert en_blanco.json()["descripcion"] == "otro.txt"
    assert sin_nombre.json()["descripcion"] == "Archivo adjunto"
    assert db.scalar(select(func.count(Evidencia.id))) == 3
    assert resumen(cliente, evaluador, evaluacion)["apartados"][0]["items"][0]["evidencias"] == 3


# ---------------------------------------------------------------- M4: permisos y persistencia


def test_cp_eval_11_consultor_solo_lee_y_sin_sesion_no_entra(cliente, db, evaluador, consultor):
    from app.models import Usuario, UsuarioProyecto

    organizacion, evaluacion, ids = evaluacion_lista(cliente, db, evaluador, [2], ["C"])
    u_cons = db.scalar(select(Usuario).where(Usuario.correo == "consultor@prueba.local"))
    db.add(UsuarioProyecto(usuario_id=u_cons.id, organizacion_id=organizacion))
    db.commit()
    respuesta = responder(cliente, evaluador, evaluacion, ids[0], "C").json()
    norma_id = db.scalar(select(NormaVersion.norma_id).join(Evaluacion).where(Evaluacion.id == evaluacion))
    escrituras = [
        ("post", "/organizaciones", {"json": {"nombre": "X", "numero_personas": 1, "perfil_objetivo": "Básico"}}),
        ("post", "/evaluaciones", {"json": {"organizacion_id": organizacion, "norma_id": norma_id}}),
        ("put", f"/evaluaciones/{evaluacion}/respuestas/{ids[1]}", {"json": {"valor": "C"}}),
        (
            "post",
            f"/respuestas/{respuesta['id']}/evidencias",
            {"json": {"tipo": "enlace", "ruta": "https://ejemplo.org", "descripcion": "d"}},
        ),
        ("post", f"/respuestas/{respuesta['id']}/archivos", {"files": {"archivo": ("a.txt", b"x", "text/plain")}}),
    ]
    lecturas = [
        "/organizaciones",
        f"/organizaciones/{organizacion}/resumen",
        "/evaluaciones",
        f"/evaluaciones/{evaluacion}/resumen",
        f"/respuestas/{respuesta['id']}/evidencias",
    ]
    for metodo, ruta, cuerpo in escrituras:
        assert getattr(cliente, metodo)(ruta, headers=consultor, **cuerpo).status_code == 403, ruta
        assert getattr(cliente, metodo)(ruta, **cuerpo).status_code == 401, ruta
    for ruta in lecturas:
        assert cliente.get(ruta, headers=consultor).status_code == 200, ruta
        assert cliente.get(ruta).status_code == 401, ruta
    assert db.scalar(select(func.count(Respuesta.id))) == 1 and db.scalar(select(func.count(Evidencia.id))) == 0


def test_cp_eval_11_el_admin_tambien_puede_escribir(cliente, db, cabecera_admin):
    _, evaluacion, ids = evaluacion_lista(cliente, db, cabecera_admin, [2], ["C"])
    assert resumen(cliente, cabecera_admin, evaluacion)["conteos"]["c"] == 1


def test_cp_eval_12_los_datos_sobreviven_a_reiniciar_la_aplicacion(config):
    with TestClient(crear_app(config)) as primero:
        cabecera = token(primero, *ADMIN)
        sesion = primero.app.state.fabrica_sesiones()
        norma_id, apartados = crear_norma(sesion, [3])
        sesion.close()
        organizacion = crear_organizacion(primero, cabecera)
        evaluacion = crear_evaluacion(primero, cabecera, organizacion, norma_id)
        ids = apartados[0]
        marcar(primero, cabecera, evaluacion, ids, ["C", "P", "NC"])
        respuesta = responder(primero, cabecera, evaluacion, ids[0], "C").json()
        primero.post(
            f"/respuestas/{respuesta['id']}/evidencias",
            json={"tipo": "enlace", "ruta": "https://ejemplo.org/acta", "descripcion": "Acta"},
            headers=cabecera,
        )
        antes = resumen(primero, cabecera, evaluacion)

    with TestClient(crear_app(config)) as segundo:  # misma base de datos y mismos archivos
        despues = resumen(segundo, token(segundo, *ADMIN), evaluacion)

    assert despues == antes
    assert despues["conteos"] == {"c": 1, "p": 1, "nc": 1, "na": 0, "sin_responder": 0}
    assert despues["apartados"][0]["items"][0]["evidencias"] == 1


# ---------------------------------------------------------------- M5: resumen de una evaluación


def test_cp_m5_01_resumen_de_la_evaluacion_de_referencia(cliente, db, evaluador):
    _, evaluacion, _ = evaluacion_lista(cliente, db, evaluador, [10], ["C"] * 5 + ["P"] * 2 + ["NC"] + ["NA"] * 2)
    vista = resumen(cliente, evaluador, evaluacion)
    assert vista["porcentaje"] == 75.0 and vista["estado"] == "En progreso"
    assert vista["conteos"] == {"c": 5, "p": 2, "nc": 1, "na": 2, "sin_responder": 0}
    assert set(vista) == {"evaluacion", "organizacion", "norma", "porcentaje", "estado", "conteos", "apartados", "brechas"}


def test_cp_m5_02_el_porcentaje_global_se_calcula_sobre_todos_los_items(cliente, db, evaluador):
    # Apartado A: 2 ítems en C. Apartado B: 4 ítems con C, NC, NC, NC. El promedio de apartados daría 62,5.
    _, evaluacion, _ = evaluacion_lista(cliente, db, evaluador, [2, 4], ["C", "C", "C", "NC", "NC", "NC"])
    vista = resumen(cliente, evaluador, evaluacion)
    assert [a["porcentaje"] for a in vista["apartados"]] == [100.0, 25.0]
    assert vista["porcentaje"] == 50.0 and vista["estado"] == "En progreso"


def test_cp_m5_03_todo_no_aplica_da_porcentaje_nulo_sin_error(cliente, db, evaluador):
    _, evaluacion, _ = evaluacion_lista(cliente, db, evaluador, [5], ["NA"] * 5)
    vista = resumen(cliente, evaluador, evaluacion)
    assert vista["porcentaje"] is None and vista["estado"] == "No aplica"
    assert vista["apartados"][0]["porcentaje"] is None


def test_cp_m5_04_las_brechas_son_solo_p_y_nc_con_su_accion_de_mejora(cliente, db, evaluador):
    _, evaluacion, ids = evaluacion_lista(cliente, db, evaluador, [6], ["C", "P", "NC", "NA"])  # los 2 últimos, sin responder
    responder(cliente, evaluador, evaluacion, ids[1], "P", accion_mejora="Completar el plan")
    responder(cliente, evaluador, evaluacion, ids[2], "NC", accion_mejora="Definir roles")
    vista = resumen(cliente, evaluador, evaluacion)
    assert [(b["item"], b["valor"], b["accion_mejora"]) for b in vista["brechas"]] == [
        ("A1.3", "NC", "Definir roles"),
        ("A1.2", "P", "Completar el plan"),
    ]  # primero las no conformes
    assert vista["conteos"]["sin_responder"] == 2
    assert "A1.5" not in json.dumps(vista["brechas"])  # lo que no se respondió no es una brecha


def test_cp_m5_05_sin_p_ni_nc_las_brechas_son_una_lista_vacia(cliente, db, evaluador):
    _, evaluacion, _ = evaluacion_lista(cliente, db, evaluador, [3], ["C", "C", "NA"])
    assert resumen(cliente, evaluador, evaluacion)["brechas"] == []


def test_cp_m5_12_el_estado_cambia_solo_al_pasar_los_umbrales(cliente, db, evaluador):
    _, evaluacion, ids = evaluacion_lista(cliente, db, evaluador, [10], [])
    esperado = {3: (30.0, "En inicio"), 4: (40.0, "En progreso"), 8: (80.0, "Casi conforme"), 10: (100.0, "Conforme")}
    for cantidad, item in enumerate(ids, start=1):
        assert responder(cliente, evaluador, evaluacion, item, "C").status_code == 200
        if cantidad in esperado:
            vista = resumen(cliente, evaluador, evaluacion)
            assert (vista["porcentaje"], vista["estado"]) == esperado[cantidad], cantidad


def test_cp_eval_17_resumen_de_evaluacion_inexistente_da_404(cliente, evaluador):
    respuesta = cliente.get("/evaluaciones/999999/resumen", headers=evaluador)
    assert respuesta.status_code == 404 and isinstance(respuesta.json()["detail"], str)


# ---------------------------------------------------------------- M5: resumen de una organización


def _evaluar(cliente, db, cabecera, organizacion: int, tamano: int, valores: list) -> tuple[int, int]:
    norma_id, apartados = crear_norma(db, [tamano])
    evaluacion = crear_evaluacion(cliente, cabecera, organizacion, norma_id)
    marcar(cliente, cabecera, evaluacion, apartados[0], valores)
    return norma_id, evaluacion


def test_cp_m5_06_la_organizacion_promedia_sus_normas(cliente, db, evaluador):
    organizacion = crear_organizacion(cliente, evaluador)
    _evaluar(cliente, db, evaluador, organizacion, 2, ["C", "C"])  # 100 %
    _evaluar(cliente, db, evaluador, organizacion, 2, ["C", "NC"])  # 50 %
    vista = cliente.get(f"/organizaciones/{organizacion}/resumen", headers=evaluador).json()
    assert set(vista) == {"organizacion", "porcentaje", "estado", "conteos", "normas"}
    assert vista["porcentaje"] == 75.0 and vista["estado"] == "En progreso"
    assert [(n["porcentaje"], n["estado"]) for n in vista["normas"]] == [(100.0, "Conforme"), (50.0, "En progreso")]
    assert vista["conteos"] == {"c": 3, "p": 0, "nc": 1, "na": 0, "sin_responder": 0}
    assert vista["organizacion"]["id"] == organizacion


def test_cp_m5_07_de_cada_norma_cuenta_su_evaluacion_mas_reciente(cliente, db, evaluador):
    organizacion = crear_organizacion(cliente, evaluador)
    norma_id, apartados = crear_norma(db, [5])
    vieja = crear_evaluacion(cliente, evaluador, organizacion, norma_id)
    marcar(cliente, evaluador, vieja, apartados[0], ["C", "C", "NC", "NC", "NC"])  # 40 %
    nueva = crear_evaluacion(cliente, evaluador, organizacion, norma_id)
    marcar(cliente, evaluador, nueva, apartados[0], ["C", "C", "C", "C", "NC"])  # 80 %
    fijar_fecha(db, vieja, dia(2026, 12, 1))
    fijar_fecha(db, nueva, dia(2026, 12, 8))

    vista = cliente.get(f"/organizaciones/{organizacion}/resumen", headers=evaluador).json()
    assert vista["porcentaje"] == 80.0
    assert [n["id"] for n in vista["normas"]] == [nueva]  # una fila por norma, la más reciente

    fijar_fecha(db, vieja, dia(2026, 12, 8))  # empate de fecha: cuenta la de mayor id
    vista = cliente.get(f"/organizaciones/{organizacion}/resumen", headers=evaluador).json()
    assert [n["id"] for n in vista["normas"]] == [nueva] and vista["porcentaje"] == 80.0


def test_cp_m5_16_la_evaluacion_mas_reciente_cuenta_aunque_este_vacia(cliente, db, evaluador):
    organizacion = crear_organizacion(cliente, evaluador)
    norma_id, apartados = crear_norma(db, [5])
    vieja = crear_evaluacion(cliente, evaluador, organizacion, norma_id)
    marcar(cliente, evaluador, vieja, apartados[0], ["C", "C", "C", "C", "NC"])  # 80 %
    nueva = crear_evaluacion(cliente, evaluador, organizacion, norma_id)  # sin una sola respuesta
    fijar_fecha(db, vieja, dia(2026, 12, 1))
    fijar_fecha(db, nueva, dia(2026, 12, 8))

    vista = cliente.get(f"/organizaciones/{organizacion}/resumen", headers=evaluador).json()
    assert vista["porcentaje"] == 0.0 and vista["estado"] == "No iniciado"  # la vacía reemplaza a la del 80 %
    assert [n["id"] for n in vista["normas"]] == [nueva]

    historial = cliente.get(f"/evaluaciones?organizacion_id={organizacion}", headers=evaluador).json()
    assert [e["id"] for e in historial] == [nueva, vieja]  # la anterior se conserva en el historial (RF-14)
    assert [e["porcentaje"] for e in historial] == [0.0, 80.0]


def test_cp_m5_13_la_evidencia_no_cambia_el_porcentaje_y_el_resumen_deja_ver_los_c_sin_ella(cliente, db, evaluador):
    # Dos ítems en C y una sola evidencia. La fórmula de la guía (§4.5) no pide evidencia: el aviso «Cumple sin
    # evidencia» de la pantalla se calcula con el número de evidencias de cada ítem, que el resumen ya trae.
    _, evaluacion, _ = evaluacion_lista(cliente, db, evaluador, [2], ["C", "C"])
    antes = resumen(cliente, evaluador, evaluacion)
    assert antes["porcentaje"] == 100.0 and antes["estado"] == "Conforme"
    assert [(i["valor"], i["evidencias"]) for i in antes["apartados"][0]["items"]] == [("C", 0), ("C", 0)]

    primero = antes["apartados"][0]["items"][0]["respuesta_id"]
    nueva = cliente.post(
        f"/respuestas/{primero}/evidencias",
        json={"tipo": "enlace", "ruta": "https://ejemplo.org/acta", "descripcion": "Acta"},
        headers=evaluador,
    )
    assert nueva.status_code == 201

    despues = resumen(cliente, evaluador, evaluacion)
    assert [(i["valor"], i["evidencias"]) for i in despues["apartados"][0]["items"]] == [("C", 1), ("C", 0)]
    for campo in ("porcentaje", "estado", "conteos"):  # la evidencia no cuenta en el cálculo
        assert despues[campo] == antes[campo]


def test_cp_m5_08_organizacion_sin_evaluaciones_es_cero_no_iniciado(cliente, evaluador):
    organizacion = crear_organizacion(cliente, evaluador)
    vista = cliente.get(f"/organizaciones/{organizacion}/resumen", headers=evaluador).json()
    assert vista["porcentaje"] == 0.0 and vista["estado"] == "No iniciado" and vista["normas"] == []
    assert vista["conteos"] == {"c": 0, "p": 0, "nc": 0, "na": 0, "sin_responder": 0}


def test_cp_m5_14_norma_no_aplica_no_entra_al_promedio_y_todas_no_aplica_da_nulo(cliente, db, evaluador):
    organizacion = crear_organizacion(cliente, evaluador)
    _evaluar(cliente, db, evaluador, organizacion, 2, ["C", "C"])
    _evaluar(cliente, db, evaluador, organizacion, 2, ["NA", "NA"])
    vista = cliente.get(f"/organizaciones/{organizacion}/resumen", headers=evaluador).json()
    assert vista["porcentaje"] == 100.0 and vista["estado"] == "Conforme"
    assert vista["conteos"]["na"] == 2 and len(vista["normas"]) == 2

    otra = crear_organizacion(cliente, evaluador, "Otra S.A.")
    _evaluar(cliente, db, evaluador, otra, 2, ["NA", "NA"])
    todas = cliente.get(f"/organizaciones/{otra}/resumen", headers=evaluador).json()
    assert todas["porcentaje"] is None and todas["estado"] == "No aplica"


def test_cp_m5_14_norma_sin_respuestas_cuenta_como_cero_en_el_promedio(cliente, db, evaluador):
    organizacion = crear_organizacion(cliente, evaluador)
    _evaluar(cliente, db, evaluador, organizacion, 2, ["C", "C"])
    _evaluar(cliente, db, evaluador, organizacion, 2, [])
    vista = cliente.get(f"/organizaciones/{organizacion}/resumen", headers=evaluador).json()
    assert vista["porcentaje"] == 50.0 and vista["estado"] == "En progreso"


def test_cp_m5_15_el_resumen_de_organizacion_se_limita_a_una_familia(cliente, db, evaluador, cabecera_admin):
    organizacion = crear_organizacion(cliente, evaluador)
    _evaluar(cliente, db, evaluador, organizacion, 2, ["C", "C"])
    familia_29110 = next(f["id"] for f in cliente.get("/familias").json() if f["nombre"] == "ISO/IEC 29110")
    otra = cliente.post("/admin/familias", json={"nombre": "ISO/IEC 25010", "descripcion": ""}, headers=cabecera_admin).json()

    en_su_familia = cliente.get(f"/organizaciones/{organizacion}/resumen?familia_id={familia_29110}", headers=evaluador).json()
    assert en_su_familia["porcentaje"] == 100.0 and len(en_su_familia["normas"]) == 1
    en_otra = cliente.get(f"/organizaciones/{organizacion}/resumen?familia_id={otra['id']}", headers=evaluador).json()
    assert en_otra["porcentaje"] == 0.0 and en_otra["estado"] == "No iniciado" and en_otra["normas"] == []
    assert cliente.get(f"/organizaciones/{organizacion}/resumen?familia_id=999999", headers=evaluador).status_code == 404
    assert cliente.get(f"/organizaciones/{organizacion}/resumen?familia_id=0", headers=evaluador).status_code == 422


def test_cp_eval_17_resumen_de_organizacion_inexistente_da_404(cliente, evaluador):
    assert cliente.get("/organizaciones/999999/resumen", headers=evaluador).status_code == 404


# ---------------------------------------------------------------- M5: historial


def test_cp_m5_09_historial_de_mas_reciente_a_mas_antigua_sin_tocar_las_anteriores(cliente, db, evaluador):
    organizacion = crear_organizacion(cliente, evaluador)
    norma_id, apartados = crear_norma(db, [4])
    ids = apartados[0]
    creadas = []
    for valores, fecha in ((["NC"] * 4, dia(2026, 12, 1)), (["C", "NC", "NC", "NC"], dia(2026, 12, 3)), (["C", "C", "NC", "NC"], dia(2026, 12, 5))):
        evaluacion = crear_evaluacion(cliente, evaluador, organizacion, norma_id)
        marcar(cliente, evaluador, evaluacion, ids, valores)
        fijar_fecha(db, evaluacion, fecha)
        creadas.append(evaluacion)
    primera_antes = resumen(cliente, evaluador, creadas[0])

    url = f"/evaluaciones?organizacion_id={organizacion}&norma_id={norma_id}"
    historial = cliente.get(url, headers=evaluador).json()
    assert [e["id"] for e in historial] == creadas[::-1]
    assert [(e["porcentaje"], e["estado"]) for e in historial] == [
        (50.0, "En progreso"), (25.0, "En inicio"), (0.0, "En inicio")
    ]
    assert set(historial[0]) == {
        "id", "organizacion_id", "norma_id", "norma_version_id", "fecha", "evaluador_id", "porcentaje", "estado"
    }

    cuarta = crear_evaluacion(cliente, evaluador, organizacion, norma_id)  # nueva evaluación: no cambia las anteriores
    assert resumen(cliente, evaluador, creadas[0]) == primera_antes
    assert [e["id"] for e in cliente.get(url, headers=evaluador).json()][0] == cuarta
    assert cliente.get(url, headers=evaluador).json()[0]["estado"] == "No iniciado"


def test_cp_m5_10_el_historial_filtra_por_organizacion_y_da_404_si_el_filtro_no_existe(cliente, db, evaluador):
    norma_id, _ = crear_norma(db, [2])
    a = crear_organizacion(cliente, evaluador, "A")
    b = crear_organizacion(cliente, evaluador, "B")
    de_a = crear_evaluacion(cliente, evaluador, a, norma_id)
    crear_evaluacion(cliente, evaluador, b, norma_id)
    sin_evaluaciones = crear_organizacion(cliente, evaluador, "C")

    assert [e["id"] for e in cliente.get(f"/evaluaciones?organizacion_id={a}", headers=evaluador).json()] == [de_a]
    assert cliente.get(f"/evaluaciones?organizacion_id={sin_evaluaciones}", headers=evaluador).json() == []
    assert len(cliente.get("/evaluaciones", headers=evaluador).json()) == 2
    assert cliente.get("/evaluaciones?organizacion_id=999999", headers=evaluador).status_code == 404
    assert cliente.get("/evaluaciones?norma_id=999999", headers=evaluador).status_code == 404
    assert cliente.get("/evaluaciones?organizacion_id=0", headers=evaluador).status_code == 422
    assert cliente.get("/evaluaciones?organizacion_id=abc", headers=evaluador).status_code == 422


def test_cp_m5_09_el_historial_empata_por_fecha_con_el_id_mayor_primero(cliente, db, evaluador):
    norma_id, _ = crear_norma(db, [2])
    organizacion = crear_organizacion(cliente, evaluador)
    primera = crear_evaluacion(cliente, evaluador, organizacion, norma_id)
    segunda = crear_evaluacion(cliente, evaluador, organizacion, norma_id)
    fijar_fecha(db, primera, dia(2026, 12, 4))
    fijar_fecha(db, segunda, dia(2026, 12, 4))
    assert [e["id"] for e in cliente.get("/evaluaciones", headers=evaluador).json()] == [segunda, primera]


def test_cp_eval_18_el_resumen_trae_el_id_de_la_respuesta_y_el_consultor_ve_las_evidencias(cliente, db, evaluador, consultor):
    from app.models import Usuario, UsuarioProyecto

    organizacion, evaluacion, ids = evaluacion_lista(cliente, db, evaluador, [2], [])
    u_cons = db.scalar(select(Usuario).where(Usuario.correo == "consultor@prueba.local"))
    db.add(UsuarioProyecto(usuario_id=u_cons.id, organizacion_id=organizacion))
    db.commit()
    respuesta = responder(cliente, evaluador, evaluacion, ids[0], "C").json()
    cliente.post(
        f"/respuestas/{respuesta['id']}/evidencias",
        json={"tipo": "enlace", "ruta": "https://ejemplo.org/acta", "descripcion": "Acta"},
        headers=evaluador,
    )
    items = resumen(cliente, consultor, evaluacion)["apartados"][0]["items"]
    assert [item["respuesta_id"] for item in items] == [respuesta["id"], None]  # el ítem sin responder no tiene respuesta
    visibles = cliente.get(f"/respuestas/{items[0]['respuesta_id']}/evidencias", headers=consultor)
    assert visibles.status_code == 200 and [e["descripcion"] for e in visibles.json()] == ["Acta"]
