"""Servicio de solicitudes: registro, asignación, atención, seguimiento (reglas de negocio)."""
from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from datetime import datetime, timedelta
from typing import Optional

from ..dominio import estados as E
from ..dominio.entidades import (Canal, HistorialEstado, NombreRol, Observacion, Prioridad, Solicitud,
                                 Usuario)
from ..repositorios import (CategoriaRepository, HistorialRepository, ObservacionRepository,
                            SolicitudRepository, UsuarioRepository)
from . import AccesoDenegado, ErrorNegocio
from .eventos import (ESTADO_CAMBIADO, OBSERVACION_AGREGADA, SOLICITUD_ASIGNADA, SOLICITUD_REGISTRADA, Evento,
                      PublicadorEventos)
from .usuarios import ParametroService


class SolicitudService:
    def __init__(self, con: sqlite3.Connection, solicitudes: SolicitudRepository, historial: HistorialRepository,
                 observaciones: ObservacionRepository, categorias: CategoriaRepository, usuarios: UsuarioRepository,
                 parametros: ParametroService, eventos: PublicadorEventos):
        self.con = con
        self.repo = solicitudes
        self.historial = historial
        self.observaciones = observaciones
        self.categorias = categorias
        self.usuarios = usuarios
        self.parametros = parametros
        self.eventos = eventos

    # ------------------------------------------------------------------ utilidades
    @contextmanager
    def _transaccion(self):
        try:
            yield
            self.con.commit()
        except Exception:
            self.con.rollback()
            raise

    def _cargar(self, solicitud_id: int) -> Solicitud:
        s = self.repo.por_id(solicitud_id)
        if s is None:
            raise ErrorNegocio("La solicitud no existe.")
        return s

    def _registrar_historial(self, s: Solicitud, usuario: Usuario, anterior: Optional[str], motivo: str,
                             momento: datetime) -> None:
        self.historial.agregar(HistorialEstado(
            id=None, solicitud_id=s.id, usuario_id=usuario.id, estado_anterior=anterior, estado_nuevo=s.estado,
            responsable_id=s.responsable_id, motivo=motivo, fecha=momento))

    @staticmethod
    def _exigir_texto(texto: Optional[str], mensaje: str) -> str:
        texto = (texto or "").strip()
        if len(texto) < 5:
            raise ErrorNegocio(mensaje)
        return texto

    # ------------------------------------------------------------------ control de acceso
    def puede_ver(self, usuario: Usuario, s: Solicitud) -> bool:
        if usuario.rol in (NombreRol.ADMINISTRADOR, NombreRol.SUPERVISOR):
            return True
        if usuario.rol == NombreRol.FUNCIONARIO:
            return s.asignada_a(usuario) or s.pertenece_a(usuario)
        return s.pertenece_a(usuario)  # Estudiante: sólo sus propias solicitudes

    def obtener_para(self, solicitud_id: int, usuario: Usuario) -> Solicitud:
        s = self._cargar(solicitud_id)
        if not self.puede_ver(usuario, s):
            raise AccesoDenegado("No tiene permiso para consultar esta solicitud.")
        s.historial = self.historial.de_solicitud(s.id)
        s.observaciones = self.observaciones.de_solicitud(s.id)
        return s

    def listar_para(self, usuario: Usuario, **filtros) -> list[Solicitud]:
        if usuario.rol == NombreRol.ESTUDIANTE:
            filtros["solicitante_id"] = usuario.id
        elif usuario.rol == NombreRol.FUNCIONARIO and not filtros.get("solicitante_id"):
            filtros["responsable_id"] = usuario.id
        return self.repo.buscar(**filtros)

    def acciones_disponibles(self, usuario: Usuario, s: Solicitud) -> list[str]:
        return E.estado_de(s.estado).destinos_para(usuario, s)

    def admite_observaciones(self, usuario: Usuario, s: Solicitud) -> bool:
        return E.estado_de(s.estado).editable and self.puede_ver(usuario, s)

    # ------------------------------------------------------------------ casos de uso
    def _validar_registro(self, categoria_id, asunto: str, descripcion: str, prioridad: str, canal: str):
        errores = []
        if not 5 <= len(asunto) <= 120:
            errores.append("El asunto debe tener entre 5 y 120 caracteres.")
        if len(descripcion) < 10:
            errores.append("La descripción debe tener al menos 10 caracteres.")
        categoria = self.categorias.por_id(int(categoria_id)) if str(categoria_id or "").isdigit() else None
        if categoria is None or not categoria.activa:
            errores.append("Debe seleccionar una categoría válida.")
        prio = Prioridad.__members__.get(prioridad or "")
        if prio is None:
            errores.append("Prioridad no válida.")
        canal_enum = Canal.__members__.get(canal or "WEB")
        if canal_enum is None:
            errores.append("Canal no válido.")
        if errores:
            raise ErrorNegocio(" ".join(errores))
        return categoria, prio, canal_enum

    def registrar(self, solicitante: Usuario, categoria_id, asunto: str, descripcion: str, prioridad: str,
                  canal: str = "WEB", ahora: Optional[datetime] = None) -> Solicitud:
        if solicitante is None or solicitante.id is None:
            raise AccesoDenegado("Debe iniciar sesión para registrar una solicitud.")
        if solicitante.rol not in E.ROLES_CREAN_SOLICITUD:
            raise AccesoDenegado("Su rol no permite registrar solicitudes.")
        asunto, descripcion = (asunto or "").strip(), (descripcion or "").strip()
        categoria, prio, canal_enum = self._validar_registro(categoria_id, asunto, descripcion, prioridad, canal)
        ahora = ahora or datetime.now()
        horas = categoria.tiempo_respuesta_horas * self.parametros.factor_prioridad(prio.value)
        with self._transaccion():
            s = Solicitud(id=None, codigo=self.repo.siguiente_codigo(ahora.year), asunto=asunto,
                          descripcion=descripcion, prioridad=prio, estado=E.REGISTRADA, canal=canal_enum,
                          solicitante_id=solicitante.id, categoria_id=categoria.id, fecha_registro=ahora,
                          fecha_limite=ahora + timedelta(hours=horas))
            self.repo.insertar(s)
            self._registrar_historial(s, solicitante, None, "Solicitud registrada por el usuario.", ahora)
            s.categoria_nombre = categoria.nombre
            self.eventos.publicar(Evento(SOLICITUD_REGISTRADA, s, solicitante))
        return s

    def asignar(self, solicitud_id: int, responsable_id, gestor: Usuario, motivo: str,
                ahora: Optional[datetime] = None) -> Solicitud:
        s = self._cargar(solicitud_id)
        E.estado_de(s.estado).validar(E.ASIGNADA, gestor, s)
        motivo = self._exigir_texto(motivo, "Indique el motivo u observación de la asignación (mín. 5 caracteres).")
        try:
            responsable = self.usuarios.por_id(int(responsable_id))
        except (TypeError, ValueError):
            responsable = None
        if responsable is None or responsable.rol != NombreRol.FUNCIONARIO or not responsable.activo:
            raise ErrorNegocio("El responsable debe ser un funcionario activo.")
        if s.estado == E.ASIGNADA and s.responsable_id == responsable.id:
            raise ErrorNegocio("La solicitud ya está asignada a ese funcionario.")
        ahora = ahora or datetime.now()
        with self._transaccion():
            anterior, anterior_resp = s.estado, s.responsable_id
            s.estado, s.responsable_id = E.ASIGNADA, responsable.id
            s.responsable_nombre = responsable.nombre
            self.repo.actualizar(s)
            self._registrar_historial(s, gestor, anterior, motivo, ahora)
            self.eventos.publicar(Evento(SOLICITUD_ASIGNADA, s, gestor,
                                         {"anterior": anterior, "responsable_anterior": anterior_resp}))
        return s

    def cambiar_estado(self, solicitud_id: int, destino: str, usuario: Usuario, motivo: str,
                       solucion: Optional[str] = None, ahora: Optional[datetime] = None) -> Solicitud:
        if E.requiere_responsable(destino):
            raise ErrorNegocio("Para asignar o reasignar use la opción Asignar responsable.")
        s = self._cargar(solicitud_id)
        E.estado_de(s.estado).validar(destino, usuario, s)
        motivo = self._exigir_texto(motivo, "Debe registrar una observación o motivo del cambio (mín. 5 caracteres).")
        if E.requiere_solucion(destino):
            s.solucion = self._exigir_texto(
                solucion, "Para marcar como Resuelta debe registrar la solución aplicada (mín. 5 caracteres).")
        if destino == E.EN_PROCESO and s.responsable_id is None:
            raise ErrorNegocio("La solicitud no tiene responsable asignado.")
        ahora = ahora or datetime.now()
        with self._transaccion():
            anterior = s.estado
            s.estado = destino
            if destino == E.RESUELTA:
                s.fecha_resolucion = ahora
            elif destino == E.CERRADA:
                s.fecha_cierre = ahora
            elif destino == E.REABIERTA:
                s.fecha_resolucion = s.fecha_cierre = None
            self.repo.actualizar(s)
            self._registrar_historial(s, usuario, anterior, motivo, ahora)
            self.eventos.publicar(Evento(ESTADO_CAMBIADO, s, usuario, {"anterior": anterior, "motivo": motivo}))
        return s

    def agregar_observacion(self, solicitud_id: int, autor: Usuario, texto: str,
                            ahora: Optional[datetime] = None) -> Observacion:
        s = self._cargar(solicitud_id)
        if not self.puede_ver(autor, s):
            raise AccesoDenegado("No tiene permiso sobre esta solicitud.")
        if not E.estado_de(s.estado).editable:
            raise ErrorNegocio(f"Una solicitud {E.etiqueta(s.estado)} no puede modificarse.")
        texto = self._exigir_texto(texto, "La observación debe tener al menos 5 caracteres.")
        o = Observacion(id=None, solicitud_id=s.id, autor_id=autor.id, texto=texto, fecha=ahora or datetime.now())
        with self._transaccion():
            self.observaciones.agregar(o)
            self.eventos.publicar(Evento(OBSERVACION_AGREGADA, s, autor, {"texto": texto}))
        return o
