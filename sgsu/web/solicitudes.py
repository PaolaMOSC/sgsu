"""Registro, consulta, asignación, atención y seguimiento de solicitudes."""
from flask import Blueprint, abort, flash, g, redirect, render_template, request, url_for

from ..dominio import estados as E
from ..dominio.entidades import NombreRol
from ..servicios import AccesoDenegado, ErrorNegocio
from .seguridad import login_requerido, rol_requerido, servicios

bp = Blueprint("solicitudes", __name__, url_prefix="/solicitudes")


@bp.route("/")
@login_requerido
def listar():
    a = request.args
    filtros = {"estado": a.get("estado", ""), "prioridad": a.get("prioridad", ""), "texto": a.get("q", ""),
               "desde": a.get("desde", ""), "hasta": a.get("hasta", "")}
    if a.get("categoria", "").isdigit():
        filtros["categoria_id"] = int(a["categoria"])
    if g.usuario.rol == NombreRol.FUNCIONARIO and a.get("vista") == "mias":
        filtros["solicitante_id"] = g.usuario.id
    srv = servicios()
    return render_template("solicitudes/listar.html", solicitudes=srv.solicitudes.listar_para(g.usuario, **filtros),
                           categorias=srv.categorias.listar(), estados=E.TODOS_LOS_ESTADOS, f=a)


@bp.route("/nueva", methods=["GET", "POST"])
@rol_requerido(*E.ROLES_CREAN_SOLICITUD)
def nueva():
    srv = servicios()
    if request.method == "POST":
        f = request.form
        try:
            s = srv.solicitudes.registrar(g.usuario, f.get("categoria"), f.get("asunto"), f.get("descripcion"),
                                          f.get("prioridad"), f.get("canal", "WEB"))
            flash(f"Solicitud {s.codigo} registrada correctamente.", "ok")
            return redirect(url_for("solicitudes.detalle", id_=s.id))
        except ErrorNegocio as e:
            flash(str(e), "error")
    return render_template("solicitudes/nueva.html", categorias=srv.categorias.listar(solo_activas=True),
                           datos=request.form)


@bp.route("/<int:id_>")
@login_requerido
def detalle(id_):
    srv = servicios()
    try:
        s = srv.solicitudes.obtener_para(id_, g.usuario)
    except AccesoDenegado:
        abort(403)
    except ErrorNegocio:
        abort(404)
    acciones = srv.solicitudes.acciones_disponibles(g.usuario, s)
    return render_template(
        "solicitudes/detalle.html", s=s, acciones=[a for a in acciones if a != E.ASIGNADA],
        puede_asignar=E.ASIGNADA in acciones, funcionarios=srv.usuarios.funcionarios_activos(),
        puede_observar=srv.solicitudes.admite_observaciones(g.usuario, s), vencida=s.esta_vencida())


def _ejecutar(id_, accion):
    try:
        accion()
    except AccesoDenegado:
        abort(403)
    except (ErrorNegocio, E.TransicionInvalida) as e:
        flash(str(e), "error")
    return redirect(url_for("solicitudes.detalle", id_=id_))


@bp.route("/<int:id_>/asignar", methods=["POST"])
@rol_requerido(NombreRol.ADMINISTRADOR, NombreRol.SUPERVISOR)
def asignar(id_):
    f = request.form

    def accion():
        s = servicios().solicitudes.asignar(id_, f.get("responsable"), g.usuario, f.get("motivo"))
        flash(f"Solicitud asignada a {s.responsable_nombre}.", "ok")
    return _ejecutar(id_, accion)


@bp.route("/<int:id_>/estado", methods=["POST"])
@login_requerido
def cambiar_estado(id_):
    f = request.form

    def accion():
        s = servicios().solicitudes.cambiar_estado(id_, f.get("destino", ""), g.usuario, f.get("motivo"),
                                                   solucion=f.get("solucion"))
        flash(f"Estado actualizado a {E.etiqueta(s.estado)}.", "ok")
    return _ejecutar(id_, accion)


@bp.route("/<int:id_>/observacion", methods=["POST"])
@login_requerido
def observar(id_):
    def accion():
        servicios().solicitudes.agregar_observacion(id_, g.usuario, request.form.get("texto"))
        flash("Observación registrada.", "ok")
    return _ejecutar(id_, accion)
