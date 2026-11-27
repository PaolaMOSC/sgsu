import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sgsu import create_app  # noqa: E402
from sgsu.db import conectar, crear_esquema, sembrar_basicos, sembrar_demo  # noqa: E402
from sgsu.servicios.fabrica import construir_servicios  # noqa: E402


@pytest.fixture
def con(tmp_path):
    c = conectar(str(tmp_path / "test.sqlite"))
    crear_esquema(c)
    sembrar_basicos(c)
    sembrar_demo(c)
    yield c
    c.close()


@pytest.fixture
def srv(con, tmp_path):
    return construir_servicios(con, str(tmp_path / "correo.log"))


# Prefijo usado en las pruebas -> correo de demostración
CORREOS = {"admin": "administrador", "supervisor": "supervisor", "funcionario": "funcionario1",
           "funcionaria2": "funcionario2", "estudiante": "estudiante1", "estudiante2": "estudiante2"}


def correo(prefijo):
    return f"{CORREOS.get(prefijo, prefijo)}@sgsu.edu.co"


@pytest.fixture
def usuarios(srv):
    def por_correo(prefijo):
        return srv.usuarios.repo.por_correo(correo(prefijo))
    return {k: por_correo(k) for k in ("admin", "supervisor", "funcionario", "funcionaria2", "estudiante", "estudiante2")}


@pytest.fixture
def app(tmp_path):
    ruta = str(tmp_path / "web.sqlite")
    c = conectar(ruta)
    crear_esquema(c)
    sembrar_basicos(c)
    sembrar_demo(c)
    c.close()
    return create_app({"TESTING": True, "DATABASE": ruta, "SECRET_KEY": "test",
                       "CORREO_LOG": str(tmp_path / "correo.log")})


class Navegador:
    """Cliente HTTP que maneja el token CSRF y el inicio de sesión."""

    def __init__(self, client):
        self.c = client
        with client.session_transaction() as s:
            s["_csrf"] = "tok"

    def login(self, prefijo, clave="Clave123*"):
        return self.post("/login", correo=correo(prefijo), clave=clave)

    def post(self, url, **datos):
        datos.setdefault("_csrf", "tok")
        r = self.c.post(url, data=datos)
        # login/logout regeneran la sesión (evita fijación de sesión): se restablece el token de prueba
        with self.c.session_transaction() as s:
            s["_csrf"] = "tok"
        return r

    def get(self, url):
        return self.c.get(url)


@pytest.fixture
def web(app):
    return Navegador(app.test_client())
