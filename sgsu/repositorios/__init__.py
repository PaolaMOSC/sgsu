"""Patrón Repository: cada repositorio encapsula el SQL de una entidad.

Los servicios trabajan con objetos de dominio y nunca escriben SQL; si mañana se cambia
SQLite por PostgreSQL sólo se modifican estas clases.
"""
from __future__ import annotations

import sqlite3
from typing import Optional

from ..db import a_fecha, ahora_txt
from ..dominio.entidades import (Canal, Categoria, HistorialEstado, NombreRol, Notificacion, Observacion,
                                 Prioridad, Solicitud, TipoNotificacion, Usuario)


class RepositorioBase:
    def __init__(self, con: sqlite3.Connection):
        self.con = con


class UsuarioRepository(RepositorioBase):
    _SELECT = """SELECT u.*, r.nombre AS rol FROM usuario u JOIN rol r ON r.id = u.rol_id"""

    @staticmethod
    def _mapear(f: sqlite3.Row) -> Usuario:
        return Usuario(id=f["id"], documento=f["documento"], nombre=f["nombre"], correo=f["correo"],
                       rol=NombreRol(f["rol"]), password_hash=f["password_hash"],
                       dependencia=f["dependencia"], activo=bool(f["activo"]))

    def por_id(self, id_: int) -> Optional[Usuario]:
        f = self.con.execute(self._SELECT + " WHERE u.id = ?", (id_,)).fetchone()
        return self._mapear(f) if f else None

    def por_correo(self, correo: str) -> Optional[Usuario]:
        f = self.con.execute(self._SELECT + " WHERE lower(u.correo) = lower(?)", (correo.strip(),)).fetchone()
        return self._mapear(f) if f else None

    def existe(self, documento: str, correo: str, excluir_id: Optional[int] = None) -> bool:
        f = self.con.execute(
            "SELECT 1 FROM usuario WHERE (documento = ? OR lower(correo) = lower(?)) AND id != ?",
            (documento, correo, excluir_id or -1)).fetchone()
        return f is not None

    def listar(self, rol: Optional[str] = None, texto: str = "", solo_activos: bool = False) -> list[Usuario]:
        sql, p = self._SELECT + " WHERE 1=1", []
        if rol:
            sql += " AND r.nombre = ?"
            p.append(rol)
        if texto:
            sql += " AND (u.nombre LIKE ? OR u.correo LIKE ? OR u.documento LIKE ?)"
            p += [f"%{texto}%"] * 3
        if solo_activos:
            sql += " AND u.activo = 1"
        return [self._mapear(f) for f in self.con.execute(sql + " ORDER BY u.nombre", p)]

    def _rol_id(self, rol: NombreRol) -> int:
        return self.con.execute("SELECT id FROM rol WHERE nombre = ?", (rol.value,)).fetchone()["id"]

    def guardar(self, u: Usuario) -> Usuario:
        if u.id is None:
            cur = self.con.execute(
                "INSERT INTO usuario (documento, nombre, correo, password_hash, rol_id, dependencia, activo) "
                "VALUES (?,?,?,?,?,?,?)",
                (u.documento, u.nombre, u.correo, u.password_hash, self._rol_id(u.rol), u.dependencia, int(u.activo)))
            u.id = cur.lastrowid
        else:
            self.con.execute(
                "UPDATE usuario SET documento=?, nombre=?, correo=?, password_hash=?, rol_id=?, dependencia=?, activo=? "
                "WHERE id=?",
                (u.documento, u.nombre, u.correo, u.password_hash, self._rol_id(u.rol), u.dependencia,
                 int(u.activo), u.id))
        self.con.commit()
        return u

    def roles(self) -> list[sqlite3.Row]:
        return self.con.execute("SELECT * FROM rol ORDER BY id").fetchall()


class CategoriaRepository(RepositorioBase):
    @staticmethod
    def _mapear(f: sqlite3.Row) -> Categoria:
        return Categoria(id=f["id"], nombre=f["nombre"], descripcion=f["descripcion"],
                         tiempo_respuesta_horas=f["tiempo_respuesta_horas"], activa=bool(f["activa"]))

    def por_id(self, id_: int) -> Optional[Categoria]:
        f = self.con.execute("SELECT * FROM categoria WHERE id = ?", (id_,)).fetchone()
        return self._mapear(f) if f else None

    def listar(self, solo_activas: bool = False) -> list[Categoria]:
        sql = "SELECT * FROM categoria" + (" WHERE activa = 1" if solo_activas else "") + " ORDER BY nombre"
        return [self._mapear(f) for f in self.con.execute(sql)]

    def nombre_existe(self, nombre: str, excluir_id: Optional[int] = None) -> bool:
        return self.con.execute("SELECT 1 FROM categoria WHERE lower(nombre)=lower(?) AND id != ?",
                                (nombre.strip(), excluir_id or -1)).fetchone() is not None

    def guardar(self, c: Categoria) -> Categoria:
        if c.id is None:
            cur = self.con.execute(
                "INSERT INTO categoria (nombre, descripcion, tiempo_respuesta_horas, activa) VALUES (?,?,?,?)",
                (c.nombre.strip(), c.descripcion.strip(), c.tiempo_respuesta_horas, int(c.activa)))
            c.id = cur.lastrowid
        else:
            self.con.execute(
                "UPDATE categoria SET nombre=?, descripcion=?, tiempo_respuesta_horas=?, activa=? WHERE id=?",
                (c.nombre.strip(), c.descripcion.strip(), c.tiempo_respuesta_horas, int(c.activa), c.id))
        self.con.commit()
        return c

    def tiene_solicitudes(self, id_: int) -> bool:
        return self.con.execute("SELECT 1 FROM solicitud WHERE categoria_id=? LIMIT 1", (id_,)).fetchone() is not None


class SolicitudRepository(RepositorioBase):
    _SELECT = """
        SELECT s.*, us.nombre AS solicitante_nombre, c.nombre AS categoria_nombre,
               ur.nombre AS responsable_nombre
        FROM solicitud s
        JOIN usuario us ON us.id = s.solicitante_id
        JOIN categoria c ON c.id = s.categoria_id
        LEFT JOIN usuario ur ON ur.id = s.responsable_id"""

    @staticmethod
    def _mapear(f: sqlite3.Row) -> Solicitud:
        return Solicitud(
            id=f["id"], codigo=f["codigo"], asunto=f["asunto"], descripcion=f["descripcion"],
            prioridad=Prioridad(f["prioridad"]), estado=f["estado"], canal=Canal(f["canal"]),
            solicitante_id=f["solicitante_id"], categoria_id=f["categoria_id"], responsable_id=f["responsable_id"],
            solucion=f["solucion"], fecha_registro=a_fecha(f["fecha_registro"]), fecha_limite=a_fecha(f["fecha_limite"]),
            fecha_resolucion=a_fecha(f["fecha_resolucion"]), fecha_cierre=a_fecha(f["fecha_cierre"]),
            solicitante_nombre=f["solicitante_nombre"], categoria_nombre=f["categoria_nombre"],
            responsable_nombre=f["responsable_nombre"] or "")

    def siguiente_codigo(self, anio: int) -> str:
        f = self.con.execute("SELECT COUNT(*) AS n FROM solicitud WHERE codigo LIKE ?", (f"SOL-{anio}-%",)).fetchone()
        return f"SOL-{anio}-{f['n'] + 1:04d}"

    def por_id(self, id_: int) -> Optional[Solicitud]:
        f = self.con.execute(self._SELECT + " WHERE s.id = ?", (id_,)).fetchone()
        return self._mapear(f) if f else None

    def buscar(self, *, solicitante_id: Optional[int] = None, responsable_id: Optional[int] = None,
               estado: str = "", categoria_id: Optional[int] = None, prioridad: str = "", texto: str = "",
               desde: str = "", hasta: str = "") -> list[Solicitud]:
        sql, p = self._SELECT + " WHERE 1=1", []
        filtros = [("s.solicitante_id = ?", solicitante_id), ("s.responsable_id = ?", responsable_id),
                   ("s.estado = ?", estado or None), ("s.categoria_id = ?", categoria_id),
                   ("s.prioridad = ?", prioridad or None), ("date(s.fecha_registro) >= ?", desde or None),
                   ("date(s.fecha_registro) <= ?", hasta or None)]
        for condicion, valor in filtros:
            if valor is not None:
                sql += f" AND {condicion}"
                p.append(valor)
        if texto:
            sql += " AND (s.codigo LIKE ? OR s.asunto LIKE ? OR s.descripcion LIKE ?)"
            p += [f"%{texto}%"] * 3
        return [self._mapear(f) for f in self.con.execute(sql + " ORDER BY s.fecha_registro DESC", p)]

    def insertar(self, s: Solicitud) -> Solicitud:
        cur = self.con.execute(
            "INSERT INTO solicitud (codigo, asunto, descripcion, prioridad, estado, canal, solicitante_id, "
            "categoria_id, fecha_registro, fecha_limite) VALUES (?,?,?,?,?,?,?,?,?,?)",
            (s.codigo, s.asunto, s.descripcion, s.prioridad.value, s.estado, s.canal.value, s.solicitante_id,
             s.categoria_id, ahora_txt(s.fecha_registro), ahora_txt(s.fecha_limite)))
        s.id = cur.lastrowid
        return s

    def actualizar(self, s: Solicitud) -> None:
        self.con.execute(
            "UPDATE solicitud SET estado=?, responsable_id=?, solucion=?, fecha_resolucion=?, fecha_cierre=? WHERE id=?",
            (s.estado, s.responsable_id, s.solucion,
             ahora_txt(s.fecha_resolucion) if s.fecha_resolucion else None,
             ahora_txt(s.fecha_cierre) if s.fecha_cierre else None, s.id))


class HistorialRepository(RepositorioBase):
    def agregar(self, h: HistorialEstado) -> None:
        self.con.execute(
            "INSERT INTO historial_estado (solicitud_id, usuario_id, estado_anterior, estado_nuevo, responsable_id, "
            "motivo, fecha) VALUES (?,?,?,?,?,?,?)",
            (h.solicitud_id, h.usuario_id, h.estado_anterior, h.estado_nuevo, h.responsable_id, h.motivo,
             ahora_txt(h.fecha)))

    def de_solicitud(self, solicitud_id: int) -> list[HistorialEstado]:
        filas = self.con.execute(
            """SELECT h.*, u.nombre AS usuario_nombre, r.nombre AS responsable_nombre
               FROM historial_estado h JOIN usuario u ON u.id = h.usuario_id
               LEFT JOIN usuario r ON r.id = h.responsable_id
               WHERE h.solicitud_id = ? ORDER BY h.fecha, h.id""", (solicitud_id,))
        return [HistorialEstado(id=f["id"], solicitud_id=f["solicitud_id"], usuario_id=f["usuario_id"],
                                estado_anterior=f["estado_anterior"], estado_nuevo=f["estado_nuevo"],
                                motivo=f["motivo"], fecha=a_fecha(f["fecha"]), responsable_id=f["responsable_id"],
                                usuario_nombre=f["usuario_nombre"], responsable_nombre=f["responsable_nombre"] or "")
                for f in filas]


class ObservacionRepository(RepositorioBase):
    def agregar(self, o: Observacion) -> None:
        self.con.execute("INSERT INTO observacion (solicitud_id, autor_id, texto, fecha) VALUES (?,?,?,?)",
                         (o.solicitud_id, o.autor_id, o.texto, ahora_txt(o.fecha)))

    def de_solicitud(self, solicitud_id: int) -> list[Observacion]:
        filas = self.con.execute(
            """SELECT o.*, u.nombre AS autor_nombre FROM observacion o JOIN usuario u ON u.id = o.autor_id
               WHERE o.solicitud_id = ? ORDER BY o.fecha, o.id""", (solicitud_id,))
        return [Observacion(id=f["id"], solicitud_id=f["solicitud_id"], autor_id=f["autor_id"], texto=f["texto"],
                            fecha=a_fecha(f["fecha"]), autor_nombre=f["autor_nombre"]) for f in filas]


class NotificacionRepository(RepositorioBase):
    def agregar(self, n: Notificacion) -> None:
        self.con.execute(
            "INSERT INTO notificacion (usuario_id, solicitud_id, tipo, mensaje, leida, fecha) VALUES (?,?,?,?,?,?)",
            (n.usuario_id, n.solicitud_id, n.tipo.value, n.mensaje, int(n.leida), ahora_txt(n.fecha)))

    def de_usuario(self, usuario_id: int, solo_no_leidas: bool = False) -> list[Notificacion]:
        sql = "SELECT * FROM notificacion WHERE usuario_id = ?" + (" AND leida = 0" if solo_no_leidas else "")
        return [Notificacion(id=f["id"], usuario_id=f["usuario_id"], solicitud_id=f["solicitud_id"],
                             tipo=TipoNotificacion(f["tipo"]), mensaje=f["mensaje"], fecha=a_fecha(f["fecha"]),
                             leida=bool(f["leida"]))
                for f in self.con.execute(sql + " ORDER BY fecha DESC, id DESC LIMIT 100", (usuario_id,))]

    def contar_no_leidas(self, usuario_id: int) -> int:
        return self.con.execute("SELECT COUNT(*) FROM notificacion WHERE usuario_id=? AND leida=0",
                                (usuario_id,)).fetchone()[0]

    def marcar_leidas(self, usuario_id: int, notificacion_id: Optional[int] = None) -> None:
        if notificacion_id:
            self.con.execute("UPDATE notificacion SET leida=1 WHERE usuario_id=? AND id=?", (usuario_id, notificacion_id))
        else:
            self.con.execute("UPDATE notificacion SET leida=1 WHERE usuario_id=?", (usuario_id,))
        self.con.commit()


class ParametroRepository(RepositorioBase):
    def obtener(self, clave: str, defecto: str = "") -> str:
        f = self.con.execute("SELECT valor FROM parametro WHERE clave=?", (clave,)).fetchone()
        return f["valor"] if f else defecto

    def listar(self) -> list[sqlite3.Row]:
        return self.con.execute("SELECT * FROM parametro ORDER BY clave").fetchall()

    def actualizar(self, clave: str, valor: str) -> None:
        self.con.execute("UPDATE parametro SET valor=? WHERE clave=?", (valor, clave))
        self.con.commit()
