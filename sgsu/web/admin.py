"""Módulos de gestión de usuarios, categorías y parámetros (Administrador)."""
from flask import Blueprint, abort, flash, redirect, render_template, request, url_for

from ..dominio.entidades import NombreRol
from ..servicios import ErrorNegocio
from .seguridad import rol_requerido, servicios

bp = Blueprint("admin", __name__, url_prefix="/admin")
ADMIN = NombreRol.ADMINISTRADOR


@bp.route("/usuarios")
@rol_requerido(ADMIN)
def usuarios():
    rol, texto = request.args.get("rol", ""), request.args.get("q", "")
    return render_template("admin/usuarios.html", usuarios=servicios().usuarios.listar(rol or None, texto),
                           roles=servicios().usuarios.roles(), rol=rol, q=texto)


@bp.route("/usuarios/nuevo", methods=["GET", "POST"])
@bp.route("/usuarios/<int:id_>", methods=["GET", "POST"])
@rol_requerido(ADMIN)
def usuario_form(id_=None):
    srv = servicios().usuarios
    u = srv.obtener(id_) if id_ else None
    if id_ and u is None:
        abort(404)
    if request.method == "POST":
        f = request.form
        try:
            srv.guardar(id_=id_, documento=f.get("documento"), nombre=f.get("nombre"), correo=f.get("correo"),
                        rol=f.get("rol"), dependencia=f.get("dependencia", ""), activo=f.get("activo") == "1",
                        clave=f.get("clave", ""))
            flash("Usuario guardado.", "ok")
            return redirect(url_for("admin.usuarios"))
        except ErrorNegocio as e:
            flash(str(e), "error")
    return render_template("admin/usuario_form.html", u=u, roles=srv.roles(), datos=request.form)


@bp.route("/categorias")
@rol_requerido(ADMIN)
def categorias():
    return render_template("admin/categorias.html", categorias=servicios().categorias.listar())


@bp.route("/categorias/nueva", methods=["GET", "POST"])
@bp.route("/categorias/<int:id_>", methods=["GET", "POST"])
@rol_requerido(ADMIN)
def categoria_form(id_=None):
    srv = servicios().categorias
    c = srv.obtener(id_) if id_ else None
    if id_ and c is None:
        abort(404)
    if request.method == "POST":
        f = request.form
        try:
            srv.guardar(id_=id_, nombre=f.get("nombre"), descripcion=f.get("descripcion"),
                        horas=f.get("horas"), activa=f.get("activa") == "1")
            flash("Categoría guardada.", "ok")
            return redirect(url_for("admin.categorias"))
        except ErrorNegocio as e:
            flash(str(e), "error")
    return render_template("admin/categoria_form.html", c=c, datos=request.form)


@bp.route("/parametros", methods=["GET", "POST"])
@rol_requerido(ADMIN)
def parametros():
    srv = servicios().parametros
    if request.method == "POST":
        try:
            srv.actualizar(request.form.get("clave", ""), request.form.get("valor", ""))
            flash("Parámetro actualizado.", "ok")
        except ErrorNegocio as e:
            flash(str(e), "error")
        return redirect(url_for("admin.parametros"))
    return render_template("admin/parametros.html", parametros=srv.listar())
