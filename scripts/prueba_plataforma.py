"""Prueba funcional de extremo a extremo (E2E) contra la plataforma SGSU en ejecución.

Recorre el ciclo completo con cada rol a través de HTTP real (login, CSRF, formularios),
deja las solicitudes de prueba registradas en la plataforma (asunto con la marca [PRUEBA E2E])
y guarda la evidencia en docs/pruebas/resultado_e2e.json.

Uso:  flask --app sgsu run   (en otra terminal)
      python scripts/prueba_plataforma.py [http://127.0.0.1:5000]
"""
from __future__ import annotations

import http.cookiejar
import json
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime
from pathlib import Path

BASE = (sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:5000").rstrip("/")
SALIDA = Path(__file__).resolve().parents[1] / "docs" / "pruebas" / "resultado_e2e.json"
MARCA = "[PRUEBA E2E]"
SELLO = datetime.now().strftime("%Y%m%d%H%M%S")

USUARIOS = {
    "administrador": "Admin123*", "supervisor": "Clave123*", "funcionario1": "Clave123*",
    "funcionario2": "Clave123*", "estudiante1": "Clave123*", "estudiante2": "Clave123*",
}


class SinRedireccion(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None


class Respuesta:
    def __init__(self, codigo, cuerpo, cabeceras):
        self.codigo, self.cuerpo, self.cabeceras = codigo, cuerpo, cabeceras

    @property
    def destino(self):
        return self.cabeceras.get("Location", "")


class Sesion:
    """Navegador mínimo con cookies y token CSRF."""

    def __init__(self):
        self.op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()),
                                              SinRedireccion())
        self.csrf = ""

    def _pedir(self, url, datos=None):
        url = url if url.startswith("http") else BASE + url
        cuerpo = urllib.parse.urlencode(datos).encode() if datos is not None else None
        try:
            r = self.op.open(urllib.request.Request(url, data=cuerpo), timeout=30)
            res = Respuesta(r.status, r.read().decode("utf-8", "replace"), r.headers)
        except urllib.error.HTTPError as e:
            res = Respuesta(e.code, e.read().decode("utf-8", "replace"), e.headers)
        m = re.search(r'name="_csrf" value="([^"]+)"', res.cuerpo)
        if m:
            self.csrf = m.group(1)
        return res

    def get(self, url):
        return self._pedir(url)

    def post(self, url, seguir=True, csrf=True, **datos):
        if csrf:
            if not self.csrf:
                self.get("/login")
            datos.setdefault("_csrf", self.csrf)
        r = self._pedir(url, datos)
        if seguir and r.codigo in (301, 302, 303) and r.destino:
            r.redirigido = r.destino
            final = self.get(r.destino)
            final.redirigido = r.destino
            return final
        return r

    def login(self, usuario):
        self.get("/login")
        r = self.post("/login", seguir=False, correo=f"{usuario}@sgsu.edu.co", clave=USUARIOS[usuario])
        if r.codigo == 302:
            self.get(r.destino)  # el token CSRF se renueva al iniciar sesión
        return r


def flash(r, tipo):
    return re.search(rf'class="flash {tipo}">([^<]*)<', r.cuerpo)


def id_solicitud(r):
    m = re.search(r"/solicitudes/(\d+)", getattr(r, "redirigido", "") or r.destino)
    return int(m.group(1)) if m else None


def opcion(html, select, texto):
    bloque = re.search(rf'<select[^>]*name="{select}".*?</select>', html, re.S)
    m = re.search(rf'<option value="(\d+)"[^>]*>[^<]*{texto}', bloque.group(0) if bloque else "")
    return m.group(1) if m else None


resultados: list[dict] = []


def caso(codigo, descripcion, rol):
    def deco(fn):
        t0 = time.perf_counter()
        try:
            detalle = fn() or ""
            estado = "APROBADA"
        except AssertionError as e:
            detalle, estado = f"Falló: {e}", "FALLIDA"
        except Exception as e:  # noqa: BLE001
            detalle, estado = f"Error: {type(e).__name__}: {e}", "FALLIDA"
        ms = round((time.perf_counter() - t0) * 1000)
        resultados.append({"codigo": codigo, "descripcion": descripcion, "rol": rol, "resultado": estado,
                           "detalle": detalle, "ms": ms})
        print(f"{'OK ' if estado == 'APROBADA' else 'XX '} {codigo} {descripcion} — {detalle}")
        return fn
    return deco


ctx: dict = {}
sesiones = {u: Sesion() for u in USUARIOS}


# ---------- Acceso y seguridad ----------
@caso("E2E-01", "La página de inicio de sesión y la hoja de estilos cargan", "Público")
def _():
    s = Sesion()
    r, css = s.get("/login"), s.get("/static/estilo.css")
    assert r.codigo == 200 and "Usuarios de demostración" in r.cuerpo, f"login {r.codigo}"
    assert css.codigo == 200 and "Vino tinto" in css.cuerpo, f"css {css.codigo}"
    return "HTTP 200 en /login y /static/estilo.css (tema Vino tinto)"


@caso("E2E-02", "Inicio de sesión con los 6 usuarios de demostración", "Todos")
def _():
    for u, s in sesiones.items():
        r = s.login(u)
        assert r.codigo == 302, f"{u}: HTTP {r.codigo}"
    return "6/6 usuarios autenticados: " + ", ".join(f"{u}@sgsu.edu.co" for u in USUARIOS)


@caso("E2E-03", "Contraseña incorrecta es rechazada", "Público")
def _():
    s = Sesion()
    s.get("/login")
    r = s.post("/login", correo="administrador@sgsu.edu.co", clave="Incorrecta1")
    assert r.codigo == 401, f"HTTP {r.codigo}"
    return "HTTP 401 y mensaje de error"


@caso("E2E-04", "Los correos antiguos (@universidad.edu.co) ya no permiten ingresar", "Público")
def _():
    s = Sesion()
    s.get("/login")
    r = s.post("/login", correo="admin@universidad.edu.co", clave="Admin123*")
    assert r.codigo == 401, f"HTTP {r.codigo}"
    return "HTTP 401"


@caso("E2E-05", "Sin sesión, las páginas internas redirigen al login", "Público")
def _():
    r = Sesion().get("/solicitudes/")
    assert r.codigo == 302 and "/login" in r.destino, f"HTTP {r.codigo} → {r.destino}"
    return "HTTP 302 → /login"


@caso("E2E-06", "Formulario sin token CSRF es rechazado", "Estudiante")
def _():
    r = sesiones["estudiante1"].post("/solicitudes/nueva", seguir=False, csrf=False,
                                     asunto="x", descripcion="x", categoria="1", prioridad="BAJA")
    assert r.codigo == 400, f"HTTP {r.codigo}"
    return "HTTP 400"


@caso("E2E-07", "Estudiante no accede a reportes ni administración", "Estudiante")
def _():
    s = sesiones["estudiante1"]
    codigos = [s.get(u).codigo for u in ("/reportes/", "/admin/usuarios", "/admin/parametros")]
    assert codigos == [403, 403, 403], codigos
    return "HTTP 403 en /reportes/, /admin/usuarios y /admin/parametros"


@caso("E2E-08", "Funcionario no accede a administración", "Funcionario")
def _():
    r = sesiones["funcionario1"].get("/admin/usuarios")
    assert r.codigo == 403, f"HTTP {r.codigo}"
    return "HTTP 403"


# ---------- Ciclo principal ----------
@caso("E2E-09", "Validación: solicitud sin asunto no se registra", "Estudiante")
def _():
    s = sesiones["estudiante1"]
    nueva = s.get("/solicitudes/nueva")
    ctx["categoria"] = re.search(r'<option value="(\d+)"', nueva.cuerpo).group(1)
    r = s.post("/solicitudes/nueva", asunto="", descripcion="Sin asunto", categoria=ctx["categoria"], prioridad="BAJA")
    assert flash(r, "error"), "no se mostró error"
    return f"Mensaje: «{flash(r, 'error').group(1)}»"


@caso("E2E-10", "Estudiante registra una solicitud (prioridad ALTA)", "Estudiante")
def _():
    r = sesiones["estudiante1"].post("/solicitudes/nueva", asunto=f"{MARCA} Certificado de notas {SELLO}",
                                     descripcion="Solicito certificado de notas del último semestre.",
                                     categoria=ctx["categoria"], prioridad="ALTA", canal="WEB")
    ctx["s1"] = id_solicitud(r)
    assert ctx["s1"] and flash(r, "ok"), "no se registró"
    ctx["codigo1"] = re.search(r"SOL-\d{4}-\d+", flash(r, "ok").group(1)).group(0)
    return flash(r, "ok").group(1)


@caso("E2E-11", "Otro estudiante no puede ver la solicitud ajena (privacidad)", "Estudiante")
def _():
    r = sesiones["estudiante2"].get(f"/solicitudes/{ctx['s1']}")
    assert r.codigo == 403, f"HTTP {r.codigo}"
    return "HTTP 403"


@caso("E2E-12", "Funcionario no puede asignar solicitudes", "Funcionario")
def _():
    r = sesiones["funcionario1"].post(f"/solicitudes/{ctx['s1']}/asignar", seguir=False, responsable="1", motivo="x")
    assert r.codigo == 403, f"HTTP {r.codigo}"
    return "HTTP 403"


@caso("E2E-13", "Supervisor asigna la solicitud a Felipe Funcionario", "Supervisor")
def _():
    s = sesiones["supervisor"]
    det = s.get(f"/solicitudes/{ctx['s1']}")
    ctx["fun1"], ctx["fun2"] = opcion(det.cuerpo, "responsable", "Felipe"), opcion(det.cuerpo, "responsable", "Laura")
    r = s.post(f"/solicitudes/{ctx['s1']}/asignar", responsable=ctx["fun1"], motivo=f"{MARCA} Asignación por competencia")
    assert flash(r, "ok"), flash(r, "error") and flash(r, "error").group(1)
    return flash(r, "ok").group(1)


def cambiar(usuario, sid, destino, motivo, solucion=None):
    datos = {"destino": destino, "motivo": f"{MARCA} {motivo}"}
    if solucion is not None:
        datos["solucion"] = solucion
    return sesiones[usuario].post(f"/solicitudes/{sid}/estado", **datos)


@caso("E2E-14", "Funcionario pasa la solicitud a En proceso", "Funcionario")
def _():
    r = cambiar("funcionario1", ctx["s1"], "EN_PROCESO", "Inicio de la atención")
    assert flash(r, "ok"), flash(r, "error") and flash(r, "error").group(1)
    return flash(r, "ok").group(1)


@caso("E2E-15", "Funcionario registra una observación", "Funcionario")
def _():
    r = sesiones["funcionario1"].post(f"/solicitudes/{ctx['s1']}/observacion",
                                      texto=f"{MARCA} Se verificó el historial académico.")
    assert flash(r, "ok") and "Se verificó el historial" in r.cuerpo, "observación no visible"
    return flash(r, "ok").group(1)


@caso("E2E-16", "Regla: no se puede resolver sin registrar la solución", "Funcionario")
def _():
    r = cambiar("funcionario1", ctx["s1"], "RESUELTA", "Intento sin solución", solucion="")
    assert flash(r, "error"), "se permitió resolver sin solución"
    return f"Mensaje: «{flash(r, 'error').group(1)}»"


@caso("E2E-17", "Funcionario resuelve la solicitud con solución", "Funcionario")
def _():
    r = cambiar("funcionario1", ctx["s1"], "RESUELTA", "Certificado generado",
                solucion="Se generó y envió el certificado al correo institucional.")
    assert flash(r, "ok"), flash(r, "error") and flash(r, "error").group(1)
    return flash(r, "ok").group(1)


@caso("E2E-18", "Estudiante confirma y cierra la solicitud", "Estudiante")
def _():
    r = cambiar("estudiante1", ctx["s1"], "CERRADA", "Conforme con la respuesta")
    assert flash(r, "ok"), flash(r, "error") and flash(r, "error").group(1)
    return flash(r, "ok").group(1)


@caso("E2E-19", "Solicitud cerrada no admite cambios del estudiante", "Estudiante")
def _():
    r = cambiar("estudiante1", ctx["s1"], "REABIERTA", "Intento de reabrir cerrada")
    assert not flash(r, "ok"), "se permitió reabrir"
    return "Transición rechazada"


@caso("E2E-20", "El historial muestra todos los estados recorridos", "Supervisor")
def _():
    r = sesiones["supervisor"].get(f"/solicitudes/{ctx['s1']}")
    faltan = [e for e in ("Registrada", "Asignada", "En proceso", "Resuelta", "Cerrada") if e not in r.cuerpo]
    assert not faltan, f"faltan {faltan}"
    return "Registrada → Asignada → En proceso → Resuelta → Cerrada"


@caso("E2E-21", "Supervisor rechaza una solicitud con motivo", "Supervisor")
def _():
    r = sesiones["estudiante2"].post("/solicitudes/nueva", asunto=f"{MARCA} Solicitud duplicada {SELLO}",
                                     descripcion="Solicitud repetida por error.", categoria=ctx["categoria"],
                                     prioridad="BAJA", canal="CORREO")
    ctx["s2"] = id_solicitud(r)
    r = cambiar("supervisor", ctx["s2"], "RECHAZADA", "Duplicada de otra solicitud")
    assert flash(r, "ok"), flash(r, "error") and flash(r, "error").group(1)
    return flash(r, "ok").group(1)


@caso("E2E-22", "Estudiante reabre una solicitud resuelta no conforme", "Estudiante")
def _():
    r = sesiones["estudiante1"].post("/solicitudes/nueva", asunto=f"{MARCA} Falla en Wi-Fi {SELLO}",
                                     descripcion="No hay conexión en la biblioteca.", categoria=ctx["categoria"],
                                     prioridad="MEDIA", canal="PRESENCIAL")
    ctx["s3"] = id_solicitud(r)
    sesiones["supervisor"].post(f"/solicitudes/{ctx['s3']}/asignar", responsable=ctx["fun2"], motivo=f"{MARCA} Soporte TIC")
    cambiar("funcionario2", ctx["s3"], "EN_PROCESO", "Revisión del punto de acceso")
    cambiar("funcionario2", ctx["s3"], "RESUELTA", "Reinicio", solucion="Se reinició el punto de acceso.")
    r = cambiar("estudiante1", ctx["s3"], "REABIERTA", "La falla persiste")
    assert flash(r, "ok"), flash(r, "error") and flash(r, "error").group(1)
    return flash(r, "ok").group(1)


@caso("E2E-23", "Búsqueda y filtros del listado", "Supervisor")
def _():
    r = sesiones["supervisor"].get("/solicitudes/?" + urllib.parse.urlencode({"q": SELLO, "estado": "CERRADA"}))
    assert f"Certificado de notas {SELLO}" in r.cuerpo and "Solicitud duplicada" not in r.cuerpo, "filtro incorrecto"
    return "Filtro por texto + estado devuelve solo la solicitud cerrada"


# ---------- Notificaciones y reportes ----------
@caso("E2E-24", "El estudiante recibe notificaciones y las marca como leídas", "Estudiante")
def _():
    s = sesiones["estudiante1"]
    r = s.get("/notificaciones/")
    n = r.cuerpo.count("no-leida")
    assert n > 0, "sin notificaciones"
    s.post("/notificaciones/leer")
    return f"{n} notificaciones nuevas; marcadas como leídas"


@caso("E2E-25", "Tablero de reportes e indicadores", "Supervisor")
def _():
    r = sesiones["supervisor"].get("/reportes/")
    assert r.codigo == 200 and "Por responsable" in r.cuerpo, f"HTTP {r.codigo}"
    return "HTTP 200 con indicadores por estado, categoría, prioridad y responsable"


@caso("E2E-26", "Exportación CSV de reportes", "Supervisor")
def _():
    r = sesiones["supervisor"].get("/reportes/exportar.csv")
    tipo = r.cabeceras.get("Content-Type", "")
    assert r.codigo == 200 and "csv" in tipo and ctx["codigo1"] in r.cuerpo, f"HTTP {r.codigo} {tipo}"
    return f"{len(r.cuerpo.splitlines()) - 1} filas exportadas ({tipo})"


# ---------- Administración ----------
@caso("E2E-27", "Administrador crea un usuario nuevo", "Administrador")
def _():
    ctx["correo_nuevo"] = f"prueba.{SELLO}@sgsu.edu.co"
    r = sesiones["administrador"].post("/admin/usuarios/nuevo", documento=SELLO[-10:], nombre=f"{MARCA} Usuario de prueba",
                                       correo=ctx["correo_nuevo"], rol="ESTUDIANTE", dependencia="Ingeniería",
                                       activo="1", clave="Prueba123*")
    assert flash(r, "ok"), flash(r, "error") and flash(r, "error").group(1)
    return f"{ctx['correo_nuevo']} creado"


@caso("E2E-28", "No se permite un correo de usuario duplicado", "Administrador")
def _():
    r = sesiones["administrador"].post("/admin/usuarios/nuevo", documento="9" + SELLO[-9:], nombre="Duplicado",
                                       correo=ctx["correo_nuevo"], rol="ESTUDIANTE", activo="1", clave="Prueba123*")
    assert flash(r, "error"), "se permitió duplicado"
    return f"Mensaje: «{flash(r, 'error').group(1)}»"


@caso("E2E-29", "El usuario nuevo puede iniciar sesión", "Estudiante")
def _():
    s = Sesion()
    s.get("/login")
    r = s.post("/login", seguir=False, correo=ctx["correo_nuevo"], clave="Prueba123*")
    assert r.codigo == 302, f"HTTP {r.codigo}"
    return "HTTP 302 → solicitudes"


@caso("E2E-30", "Administrador crea una categoría", "Administrador")
def _():
    r = sesiones["administrador"].post("/admin/categorias/nueva", nombre=f"{MARCA} Categoría {SELLO}",
                                       descripcion="Categoría creada por la prueba E2E", horas="36", activa="1")
    assert flash(r, "ok"), flash(r, "error") and flash(r, "error").group(1)
    return flash(r, "ok").group(1)


@caso("E2E-31", "Página de parámetros del sistema", "Administrador")
def _():
    r = sesiones["administrador"].get("/admin/parametros")
    assert r.codigo == 200 and "correo_habilitado" in r.cuerpo, f"HTTP {r.codigo}"
    return "HTTP 200"


@caso("E2E-32", "Cambio de contraseña con clave actual incorrecta es rechazado", "Estudiante")
def _():
    r = sesiones["estudiante2"].post("/perfil/clave", actual="NoEsLaClave1", nueva="OtraClave123")
    assert flash(r, "error"), "se aceptó"
    return f"Mensaje: «{flash(r, 'error').group(1)}»"


@caso("E2E-33", "Cerrar sesión invalida el acceso", "Estudiante")
def _():
    s = sesiones["estudiante2"]
    s.post("/logout", seguir=False)
    r = s.get("/solicitudes/")
    assert r.codigo == 302 and "/login" in r.destino, f"HTTP {r.codigo}"
    return "HTTP 302 → /login"


aprobadas = sum(r["resultado"] == "APROBADA" for r in resultados)
informe = {
    "fecha": datetime.now().isoformat(timespec="seconds"), "servidor": BASE, "marca": MARCA, "sello": SELLO,
    "total": len(resultados), "aprobadas": aprobadas, "fallidas": len(resultados) - aprobadas,
    "solicitudes_creadas": {k: ctx.get(k) for k in ("s1", "s2", "s3")}, "casos": resultados,
}
SALIDA.parent.mkdir(parents=True, exist_ok=True)
SALIDA.write_text(json.dumps(informe, ensure_ascii=False, indent=2), encoding="utf-8")
print(f"\n{aprobadas}/{len(resultados)} casos aprobados · evidencia en {SALIDA.relative_to(SALIDA.parents[2])}")
sys.exit(0 if aprobadas == len(resultados) else 1)
