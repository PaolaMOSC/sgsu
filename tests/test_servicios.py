"""Pruebas de integración de servicios + repositorios sobre SQLite (reglas de negocio)."""
from datetime import datetime, timedelta

import pytest

from sgsu.dominio import estados as E
from sgsu.dominio.entidades import TipoNotificacion
from sgsu.servicios import AccesoDenegado, ErrorNegocio


def nueva(srv, est, prioridad="MEDIA", categoria=1, **kw):
    return srv.solicitudes.registrar(est, categoria, "Certificado de estudio", "Necesito un certificado de estudio.",
                                     prioridad, **kw)


# ----------------------------------------------------------------- Autenticación (RF01)
def test_login_correcto(srv):
    assert srv.auth.autenticar("ADMIN@universidad.edu.co", "Admin123*").rol.value == "ADMINISTRADOR"


@pytest.mark.parametrize("correo,clave", [("admin@universidad.edu.co", "mala"), ("nadie@u.co", "Admin123*"), ("", "")])
def test_login_incorrecto_mensaje_generico(srv, correo, clave):
    with pytest.raises(ErrorNegocio, match="Correo o contraseña incorrectos"):
        srv.auth.autenticar(correo, clave)


def test_usuario_inactivo_no_ingresa(srv, usuarios):
    e = usuarios["estudiante2"]
    srv.usuarios.guardar(id_=e.id, documento=e.documento, nombre=e.nombre, correo=e.correo, rol="ESTUDIANTE", activo=False)
    with pytest.raises(ErrorNegocio, match="inactivo"):
        srv.auth.autenticar(e.correo, "Clave123*")


def test_password_se_guarda_con_hash(srv, usuarios):
    h = usuarios["admin"].password_hash
    assert "Admin123*" not in h and (h.startswith("scrypt:") or h.startswith("pbkdf2:"))


def test_cambiar_password(srv, usuarios):
    u = usuarios["estudiante"]
    with pytest.raises(ErrorNegocio):
        srv.auth.cambiar_password(u, "Clave123*", "corta")
    srv.auth.cambiar_password(u, "Clave123*", "NuevaClave9")
    assert srv.auth.autenticar(u.correo, "NuevaClave9").id == u.id


# ----------------------------------------------------------------- Usuarios y categorías (RF02, RF03)
def test_crear_usuario_y_rol(srv):
    u = srv.usuarios.guardar(id_=None, documento="1234567", nombre="Nuevo Funcionario", correo="nuevo@u.edu.co",
                             rol="FUNCIONARIO", clave="Segura123")
    assert u.id and srv.usuarios.obtener(u.id).rol.value == "FUNCIONARIO"
    srv.usuarios.guardar(id_=u.id, documento="1234567", nombre="Nuevo Supervisor", correo="nuevo@u.edu.co",
                         rol="SUPERVISOR")
    assert srv.usuarios.obtener(u.id).rol.value == "SUPERVISOR"


@pytest.mark.parametrize("datos,mensaje", [
    (dict(documento="12ab", nombre="Ana", correo="a@u.co", rol="ESTUDIANTE", clave="Segura123"), "documento"),
    (dict(documento="123456", nombre="Ana", correo="no-es-correo", rol="ESTUDIANTE", clave="Segura123"), "correo"),
    (dict(documento="123456", nombre="Ana", correo="a@u.co", rol="ROOT", clave="Segura123"), "Rol"),
    (dict(documento="123456", nombre="Ana", correo="a@u.co", rol="ESTUDIANTE", clave=""), "obligatoria"),
    (dict(documento="123456", nombre="Ana", correo="a@u.co", rol="ESTUDIANTE", clave="sinnumeros"), "mayúsculas"),
    (dict(documento="1000000001", nombre="Ana", correo="a@u.co", rol="ESTUDIANTE", clave="Segura123"), "Ya existe"),
])
def test_validaciones_usuario(srv, datos, mensaje):
    with pytest.raises(ErrorNegocio, match=mensaje):
        srv.usuarios.guardar(id_=None, **datos)


def test_categorias(srv):
    c = srv.categorias.guardar(id_=None, nombre="Laboratorios", descripcion="Préstamo de laboratorios", horas="36")
    assert srv.categorias.obtener(c.id).tiempo_respuesta_horas == 36
    with pytest.raises(ErrorNegocio, match="Ya existe"):
        srv.categorias.guardar(id_=None, nombre="laboratorios", descripcion="x", horas=5)
    with pytest.raises(ErrorNegocio, match="entero positivo"):
        srv.categorias.guardar(id_=None, nombre="Otra", descripcion="x", horas="abc")
    srv.categorias.guardar(id_=c.id, nombre="Laboratorios", descripcion="x", horas=36, activa=False)
    assert c.id not in [x.id for x in srv.categorias.listar(solo_activas=True)]


def test_parametros(srv):
    srv.parametros.actualizar("factor_prioridad_ALTA", "0.25")
    assert srv.parametros.factor_prioridad("ALTA") == 0.25
    for clave, valor in [("factor_prioridad_ALTA", "-1"), ("correo_habilitado", "si"), ("institucion", "")]:
        with pytest.raises(ErrorNegocio):
            srv.parametros.actualizar(clave, valor)


# ----------------------------------------------------------------- Registro (RF04)
def test_registro_estado_inicial_codigo_y_plazo(srv, usuarios):
    momento = datetime(2026, 11, 20, 10, 0)
    s = nueva(srv, usuarios["estudiante"], prioridad="ALTA", ahora=momento)
    assert s.estado == E.REGISTRADA
    assert s.codigo.startswith("SOL-2026-")
    # Certificados = 48 h, prioridad ALTA factor 0.5 → 24 h
    assert s.fecha_limite == momento + timedelta(hours=24)
    h = srv.solicitudes.historial.de_solicitud(s.id)
    assert len(h) == 1 and h[0].estado_anterior is None and h[0].estado_nuevo == E.REGISTRADA


def test_codigos_consecutivos(srv, usuarios):
    a, b = nueva(srv, usuarios["estudiante"]), nueva(srv, usuarios["estudiante"])
    assert int(b.codigo[-4:]) == int(a.codigo[-4:]) + 1


@pytest.mark.parametrize("cambios,mensaje", [
    ({"categoria": 999}, "categoría válida"), ({"categoria": None}, "categoría válida"),
    ({"asunto": "abc"}, "asunto"), ({"descripcion": "corta"}, "descripción"),
    ({"prioridad": "URGENTE"}, "Prioridad"), ({"canal": "FAX"}, "Canal"),
])
def test_registro_valida_datos_obligatorios(srv, usuarios, cambios, mensaje):
    datos = {"categoria": 1, "asunto": "Asunto válido", "descripcion": "Descripción suficientemente larga",
             "prioridad": "MEDIA", "canal": "WEB"} | cambios
    with pytest.raises(ErrorNegocio, match=mensaje):
        srv.solicitudes.registrar(usuarios["estudiante"], datos["categoria"], datos["asunto"], datos["descripcion"],
                                  datos["prioridad"], datos["canal"])


def test_registro_requiere_usuario_autenticado_y_rol(srv, usuarios):
    with pytest.raises(AccesoDenegado):
        srv.solicitudes.registrar(None, 1, "Asunto válido", "Descripción larga ok", "MEDIA")
    with pytest.raises(AccesoDenegado):
        nueva(srv, usuarios["supervisor"])


def test_registro_categoria_inactiva(srv, usuarios):
    c = srv.categorias.obtener(5)
    srv.categorias.guardar(id_=5, nombre=c.nombre, descripcion=c.descripcion, horas=c.tiempo_respuesta_horas, activa=False)
    with pytest.raises(ErrorNegocio):
        nueva(srv, usuarios["estudiante"], categoria=5)


# ----------------------------------------------------------------- Ciclo de vida completo (RF06-RF09)
def test_ciclo_completo_con_historial(srv, usuarios):
    est, sup, fun = usuarios["estudiante"], usuarios["supervisor"], usuarios["funcionario"]
    s = nueva(srv, est)
    srv.solicitudes.asignar(s.id, fun.id, sup, "Corresponde a Registro Académico")
    srv.solicitudes.cambiar_estado(s.id, E.EN_PROCESO, fun, "Inicio de atención")
    srv.solicitudes.agregar_observacion(s.id, fun, "Documento en elaboración")
    srv.solicitudes.cambiar_estado(s.id, E.RESUELTA, fun, "Listo", solucion="Certificado enviado al correo")
    srv.solicitudes.cambiar_estado(s.id, E.CERRADA, est, "Recibido, gracias")
    final = srv.solicitudes.obtener_para(s.id, est)
    assert final.estado == E.CERRADA and final.fecha_resolucion and final.fecha_cierre
    assert [h.estado_nuevo for h in final.historial] == [E.REGISTRADA, E.ASIGNADA, E.EN_PROCESO, E.RESUELTA, E.CERRADA]
    assert all(h.usuario_id and h.fecha and h.motivo for h in final.historial)
    assert final.observaciones[0].texto == "Documento en elaboración"


def test_solo_gestor_asigna(srv, usuarios):
    s = nueva(srv, usuarios["estudiante"])
    with pytest.raises(E.TransicionInvalida):
        srv.solicitudes.asignar(s.id, usuarios["funcionario"].id, usuarios["funcionario"], "Me la asigno yo")


def test_responsable_debe_ser_funcionario_activo(srv, usuarios):
    s = nueva(srv, usuarios["estudiante"])
    with pytest.raises(ErrorNegocio, match="funcionario activo"):
        srv.solicitudes.asignar(s.id, usuarios["estudiante2"].id, usuarios["supervisor"], "Asignación errada")
    with pytest.raises(ErrorNegocio, match="funcionario activo"):
        srv.solicitudes.asignar(s.id, "x", usuarios["supervisor"], "Asignación errada")


def test_reasignacion(srv, usuarios):
    sup, f1, f2 = usuarios["supervisor"], usuarios["funcionario"], usuarios["funcionaria2"]
    s = nueva(srv, usuarios["estudiante"])
    srv.solicitudes.asignar(s.id, f1.id, sup, "Primera asignación")
    with pytest.raises(ErrorNegocio, match="ya está asignada"):
        srv.solicitudes.asignar(s.id, f1.id, sup, "Otra vez lo mismo")
    srv.solicitudes.cambiar_estado(s.id, E.EN_PROCESO, f1, "Empiezo")
    r = srv.solicitudes.asignar(s.id, f2.id, sup, "Cambio por carga de trabajo")
    assert r.estado == E.ASIGNADA and r.responsable_id == f2.id
    with pytest.raises(E.TransicionInvalida):  # el anterior responsable ya no puede atenderla
        srv.solicitudes.cambiar_estado(s.id, E.EN_PROCESO, f1, "Sigo yo")


def test_resolver_exige_solucion(srv, usuarios):
    s = srv.solicitudes.listar_para(usuarios["supervisor"], estado=E.EN_PROCESO)[0]
    fun = srv.usuarios.obtener(s.responsable_id)
    with pytest.raises(ErrorNegocio, match="solución"):
        srv.solicitudes.cambiar_estado(s.id, E.RESUELTA, fun, "Resuelto", solucion="  ")


def test_cambio_estado_exige_motivo(srv, usuarios):
    s = srv.solicitudes.listar_para(usuarios["supervisor"], estado=E.ASIGNADA)[0]
    fun = srv.usuarios.obtener(s.responsable_id)
    with pytest.raises(ErrorNegocio, match="motivo"):
        srv.solicitudes.cambiar_estado(s.id, E.EN_PROCESO, fun, "")


def test_asignar_por_cambiar_estado_no_permitido(srv, usuarios):
    with pytest.raises(ErrorNegocio, match="Asignar responsable"):
        srv.solicitudes.cambiar_estado(1, E.ASIGNADA, usuarios["supervisor"], "Asignar")


def test_cerrada_no_se_modifica_salvo_reapertura(srv, usuarios):
    est, sup = usuarios["estudiante"], usuarios["supervisor"]
    s = srv.solicitudes.listar_para(sup, estado=E.CERRADA)[0]
    with pytest.raises(ErrorNegocio, match="no puede modificarse"):
        srv.solicitudes.agregar_observacion(s.id, sup, "Intento de modificar")
    with pytest.raises(E.TransicionInvalida):
        srv.solicitudes.cambiar_estado(s.id, E.REABIERTA, est, "Quiero reabrir")
    r = srv.solicitudes.cambiar_estado(s.id, E.REABIERTA, sup, "Reapertura autorizada por error en certificado")
    assert r.estado == E.REABIERTA and r.fecha_cierre is None
    srv.solicitudes.agregar_observacion(s.id, sup, "Ahora sí se puede comentar")


def test_rechazada_es_terminal(srv, usuarios):
    s = srv.solicitudes.listar_para(usuarios["supervisor"], estado=E.RECHAZADA)[0]
    with pytest.raises(E.TransicionInvalida):
        srv.solicitudes.asignar(s.id, usuarios["funcionario"].id, usuarios["admin"], "Reasignar rechazada")


def test_solicitud_inexistente(srv, usuarios):
    with pytest.raises(ErrorNegocio, match="no existe"):
        srv.solicitudes.obtener_para(9999, usuarios["admin"])


# ----------------------------------------------------------------- Privacidad (RF05/RF06)
def test_estudiante_solo_ve_sus_solicitudes(srv, usuarios):
    est, est2 = usuarios["estudiante"], usuarios["estudiante2"]
    propias = srv.solicitudes.listar_para(est)
    assert propias and all(s.solicitante_id == est.id for s in propias)
    ajena = srv.solicitudes.listar_para(est2)[0]
    with pytest.raises(AccesoDenegado):
        srv.solicitudes.obtener_para(ajena.id, est)
    with pytest.raises(AccesoDenegado):
        srv.solicitudes.agregar_observacion(ajena.id, est, "Comentario en solicitud ajena")


def test_funcionario_ve_asignadas(srv, usuarios):
    fun = usuarios["funcionario"]
    asignadas = srv.solicitudes.listar_para(fun)
    assert asignadas and all(s.responsable_id == fun.id for s in asignadas)


def test_filtros_de_busqueda(srv, usuarios):
    sup = usuarios["supervisor"]
    assert all(s.prioridad.value == "ALTA" for s in srv.solicitudes.listar_para(sup, prioridad="ALTA"))
    assert len(srv.solicitudes.listar_para(sup, texto="Wi-Fi")) == 1
    assert srv.solicitudes.listar_para(sup, desde="2100-01-01") == []
    assert all(s.categoria_id == 1 for s in srv.solicitudes.listar_para(sup, categoria_id=1))


# ----------------------------------------------------------------- Notificaciones (RF10)
def test_notificaciones_por_evento(srv, usuarios):
    est, sup, fun = usuarios["estudiante"], usuarios["supervisor"], usuarios["funcionario"]
    antes = {k: srv.notificaciones.no_leidas(u.id) for k, u in (("sup", sup), ("fun", fun), ("est", est))}
    s = nueva(srv, est)
    assert srv.notificaciones.no_leidas(sup.id) == antes["sup"] + 1  # aviso de nueva solicitud
    srv.solicitudes.asignar(s.id, fun.id, sup, "Asignación de prueba")
    assert srv.notificaciones.no_leidas(fun.id) == antes["fun"] + 1
    assert srv.notificaciones.no_leidas(est.id) == antes["est"] + 1
    srv.solicitudes.cambiar_estado(s.id, E.EN_PROCESO, fun, "Inicio")
    ultimas = srv.notificaciones.de_usuario(est.id)
    assert ultimas[0].tipo == TipoNotificacion.CAMBIO_ESTADO and s.codigo in ultimas[0].mensaje
    # quien ejecuta la acción no se notifica a sí mismo
    assert srv.notificaciones.no_leidas(fun.id) == antes["fun"] + 1
    srv.notificaciones.marcar_leidas(est.id)
    assert srv.notificaciones.no_leidas(est.id) == 0


def test_notificacion_marcar_una(srv, usuarios):
    sup = usuarios["supervisor"]
    n = srv.notificaciones.de_usuario(sup.id)
    total = srv.notificaciones.no_leidas(sup.id)
    srv.notificaciones.marcar_leidas(sup.id, n[0].id)
    assert srv.notificaciones.no_leidas(sup.id) == total - 1


def test_correo_simulado(srv, usuarios, tmp_path):
    srv.parametros.actualizar("correo_habilitado", "1")
    nueva(srv, usuarios["estudiante"])
    log = (tmp_path / "correo.log").read_text(encoding="utf-8")
    assert "supervisor@universidad.edu.co" in log


def test_observer_suscriptores(srv):
    assert srv.eventos.suscriptores() == 8
    assert srv.eventos.suscriptores("estado_cambiado") == 2


# ----------------------------------------------------------------- Reportes (RF11)
def test_reportes(srv):
    ind = srv.reportes.indicadores()
    assert ind["total"] == 7 and ind["resueltas"] == 2 and ind["abiertas"] == 4
    assert 0 <= ind["cumplimiento"] <= 100
    por_estado = {r["clave"]: r["total"] for r in srv.reportes.por_estado()}
    assert por_estado["Registrada"] == 2 and por_estado["Rechazada"] == 1 and sum(por_estado.values()) == 7
    assert sum(r["total"] for r in srv.reportes.por_categoria()) == 7
    assert {r["clave"] for r in srv.reportes.por_prioridad()} == {"ALTA", "MEDIA", "BAJA"}
    assert any(r["clave"] == "Sin asignar" for r in srv.reportes.por_responsable())
    assert srv.reportes.indicadores(desde="2100-01-01")["total"] == 0


def test_exportar_csv(srv):
    csv = srv.reportes.exportar_csv()
    lineas = csv.strip().splitlines()
    assert lineas[0].startswith("Código") and len(lineas) == 8
