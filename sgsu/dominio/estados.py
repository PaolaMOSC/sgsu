"""Ciclo de vida de una solicitud (patrón State).

Cada estado es una clase que conoce sus transiciones válidas y quién puede ejecutarlas.
El servicio de solicitudes delega en el estado actual la decisión de si un cambio es
válido; así las reglas de negocio quedan en un solo lugar y añadir un estado nuevo no
obliga a modificar condicionales repartidos por el código.

    REGISTRADA → ASIGNADA → EN_PROCESO → RESUELTA → CERRADA
    REGISTRADA / ASIGNADA → RECHAZADA
    RESUELTA → REABIERTA (solicitante inconforme o gestor)
    CERRADA → REABIERTA (solo gestor: reapertura autorizada)
    REABIERTA → ASIGNADA (gestor) | EN_PROCESO (responsable)
    ASIGNADA / EN_PROCESO → ASIGNADA (reasignación por gestor)
"""
from __future__ import annotations

from typing import Callable, Optional

from .entidades import NombreRol, Solicitud, Usuario

REGISTRADA = "REGISTRADA"
ASIGNADA = "ASIGNADA"
EN_PROCESO = "EN_PROCESO"
RESUELTA = "RESUELTA"
CERRADA = "CERRADA"
RECHAZADA = "RECHAZADA"
REABIERTA = "REABIERTA"

TODOS_LOS_ESTADOS = [REGISTRADA, ASIGNADA, EN_PROCESO, RESUELTA, CERRADA, RECHAZADA, REABIERTA]

ETIQUETAS = {
    REGISTRADA: "Registrada",
    ASIGNADA: "Asignada",
    EN_PROCESO: "En proceso",
    RESUELTA: "Resuelta",
    CERRADA: "Cerrada",
    RECHAZADA: "Rechazada",
    REABIERTA: "Reabierta",
}


class TransicionInvalida(Exception):
    """Se lanza cuando un cambio de estado viola el ciclo de vida o los permisos."""


Autorizacion = Callable[[Usuario, Solicitud], bool]


def _gestor(u: Usuario, s: Solicitud) -> bool:
    return u.es_gestor


def _responsable(u: Usuario, s: Solicitud) -> bool:
    return s.asignada_a(u)


def _solicitante_o_gestor(u: Usuario, s: Solicitud) -> bool:
    return s.pertenece_a(u) or u.es_gestor


class EstadoSolicitud:
    """Estado abstracto. Las subclases definen `nombre` y `transiciones`."""

    nombre: str = ""
    transiciones: dict[str, Autorizacion] = {}
    editable: bool = True  # ¿admite observaciones?

    def destinos_posibles(self) -> list[str]:
        return list(self.transiciones.keys())

    def destinos_para(self, usuario: Usuario, solicitud: Solicitud) -> list[str]:
        return [d for d, permitido in self.transiciones.items() if permitido(usuario, solicitud)]

    def validar(self, destino: str, usuario: Usuario, solicitud: Solicitud) -> None:
        if destino not in self.transiciones:
            raise TransicionInvalida(
                f"No se puede pasar de {ETIQUETAS[self.nombre]} a {ETIQUETAS.get(destino, destino)}."
            )
        if not self.transiciones[destino](usuario, solicitud):
            raise TransicionInvalida(
                f"El usuario no está autorizado para pasar la solicitud a {ETIQUETAS[destino]}."
            )


class Registrada(EstadoSolicitud):
    nombre = REGISTRADA
    transiciones = {ASIGNADA: _gestor, RECHAZADA: _gestor}


class Asignada(EstadoSolicitud):
    nombre = ASIGNADA
    transiciones = {EN_PROCESO: _responsable, ASIGNADA: _gestor, RECHAZADA: _gestor}


class EnProceso(EstadoSolicitud):
    nombre = EN_PROCESO
    transiciones = {RESUELTA: _responsable, ASIGNADA: _gestor}


class Resuelta(EstadoSolicitud):
    nombre = RESUELTA
    transiciones = {CERRADA: _solicitante_o_gestor, REABIERTA: _solicitante_o_gestor}


class Cerrada(EstadoSolicitud):
    nombre = CERRADA
    transiciones = {REABIERTA: _gestor}
    editable = False


class Rechazada(EstadoSolicitud):
    nombre = RECHAZADA
    transiciones = {}
    editable = False


class Reabierta(EstadoSolicitud):
    nombre = REABIERTA
    transiciones = {ASIGNADA: _gestor, EN_PROCESO: _responsable}


_ESTADOS: dict[str, EstadoSolicitud] = {
    cls.nombre: cls() for cls in (Registrada, Asignada, EnProceso, Resuelta, Cerrada, Rechazada, Reabierta)
}


def estado_de(nombre: str) -> EstadoSolicitud:
    try:
        return _ESTADOS[nombre]
    except KeyError as exc:
        raise TransicionInvalida(f"Estado desconocido: {nombre}") from exc


def requiere_responsable(destino: str) -> bool:
    return destino == ASIGNADA


def requiere_solucion(destino: str) -> bool:
    return destino == RESUELTA


def etiqueta(nombre: Optional[str]) -> str:
    return ETIQUETAS.get(nombre or "", nombre or "—")


# Usado por la vista para mostrar al estudiante sólo lo que le corresponde.
ROLES_CREAN_SOLICITUD = (NombreRol.ESTUDIANTE, NombreRol.FUNCIONARIO)
