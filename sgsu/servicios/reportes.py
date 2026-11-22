"""Reportes e indicadores para el supervisor (RF11)."""
from __future__ import annotations

import csv
import io
import sqlite3
from datetime import datetime

from ..dominio import estados as E


class ReporteService:
    def __init__(self, con: sqlite3.Connection):
        self.con = con

    @staticmethod
    def _filtro_periodo(desde: str, hasta: str) -> tuple[str, list]:
        sql, p = "", []
        if desde:
            sql += " AND date(s.fecha_registro) >= ?"
            p.append(desde)
        if hasta:
            sql += " AND date(s.fecha_registro) <= ?"
            p.append(hasta)
        return sql, p

    def _agrupar(self, columna: str, join: str, desde: str, hasta: str) -> list[dict]:
        f, p = self._filtro_periodo(desde, hasta)
        filas = self.con.execute(
            f"SELECT {columna} AS clave, COUNT(*) AS total FROM solicitud s {join} WHERE 1=1 {f} "
            f"GROUP BY clave ORDER BY total DESC", p)
        return [{"clave": r["clave"] or "Sin asignar", "total": r["total"]} for r in filas]

    def por_estado(self, desde: str = "", hasta: str = "") -> list[dict]:
        datos = {r["clave"]: r["total"] for r in self._agrupar("s.estado", "", desde, hasta)}
        return [{"clave": E.etiqueta(e), "total": datos.get(e, 0)} for e in E.TODOS_LOS_ESTADOS]

    def por_categoria(self, desde: str = "", hasta: str = "") -> list[dict]:
        return self._agrupar("c.nombre", "JOIN categoria c ON c.id = s.categoria_id", desde, hasta)

    def por_prioridad(self, desde: str = "", hasta: str = "") -> list[dict]:
        return self._agrupar("s.prioridad", "", desde, hasta)

    def por_responsable(self, desde: str = "", hasta: str = "") -> list[dict]:
        f, p = self._filtro_periodo(desde, hasta)
        filas = self.con.execute(
            f"""SELECT COALESCE(u.nombre, 'Sin asignar') AS clave, COUNT(*) AS total,
                       SUM(CASE WHEN s.estado IN ('RESUELTA','CERRADA') THEN 1 ELSE 0 END) AS resueltas,
                       ROUND(AVG(CASE WHEN s.fecha_resolucion IS NOT NULL
                            THEN (julianday(s.fecha_resolucion) - julianday(s.fecha_registro)) * 24 END), 1) AS horas
                FROM solicitud s LEFT JOIN usuario u ON u.id = s.responsable_id
                WHERE 1=1 {f} GROUP BY clave ORDER BY total DESC""", p)
        return [dict(r) for r in filas]

    def indicadores(self, desde: str = "", hasta: str = "") -> dict:
        f, p = self._filtro_periodo(desde, hasta)
        r = self.con.execute(
            f"""SELECT COUNT(*) AS total,
                SUM(CASE WHEN estado IN ('RESUELTA','CERRADA') THEN 1 ELSE 0 END) AS resueltas,
                SUM(CASE WHEN estado NOT IN ('RESUELTA','CERRADA','RECHAZADA') THEN 1 ELSE 0 END) AS abiertas,
                SUM(CASE WHEN fecha_resolucion IS NOT NULL AND fecha_resolucion <= fecha_limite THEN 1 ELSE 0 END)
                    AS a_tiempo,
                SUM(CASE WHEN fecha_resolucion IS NOT NULL THEN 1 ELSE 0 END) AS con_resolucion,
                SUM(CASE WHEN estado NOT IN ('RESUELTA','CERRADA','RECHAZADA') AND fecha_limite < ? THEN 1 ELSE 0 END)
                    AS vencidas,
                ROUND(AVG(CASE WHEN fecha_resolucion IS NOT NULL
                    THEN (julianday(fecha_resolucion) - julianday(fecha_registro)) * 24 END), 1) AS horas_promedio
               FROM solicitud s WHERE 1=1 {f}""",
            [datetime.now().strftime("%Y-%m-%d %H:%M:%S")] + p).fetchone()
        d = {k: (r[k] or 0) for k in r.keys()}
        d["cumplimiento"] = round(100 * d["a_tiempo"] / d["con_resolucion"], 1) if d["con_resolucion"] else 0.0
        return d

    def exportar_csv(self, desde: str = "", hasta: str = "") -> str:
        f, p = self._filtro_periodo(desde, hasta)
        filas = self.con.execute(
            f"""SELECT s.codigo, s.fecha_registro, us.nombre AS solicitante, c.nombre AS categoria, s.prioridad,
                       s.estado, COALESCE(ur.nombre,'') AS responsable, s.fecha_limite,
                       COALESCE(s.fecha_resolucion,'') AS fecha_resolucion
                FROM solicitud s JOIN usuario us ON us.id = s.solicitante_id
                JOIN categoria c ON c.id = s.categoria_id LEFT JOIN usuario ur ON ur.id = s.responsable_id
                WHERE 1=1 {f} ORDER BY s.fecha_registro""", p).fetchall()
        buf = io.StringIO()
        w = csv.writer(buf)
        w.writerow(["Código", "Fecha registro", "Solicitante", "Categoría", "Prioridad", "Estado", "Responsable",
                    "Fecha límite", "Fecha resolución"])
        for r in filas:
            w.writerow(list(r))
        return buf.getvalue()
