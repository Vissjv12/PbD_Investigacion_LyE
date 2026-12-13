"""CP-SEG-02 a 05: permisos, ciclo de cuenta y conservación de acceso/historial."""
import pytest
from app.models import Usuario
from tests.conftest import token


def entrada(**cambios):
    return {"nombre": "Evaluador", "correo": "nuevo@prueba.local", "rol": "evaluador",
            "password": "clave-nueva-123", **cambios}


def test_ciclo_cuenta_y_revocacion_de_token(cliente, cabecera_admin, db):
    r = cliente.post('/admin/usuarios', headers=cabecera_admin, json=entrada())
    assert r.status_code == 201
    u = r.json()
    assert 'password' not in u and 'password_hash' not in u
    assert db.get(Usuario, u['id']).password_hash != entrada()['password']
    sesion = token(cliente, entrada()['correo'], entrada()['password'])
    assert cliente.get('/auth/yo', headers=sesion).status_code == 200
    datos = entrada(nombre='Consultor', rol='consultor'); datos.pop('password')
    assert cliente.put(f"/admin/usuarios/{u['id']}", headers=cabecera_admin, json=datos).status_code == 200
    assert cliente.get('/auth/yo', headers=sesion).json()['rol'] == 'consultor'
    assert cliente.delete(f"/admin/usuarios/{u['id']}", headers=cabecera_admin).status_code == 200
    assert cliente.get('/auth/yo', headers=sesion).status_code == 401
    assert cliente.post('/auth/login', json={"correo": datos['correo'], "password": entrada()['password']}).status_code == 401
    assert db.get(Usuario, u['id']) is not None  # Se conserva la identidad histórica.
    datos['habilitado'] = True
    assert cliente.put(f"/admin/usuarios/{u['id']}", headers=cabecera_admin, json=datos).status_code == 200
    assert token(cliente, datos['correo'], entrada()['password'])


@pytest.mark.parametrize('rol', ['consultor', 'evaluador', None])
def test_no_admin_no_puede_gestionar(cliente, crear_usuario, rol):
    h = token(cliente, **crear_usuario(rol)) if rol else {}
    for method, url, datos in [('GET', '/admin/usuarios', None), ('POST', '/admin/usuarios', entrada()),
                                ('PUT', '/admin/usuarios/1', entrada()), ('DELETE', '/admin/usuarios/1', None)]:
        r = cliente.request(method, url, headers=h, **({'json': datos} if datos else {}))
        assert r.status_code == (403 if rol else 401)


def test_contraseñas_y_correo_duplicado(cliente, cabecera_admin):
    for clave in ['corta', 'á' * 37, None]:
        assert cliente.post('/admin/usuarios', headers=cabecera_admin, json=entrada(password=clave)).status_code == 422
    assert cliente.post('/admin/usuarios', headers=cabecera_admin, json=entrada(correo='Nuevo@prueba.local')).status_code == 201
    assert cliente.post('/admin/usuarios', headers=cabecera_admin, json=entrada()).status_code == 409
    assert cliente.post('/admin/usuarios', headers=cabecera_admin, json=entrada(rol='superadmin')).status_code == 422


def test_no_puedo_retirar_mi_acceso_admin(cliente, cabecera_admin):
    yo = cliente.get('/auth/yo', headers=cabecera_admin).json()
    for cambios in [{'rol': 'consultor'}, {'habilitado': False}]:
        d = {k: yo[k] for k in ['nombre', 'correo', 'rol']}; d.update(cambios)
        assert cliente.put(f"/admin/usuarios/{yo['id']}", headers=cabecera_admin, json=d).status_code == 409
    assert cliente.delete(f"/admin/usuarios/{yo['id']}", headers=cabecera_admin).status_code == 409
    assert cliente.get('/admin/usuarios', headers=cabecera_admin).status_code == 200
    assert cliente.delete('/admin/usuarios/99999', headers=cabecera_admin).status_code == 404
