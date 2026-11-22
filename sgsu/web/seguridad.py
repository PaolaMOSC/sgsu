"""Autenticación por sesión, control de acceso por rol (patrón Decorator) y protección CSRF."""
from __future__ import annotations

import secrets
from functools import wraps

from flask import abort, current_app, flash, g, redirect, request, session, url_for

from ..db import get_db
from ..dominio.entidades import NombreRol
from ..servicios.fabrica import construir_servicios


def servicios():
    if "servicios" not in g:
        g.servicios = construir_servicios(get_db(), current_app.config["CORREO_LOG"])
    return g.servicios


def login_requerido(vista):
    @wraps(vista)
    def envoltura(*args, **kwargs):
        if g.get("usuario") is None:
            flash("Debe iniciar sesión.", "aviso")
            return redirect(url_for("auth.login", next=request.path))
        return vista(*args, **kwargs)
    return envoltura


def rol_requerido(*roles: NombreRol):
    """Decorador: permite el acceso sólo a los roles indicados (RF01)."""
    def decorador(vista):
        @wraps(vista)
        @login_requerido
        def envoltura(*args, **kwargs):
            if g.usuario.rol not in roles:
                abort(403)
            return vista(*args, **kwargs)
        return envoltura
    return decorador


def csrf_token() -> str:
    if "_csrf" not in session:
        session["_csrf"] = secrets.token_urlsafe(32)
    return session["_csrf"]


def init_app(app):
    @app.before_request
    def cargar_usuario():
        uid = session.get("usuario_id")
        g.usuario = None
        if uid is not None:
            u = servicios().usuarios.obtener(uid)
            if u and u.activo:
                g.usuario = u
            else:
                session.clear()

    @app.before_request
    def verificar_csrf():
        if request.method == "POST" and app.config.get("WTF_CSRF_ENABLED", True):
            enviado = request.form.get("_csrf", "")
            if not enviado or not secrets.compare_digest(enviado, session.get("_csrf", "")):
                abort(400, "Token CSRF inválido")

    @app.context_processor
    def inyectar():
        u = g.get("usuario")
        return {
            "usuario": u,
            "csrf_token": csrf_token,
            "Rol": NombreRol,
            "no_leidas": servicios().notificaciones.no_leidas(u.id) if u else 0,
        }

    @app.after_request
    def cabeceras(resp):
        resp.headers.setdefault("X-Content-Type-Options", "nosniff")
        resp.headers.setdefault("X-Frame-Options", "DENY")
        resp.headers.setdefault("Referrer-Policy", "same-origin")
        return resp
