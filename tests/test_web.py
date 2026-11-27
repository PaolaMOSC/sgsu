"""Pruebas funcionales (sistema) a través de HTTP: autenticación, control de acceso y flujo completo."""
import re

import pytest

USUARIOS_DEMO = ["admin", "supervisor", "funcionario", "estudiante"]


def test_raiz_redirige_a_login(web):
    r = web.get("/")
    assert r.status_code == 302 and "/login" in r.headers["Location"]


def test_login_y_logout(web):
    r = web.login("admin", "Admin123*")
    assert r.status_code == 302 and r.headers["Location"].endswith("/admin/usuarios")
    web.post("/logout")
    assert web.get("/admin/usuarios").status_code == 302


def test_login_fallido(web):
    r = web.login("admin", "incorrecta")
    assert r.status_code == 401 and "incorrectos" in r.get_data(as_text=True)


def test_csrf_obligatorio(web):
    r = web.c.post("/login", data={"correo": "administrador@sgsu.edu.co", "clave": "Admin123*"})
    assert r.status_code == 400


def test_redireccion_abierta_bloqueada(web):
    r = web.c.post("/login?next=//sitio-malicioso.com",
                   data={"correo": "administrador@sgsu.edu.co", "clave": "Admin123*", "_csrf": "tok"})
    assert "sitio-malicioso" not in r.headers["Location"]


def test_cabeceras_de_seguridad(web):
    r = web.get("/login")
    assert r.headers["X-Frame-Options"] == "DENY" and r.headers["X-Content-Type-Options"] == "nosniff"


# Matriz de acceso por rol (RF01)
MATRIZ = {
    "/admin/usuarios": {"admin": 200, "supervisor": 403, "funcionario": 403, "estudiante": 403},
    "/admin/categorias": {"admin": 200, "supervisor": 403, "funcionario": 403, "estudiante": 403},
    "/admin/parametros": {"admin": 200, "supervisor": 403, "funcionario": 403, "estudiante": 403},
    "/reportes/": {"admin": 200, "supervisor": 200, "funcionario": 403, "estudiante": 403},
    "/reportes/exportar.csv": {"admin": 200, "supervisor": 200, "funcionario": 403, "estudiante": 403},
    "/solicitudes/nueva": {"admin": 403, "supervisor": 403, "funcionario": 200, "estudiante": 200},
    "/solicitudes/": {"admin": 200, "supervisor": 200, "funcionario": 200, "estudiante": 200},
    "/notificaciones/": {"admin": 200, "supervisor": 200, "funcionario": 200, "estudiante": 200},
}


@pytest.mark.parametrize("rol", USUARIOS_DEMO)
@pytest.mark.parametrize("url", MATRIZ)
def test_matriz_de_acceso(web, rol, url):
    web.login(rol, "Admin123*" if rol == "admin" else "Clave123*")
    assert web.get(url).status_code == MATRIZ[url][rol]


def test_sin_sesion_redirige(web):
    for url in MATRIZ:
        r = web.get(url)
        assert r.status_code == 302 and "/login" in r.headers["Location"]


def test_estudiante_no_ve_solicitud_ajena(web):
    web.login("estudiante")
    html = web.get("/solicitudes/").get_data(as_text=True)
    assert "Cancelación de asignatura" not in html  # pertenece a otra estudiante
    assert web.get("/solicitudes/3").status_code == 403
    assert web.get("/solicitudes/999").status_code == 404


def test_flujo_completo_por_http(web):
    # 1. Estudiante registra
    web.login("estudiante")
    r = web.post("/solicitudes/nueva", categoria="2", asunto="Plataforma virtual caída",
                 descripcion="No carga el curso de Ingeniería de Software.", prioridad="ALTA", canal="WEB")
    assert r.status_code == 302
    sid = int(re.search(r"/solicitudes/(\d+)", r.headers["Location"]).group(1))
    assert "Registrada" in web.get(f"/solicitudes/{sid}").get_data(as_text=True)
    web.post("/logout")

    # 2. Supervisor asigna
    web.login("supervisor")
    web.post(f"/solicitudes/{sid}/asignar", responsable="4", motivo="Soporte TIC atiende plataforma")
    assert "Laura Funcionaria" in web.get(f"/solicitudes/{sid}").get_data(as_text=True)
    web.post("/logout")

    # 3. Funcionaria atiende y resuelve (primero intenta sin solución)
    web.login("funcionaria2")
    assert "Plataforma virtual caída" in web.get("/notificaciones/").get_data(as_text=True)
    web.post(f"/solicitudes/{sid}/estado", destino="EN_PROCESO", motivo="Revisando servidor")
    r = web.post(f"/solicitudes/{sid}/estado", destino="RESUELTA", motivo="Listo", solucion="")
    web.get(r.headers["Location"])
    web.post(f"/solicitudes/{sid}/observacion", texto="Se reinició el servicio Moodle")
    web.post(f"/solicitudes/{sid}/estado", destino="RESUELTA", motivo="Servicio restablecido",
             solucion="Se reinició el servidor y se verificó el acceso")
    web.post("/logout")

    # 4. Estudiante cierra
    web.login("estudiante")
    web.post(f"/solicitudes/{sid}/estado", destino="CERRADA", motivo="Funciona correctamente")
    html = web.get(f"/solicitudes/{sid}").get_data(as_text=True)
    assert "Cerrada" in html and "no admite modificaciones" in html
    assert html.count('class="linea"') >= 6  # 5 cambios de estado + 1 observación


def test_estudiante_no_puede_asignar_por_http(web):
    web.login("estudiante")
    assert web.post("/solicitudes/5/asignar", responsable="3", motivo="Intento").status_code == 403


def test_transicion_invalida_muestra_error(web):
    web.login("supervisor")
    r = web.post("/solicitudes/5/estado", destino="CERRADA", motivo="Cerrar directo")
    html = web.get(r.headers["Location"]).get_data(as_text=True)
    assert "No se puede pasar de Registrada a Cerrada" in html


def test_admin_crea_usuario_y_categoria(web):
    web.login("admin", "Admin123*")
    r = web.post("/admin/usuarios/nuevo", documento="5555555", nombre="Pedro Pruebas", correo="pedro@u.edu.co",
                 rol="FUNCIONARIO", dependencia="Biblioteca", activo="1", clave="Segura123")
    assert r.status_code == 302
    assert "Pedro Pruebas" in web.get("/admin/usuarios?q=Pedro").get_data(as_text=True)
    r = web.post("/admin/categorias/nueva", nombre="Laboratorios", descripcion="Préstamo de equipos", horas="24",
                 activa="1")
    assert r.status_code == 302 and "Laboratorios" in web.get("/admin/categorias").get_data(as_text=True)
    r = web.post("/admin/usuarios/nuevo", documento="x", nombre="", correo="", rol="ESTUDIANTE", clave="")
    assert r.status_code == 200 and "documento" in r.get_data(as_text=True)
    assert web.get("/admin/usuarios/999").status_code == 404
    web.post("/admin/parametros", clave="factor_prioridad_ALTA", valor="0.4")
    assert "0.4" in web.get("/admin/parametros").get_data(as_text=True)


def test_reportes_y_exportacion(web):
    web.login("supervisor")
    html = web.get("/reportes/?desde=2020-01-01").get_data(as_text=True)
    assert "Por categoría" in html and "Resueltas dentro del plazo" in html
    r = web.get("/reportes/exportar.csv")
    assert r.mimetype == "text/csv" and "SOL-" in r.get_data(as_text=True)


def test_cambiar_clave_y_notificaciones(web):
    web.login("estudiante")
    r = web.post("/perfil/clave", actual="Clave123*", nueva="OtraClave1")
    assert r.status_code == 302
    web.post("/notificaciones/leer")
    assert "Notificaciones (" not in web.get("/solicitudes/").get_data(as_text=True)
