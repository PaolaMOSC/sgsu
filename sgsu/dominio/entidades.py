"""Clases del dominio (modelo orientado a objetos del SGSU).

Son objetos simples (dataclasses) sin dependencia de la base de datos ni de Flask,
lo que permite probarlas de forma aislada.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Optional


class NombreRol(str, Enum):
    ADMINISTRADOR = "ADMINISTRADOR"
    ESTUDIANTE = "ESTUDIANTE"
    FUNCIONARIO = "FUNCIONARIO"
    SUPERVISOR = "SUPERVISOR"


class Prioridad(str, Enum):
    BAJA = "BAJA"
    MEDIA = "MEDIA"
    ALTA = "ALTA"


class Canal(str, Enum):
    WEB = "WEB"
    CORREO = "CORREO"
    PRESENCIAL = "PRESENCIAL"
    MENSAJERIA = "MENSAJERIA"


class TipoNotificacion(str, Enum):
    REGISTRO = "REGISTRO"
    ASIGNACION = "ASIGNACION"
    CAMBIO_ESTADO = "CAMBIO_ESTADO"
    OBSERVACION = "OBSERVACION"


@dataclass
class Rol:
    id: Optional[int]
    nombre: NombreRol
    descripcion: str = ""


@dataclass
class Usuario:
    id: Optional[int]
    documento: str
    nombre: str
    correo: str
    rol: NombreRol
    password_hash: str = ""
    dependencia: Optional[str] = None
    activo: bool = True

    def tiene_rol(self, *roles: NombreRol) -> bool:
        return self.rol in roles

    @property
    def es_gestor(self) -> bool:
        """Usuarios autorizados para asignar/reasignar responsables."""
        return self.rol in (NombreRol.ADMINISTRADOR, NombreRol.SUPERVISOR)


@dataclass
class Categoria:
    id: Optional[int]
    nombre: str
    descripcion: str
    tiempo_respuesta_horas: int
    activa: bool = True

    def validar(self) -> list[str]:
        errores = []
        if not self.nombre or not self.nombre.strip():
            errores.append("El nombre de la categoría es obligatorio.")
        if not self.descripcion or not self.descripcion.strip():
            errores.append("La descripción de la categoría es obligatoria.")
        if not isinstance(self.tiempo_respuesta_horas, int) or self.tiempo_respuesta_horas <= 0:
            errores.append("El tiempo de respuesta debe ser un entero positivo (horas).")
        return errores


@dataclass
class Observacion:
    id: Optional[int]
    solicitud_id: int
    autor_id: int
    texto: str
    fecha: datetime
    autor_nombre: str = ""


@dataclass
class HistorialEstado:
    id: Optional[int]
    solicitud_id: int
    usuario_id: int
    estado_anterior: Optional[str]
    estado_nuevo: str
    motivo: str
    fecha: datetime
    responsable_id: Optional[int] = None
    usuario_nombre: str = ""
    responsable_nombre: str = ""


@dataclass
class Notificacion:
    id: Optional[int]
    usuario_id: int
    solicitud_id: Optional[int]
    tipo: TipoNotificacion
    mensaje: str
    fecha: datetime
    leida: bool = False


@dataclass
class Solicitud:
    id: Optional[int]
    codigo: str
    asunto: str
    descripcion: str
    prioridad: Prioridad
    estado: str
    solicitante_id: int
    categoria_id: int
    fecha_registro: datetime
    fecha_limite: datetime
    canal: Canal = Canal.WEB
    responsable_id: Optional[int] = None
    solucion: Optional[str] = None
    fecha_resolucion: Optional[datetime] = None
    fecha_cierre: Optional[datetime] = None
    # Datos desnormalizados para presentación
    solicitante_nombre: str = ""
    categoria_nombre: str = ""
    responsable_nombre: str = ""
    observaciones: list[Observacion] = field(default_factory=list)
    historial: list[HistorialEstado] = field(default_factory=list)

    def esta_vencida(self, ahora: Optional[datetime] = None) -> bool:
        ahora = ahora or datetime.now()
        if self.estado in ("RESUELTA", "CERRADA", "RECHAZADA"):
            fin = self.fecha_resolucion or self.fecha_cierre
            return bool(fin and fin > self.fecha_limite)
        return ahora > self.fecha_limite

    def pertenece_a(self, usuario: Usuario) -> bool:
        return self.solicitante_id == usuario.id

    def asignada_a(self, usuario: Usuario) -> bool:
        return self.responsable_id is not None and self.responsable_id == usuario.id
