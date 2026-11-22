"""SGSU - Sistema de Gestión de Servicios y Solicitudes Universitarias."""
from __future__ import annotations

import os
from pathlib import Path

from flask import Flask, render_template

from . import db
from .dominio import estados as E


def create_app(config: dict | None = None) -> Flask:
    app = Flask(__name__, instance_relative_config=True)
    Path(app.instance_path).mkdir(parents=True, exist_ok=True)
    app.config.from_mapping(
        SECRET_KEY=os.environ.get("SGSU_SECRET_KEY", "cambiar-en-produccion"),
        DATABASE=os.environ.get("SGSU_DATABASE", str(Path(app.instance_path) / "sgsu.sqlite")),
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        PERMANENT_SESSION_LIFETIME=60 * 60 * 2,  # 2 horas
        CORREO_LOG=str(Path(app.instance_path) / "correo_simulado.log"),
        WTF_CSRF_ENABLED=True,
    )
    if config:
        app.config.update(config)

    db.init_app(app)

    from .web import seguridad
    from .web.admin import bp as admin_bp
    from .web.auth import bp as auth_bp
    from .web.notificaciones import bp as notif_bp
    from .web.reportes import bp as reportes_bp
    from .web.solicitudes import bp as solicitudes_bp

    seguridad.init_app(app)
    for bp in (auth_bp, admin_bp, solicitudes_bp, notif_bp, reportes_bp):
        app.register_blueprint(bp)

    app.jinja_env.filters["estado"] = E.etiqueta
    app.jinja_env.filters["fecha"] = lambda d: d.strftime("%d/%m/%Y %H:%M") if d else "—"

    @app.errorhandler(403)
    def prohibido(_e):
        return render_template("error.html", codigo=403, mensaje="No tiene permiso para acceder a este recurso."), 403

    @app.errorhandler(404)
    def no_encontrado(_e):
        return render_template("error.html", codigo=404, mensaje="El recurso solicitado no existe."), 404

    return app
