from flask import Blueprint, Response, render_template, request

from ..dominio.entidades import NombreRol
from .seguridad import rol_requerido, servicios

bp = Blueprint("reportes", __name__, url_prefix="/reportes")


@bp.route("/")
@rol_requerido(NombreRol.SUPERVISOR, NombreRol.ADMINISTRADOR)
def tablero():
    desde, hasta = request.args.get("desde", ""), request.args.get("hasta", "")
    r = servicios().reportes
    return render_template("reportes/tablero.html", ind=r.indicadores(desde, hasta), por_estado=r.por_estado(desde, hasta),
                           por_categoria=r.por_categoria(desde, hasta), por_prioridad=r.por_prioridad(desde, hasta),
                           por_responsable=r.por_responsable(desde, hasta), desde=desde, hasta=hasta)


@bp.route("/exportar.csv")
@rol_requerido(NombreRol.SUPERVISOR, NombreRol.ADMINISTRADOR)
def exportar():
    csv = servicios().reportes.exportar_csv(request.args.get("desde", ""), request.args.get("hasta", ""))
    return Response("﻿" + csv, mimetype="text/csv",
                    headers={"Content-Disposition": "attachment; filename=solicitudes.csv"})
