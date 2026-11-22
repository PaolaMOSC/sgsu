"""Patrón Factory: arma el grafo de servicios y repositorios para una conexión.

Las vistas sólo piden `construir_servicios(con)` y reciben todo listo y conectado
(incluidos los observadores de notificaciones). En las pruebas se usa la misma fábrica
con una base en memoria.
"""
from __future__ import annotations

import sqlite3
from dataclasses import dataclass

from ..repositorios import (CategoriaRepository, HistorialRepository, NotificacionRepository,
                            ObservacionRepository, ParametroRepository, SolicitudRepository, UsuarioRepository)
from .eventos import PublicadorEventos
from .notificaciones import CorreoSimuladoObserver, NotificacionService
from .reportes import ReporteService
from .solicitudes import SolicitudService
from .usuarios import AuthService, CategoriaService, ParametroService, UsuarioService


@dataclass
class Servicios:
    auth: AuthService
    usuarios: UsuarioService
    categorias: CategoriaService
    parametros: ParametroService
    solicitudes: SolicitudService
    notificaciones: NotificacionService
    reportes: ReporteService
    eventos: PublicadorEventos


def construir_servicios(con: sqlite3.Connection, ruta_log_correo: str = "instance/correo_simulado.log") -> Servicios:
    rep_usuarios = UsuarioRepository(con)
    rep_categorias = CategoriaRepository(con)
    parametros = ParametroService(ParametroRepository(con))
    eventos = PublicadorEventos()

    notificaciones = NotificacionService(NotificacionRepository(con), rep_usuarios)
    notificaciones.suscribirse(eventos)
    CorreoSimuladoObserver(notificaciones, rep_usuarios, parametros, ruta_log_correo).suscribirse(eventos)

    solicitudes = SolicitudService(con, SolicitudRepository(con), HistorialRepository(con), ObservacionRepository(con),
                                   rep_categorias, rep_usuarios, parametros, eventos)
    return Servicios(auth=AuthService(rep_usuarios), usuarios=UsuarioService(rep_usuarios),
                     categorias=CategoriaService(rep_categorias), parametros=parametros, solicitudes=solicitudes,
                     notificaciones=notificaciones, reportes=ReporteService(con), eventos=eventos)
