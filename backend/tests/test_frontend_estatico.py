from fastapi.testclient import TestClient
from app.main import crear_app


def test_estaticos_no_interceptan_api(tmp_path, monkeypatch, config):
    web = tmp_path/'web'
    web.mkdir()
    (web/'index.html').write_text('<h1>Interfaz de prueba</h1>', encoding='utf-8')
    monkeypatch.setenv('FRONTEND_DIST', str(web))
    with TestClient(crear_app(config)) as cliente:
        assert 'Interfaz de prueba' in cliente.get('/').text
        assert cliente.get('/salud').json()['estado']=='ok'
        assert isinstance(cliente.get('/familias').json(),list)
        assert cliente.get('/admin/usuarios').status_code==401
