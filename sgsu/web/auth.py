from flask import Blueprint, flash, g, redirect, render_template, request, session, url_for

from ..dominio.entidades import NombreRol
from ..servicios import ErrorNegocio
from .seguridad import login_requerido, servicios

bp = Blueprint("auth", __name__)


def inicio_por_rol(u) -> str:
    if u.rol == NombreRol.ADMINISTRADOR:
        return url_for("admin.usuarios")
    if u.rol == NombreRol.SUPERVISOR:
        return url_for("reportes.tablero")
    return url_for("solicitudes.listar")


@bp.route("/")
def index():
    if g.usuario:
        return redirect(inicio_por_rol(g.usuario))
    return redirect(url_for("auth.login"))


@bp.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        try:
            u = servicios().auth.autenticar(request.form.get("correo", ""), request.form.get("clave", ""))
        except ErrorNegocio as e:
            flash(str(e), "error")
            return render_template("auth/login.html", correo=request.form.get("correo", "")), 401
        session.clear()
        session["usuario_id"] = u.id
        session.permanent = True
        destino = request.args.get("next", "")
        if not destino.startswith("/") or destino.startswith("//"):
            destino = inicio_por_rol(u)
        return redirect(destino)
    return render_template("auth/login.html")


@bp.route("/logout", methods=["POST"])
def logout():
    session.clear()
    flash("Sesión cerrada.", "ok")
    return redirect(url_for("auth.login"))


@bp.route("/perfil/clave", methods=["GET", "POST"])
@login_requerido
def cambiar_clave():
    if request.method == "POST":
        try:
            servicios().auth.cambiar_password(g.usuario, request.form.get("actual", ""), request.form.get("nueva", ""))
            flash("Contraseña actualizada.", "ok")
            return redirect(url_for("auth.index"))
        except ErrorNegocio as e:
            flash(str(e), "error")
    return render_template("auth/clave.html")
