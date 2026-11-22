from flask import Blueprint, g, redirect, render_template, request, url_for

from .seguridad import login_requerido, servicios

bp = Blueprint("notificaciones", __name__, url_prefix="/notificaciones")


@bp.route("/")
@login_requerido
def listar():
    return render_template("notificaciones/listar.html", notificaciones=servicios().notificaciones.de_usuario(g.usuario.id))


@bp.route("/leer", methods=["POST"])
@login_requerido
def leer():
    nid = request.form.get("id")
    servicios().notificaciones.marcar_leidas(g.usuario.id, int(nid) if nid and nid.isdigit() else None)
    destino = request.form.get("ir", "")
    return redirect(destino if destino.startswith("/") and not destino.startswith("//") else url_for("notificaciones.listar"))
