"""Patrón Observer: publicador de eventos de dominio.

El servicio de solicitudes publica eventos (registro, asignación, cambio de estado,
observación) sin saber quién los escucha. Los suscriptores —notificaciones internas y,
opcionalmente, correo— reaccionan a ellos. Agregar un canal nuevo (p. ej. SMS) sólo
requiere suscribir otro observador.
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from typing import Any, Callable, Optional

SOLICITUD_REGISTRADA = "solicitud_registrada"
SOLICITUD_ASIGNADA = "solicitud_asignada"
ESTADO_CAMBIADO = "estado_cambiado"
OBSERVACION_AGREGADA = "observacion_agregada"


@dataclass
class Evento:
    nombre: str
    solicitud: Any
    actor: Any
    datos: dict = field(default_factory=dict)


Manejador = Callable[[Evento], None]


class PublicadorEventos:
    def __init__(self) -> None:
        self._suscriptores: dict[str, list[Manejador]] = defaultdict(list)

    def suscribir(self, nombre_evento: str, manejador: Manejador) -> None:
        self._suscriptores[nombre_evento].append(manejador)

    def publicar(self, evento: Evento) -> None:
        for manejador in self._suscriptores.get(evento.nombre, []):
            manejador(evento)

    def suscriptores(self, nombre_evento: Optional[str] = None) -> int:
        if nombre_evento:
            return len(self._suscriptores.get(nombre_evento, []))
        return sum(len(v) for v in self._suscriptores.values())
