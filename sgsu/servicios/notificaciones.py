"""Observadores que reaccionan a los eventos de solicitudes."""
from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Iterable, Optional

from ..dominio import estados as E
from ..dominio.entidades import NombreRol, Notificacion, TipoNotificacion
from ..repositorios import NotificacionRepository, UsuarioRepository
from . import eventos as ev
from .usuarios import ParametroService


class NotificacionService:
    """Genera avisos internos para los usuarios involucrados (excepto quien hizo la acción)."""

    def __init__(self, repo: NotificacionRepository, usuarios: UsuarioRepository):
        self.repo = repo
        self.usuarios = usuarios
        self.enviadas: list[Notificacion] = []  # útil para observadores encadenados y pruebas

    def suscribirse(self, publicador: ev.PublicadorEventos) -> None:
        publicador.suscribir(ev.SOLICITUD_REGISTRADA, self.al_registrar)
        publicador.suscribir(ev.SOLICITUD_ASIGNADA, self.al_asignar)
        publicador.suscribir(ev.ESTADO_CAMBIADO, self.al_cambiar_estado)
        publicador.suscribir(ev.OBSERVACION_AGREGADA, self.al_observar)

    def _notificar(self, destinatarios: Iterable[Optional[int]], evento: ev.Evento, tipo: TipoNotificacion,
                   mensaje: str) -> None:
        vistos = set()
        for uid in destinatarios:
            if uid is None or uid == evento.actor.id or uid in vistos:
                continue
            vistos.add(uid)
            n = Notificacion(id=None, usuario_id=uid, solicitud_id=evento.solicitud.id, tipo=tipo,
                             mensaje=mensaje, fecha=datetime.now())
            self.repo.agregar(n)
            self.enviadas.append(n)

    def _gestores(self) -> list[int]:
        return [u.id for u in self.usuarios.listar(rol=NombreRol.SUPERVISOR.value, solo_activos=True)]

    def al_registrar(self, e: ev.Evento) -> None:
        s = e.solicitud
        self._notificar(self._gestores(), e, TipoNotificacion.REGISTRO,
                        f"Nueva solicitud {s.codigo} ({s.prioridad.value}) pendiente de asignación: {s.asunto}")

    def al_asignar(self, e: ev.Evento) -> None:
        s = e.solicitud
        self._notificar([s.responsable_id], e, TipoNotificacion.ASIGNACION,
                        f"Se le asignó la solicitud {s.codigo}: {s.asunto}")
        self._notificar([s.solicitante_id], e, TipoNotificacion.ASIGNACION,
                        f"Su solicitud {s.codigo} fue asignada a {s.responsable_nombre}.")
        anterior = e.datos.get("responsable_anterior")
        if anterior and anterior != s.responsable_id:
            self._notificar([anterior], e, TipoNotificacion.ASIGNACION,
                            f"La solicitud {s.codigo} fue reasignada a otro funcionario.")

    def al_cambiar_estado(self, e: ev.Evento) -> None:
        s = e.solicitud
        msg = (f"La solicitud {s.codigo} pasó de {E.etiqueta(e.datos.get('anterior'))} "
               f"a {E.etiqueta(s.estado)}: {e.datos.get('motivo', '')}")
        destinatarios = [s.solicitante_id, s.responsable_id]
        if s.estado == E.REABIERTA:
            destinatarios += self._gestores()
        self._notificar(destinatarios, e, TipoNotificacion.CAMBIO_ESTADO, msg)

    def al_observar(self, e: ev.Evento) -> None:
        s = e.solicitud
        self._notificar([s.solicitante_id, s.responsable_id], e, TipoNotificacion.OBSERVACION,
                        f"Nueva observación en {s.codigo} de {e.actor.nombre}.")

    # Consultas
    def de_usuario(self, usuario_id: int):
        return self.repo.de_usuario(usuario_id)

    def no_leidas(self, usuario_id: int) -> int:
        return self.repo.contar_no_leidas(usuario_id)

    def marcar_leidas(self, usuario_id: int, notificacion_id: Optional[int] = None) -> None:
        self.repo.marcar_leidas(usuario_id, notificacion_id)


class CorreoSimuladoObserver:
    """Observador opcional de correo. En este alcance el envío se simula escribiendo en un log
    (parámetro correo_habilitado = 1). Para producción se reemplaza por smtplib/SendGrid."""

    def __init__(self, notificaciones: NotificacionService, usuarios: UsuarioRepository,
                 parametros: ParametroService, ruta_log: str):
        self.notificaciones = notificaciones
        self.usuarios = usuarios
        self.parametros = parametros
        self.ruta_log = Path(ruta_log)
        self._procesadas = 0

    def suscribirse(self, publicador: ev.PublicadorEventos) -> None:
        for nombre in (ev.SOLICITUD_REGISTRADA, ev.SOLICITUD_ASIGNADA, ev.ESTADO_CAMBIADO, ev.OBSERVACION_AGREGADA):
            publicador.suscribir(nombre, self.enviar_pendientes)

    def enviar_pendientes(self, _e: ev.Evento) -> None:
        nuevas = self.notificaciones.enviadas[self._procesadas:]
        self._procesadas = len(self.notificaciones.enviadas)
        if self.parametros.obtener("correo_habilitado", "0") != "1":
            return
        self.ruta_log.parent.mkdir(parents=True, exist_ok=True)
        with self.ruta_log.open("a", encoding="utf-8") as log:
            for n in nuevas:
                u = self.usuarios.por_id(n.usuario_id)
                if u:
                    log.write(f"[{datetime.now().isoformat(timespec='seconds')}] PARA: {u.correo} | {n.mensaje}\n")
