from copy import deepcopy
import json
from app.config import RAIZ_REPO
from app.models import Familia, Norma, NormaVersion


def crear(cliente, headers):
    familia = cliente.post('/admin/familias', headers=headers, json={'nombre': 'Prueba CRUD', 'descripcion': ''}).json()
    ficha = json.loads((RAIZ_REPO/'contenido/normas/29110-5-4.json').read_text(encoding='utf-8'))
    ficha['familia'] = familia['nombre']
    assert cliente.post(f"/admin/familias/{familia['id']}/normas/importar", headers=headers, json=ficha).status_code == 201
    return familia['id'], ficha


def test_renombrar_y_eliminar_familia(cliente, cabecera_admin):
    id, ficha = crear(cliente, cabecera_admin)
    url=f'/admin/familias/{id}'
    assert cliente.put(url, headers=cabecera_admin, json={'nombre':'Renombrada','descripcion':'Nueva'}).status_code==200
    assert cliente.get(f"/familias/{id}/normas/{ficha['codigo']}").json()['familia']=='Renombrada'
    assert cliente.delete(url, headers=cabecera_admin).status_code==200
    assert cliente.get(f'/familias/{id}/normas').status_code==404


def test_carga_semilla_no_revierte_el_borrado_al_reiniciar(cliente,cabecera_admin,config):
    from app.main import crear_app
    from fastapi.testclient import TestClient
    familia=next(f for f in cliente.get('/familias').json() if f['nombre']=='ISO/IEC 29110')
    assert cliente.delete(f"/admin/familias/{familia['id']}/normas/29110-5-4",headers=cabecera_admin).status_code==200
    with TestClient(crear_app(config)) as otro:
        assert otro.get(f"/familias/{familia['id']}/normas/29110-5-4").status_code==404
        assert otro.get('/salud').json()['carga']['publicadas']==[]


def test_historial_impide_borrar_pero_no_renombrar(cliente, cabecera_admin, evaluacion_de_ejemplo, db):
    evaluacion_de_ejemplo()
    f=db.query(Familia).filter_by(nombre='ISO/IEC 29110').one()
    id=f.id
    old=db.query(NormaVersion).join(Norma).filter(Norma.codigo=='29110-5-4').one()
    old_id=old.id
    assert cliente.delete(f'/admin/familias/{id}',headers=cabecera_admin).status_code==409
    assert cliente.delete(f'/admin/familias/{id}/normas/29110-5-4',headers=cabecera_admin).status_code==409
    assert cliente.put(f'/admin/familias/{id}',headers=cabecera_admin,json={'nombre':'Renombrada con historial','descripcion':''}).status_code==200
    db.expire_all()
    assert db.get(NormaVersion,old_id).ficha_json['familia']=='ISO/IEC 29110'
    assert cliente.get(f'/familias/{id}/normas/29110-5-4').json()['familia']=='Renombrada con historial'


def test_retirar_items_y_apartados_respeta_validacion(cliente,cabecera_admin):
    id,ficha=crear(cliente,cabecera_admin)
    base=f"/admin/familias/{id}/normas/{ficha['codigo']}"
    a=ficha['apartados'][0]
    assert cliente.delete(base+f"/apartados/{a['codigo']}/items/{a['items'][0]['codigo']}",headers=cabecera_admin).status_code==200
    assert cliente.delete(base+'/apartados/NO-EXISTE',headers=cabecera_admin).status_code==404
    assert cliente.delete(base,headers=cabecera_admin).status_code==200


def test_no_admin_no_borra(cliente,crear_usuario):
    from tests.conftest import token
    h=token(cliente,**crear_usuario('consultor'))
    for url in ['/admin/familias/1','/admin/familias/1/normas/29110-5-4', '/admin/familias/1/normas/29110-5-4/apartados/E1']:
        assert cliente.delete(url,headers=h).status_code==403
        assert cliente.delete(url).status_code==401
