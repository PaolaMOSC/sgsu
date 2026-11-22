"""Acceso a la base de datos SQLite: conexión por petición, creación del esquema y datos iniciales."""
from __future__ import annotations

import sqlite3
from datetime import datetime, timedelta
from pathlib import Path

import click
from flask import Flask, current_app, g
from werkzeug.security import generate_password_hash

SCHEMA = Path(__file__).with_name("schema.sql")
FORMATO_FECHA = "%Y-%m-%d %H:%M:%S"


def conectar(ruta: str) -> sqlite3.Connection:
    con = sqlite3.connect(ruta, detect_types=0)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys = ON")
    return con


def get_db() -> sqlite3.Connection:
    if "db" not in g:
        g.db = conectar(current_app.config["DATABASE"])
    return g.db


def close_db(_exc=None) -> None:
    db = g.pop("db", None)
    if db is not None:
        db.close()


def crear_esquema(con: sqlite3.Connection) -> None:
    con.executescript(SCHEMA.read_text(encoding="utf-8"))
    con.commit()


ROLES = [
    ("ADMINISTRADOR", "Gestiona usuarios, roles, categorías y parámetros"),
    ("ESTUDIANTE", "Registra solicitudes y consulta sus propios casos"),
    ("FUNCIONARIO", "Atiende solicitudes asignadas, registra observaciones y actualiza estados"),
    ("SUPERVISOR", "Asigna responsables, consulta indicadores y reportes"),
]

PARAMETROS = [
    ("factor_prioridad_ALTA", "0.5", "Multiplicador del tiempo de respuesta para prioridad ALTA"),
    ("factor_prioridad_MEDIA", "1.0", "Multiplicador del tiempo de respuesta para prioridad MEDIA"),
    ("factor_prioridad_BAJA", "1.5", "Multiplicador del tiempo de respuesta para prioridad BAJA"),
    ("correo_habilitado", "0", "1 = enviar también notificaciones por correo (simulado en log)"),
    ("institucion", "Universidad", "Nombre de la institución mostrado en la interfaz"),
]


def sembrar_basicos(con: sqlite3.Connection, admin_password: str = "Admin123*") -> None:
    """Roles, parámetros y un administrador inicial (mínimo para operar)."""
    con.executemany("INSERT INTO rol (nombre, descripcion) VALUES (?, ?)", ROLES)
    con.executemany("INSERT INTO parametro (clave, valor, descripcion) VALUES (?, ?, ?)", PARAMETROS)
    rol_admin = con.execute("SELECT id FROM rol WHERE nombre='ADMINISTRADOR'").fetchone()["id"]
    con.execute(
        "INSERT INTO usuario (documento, nombre, correo, password_hash, rol_id, dependencia) VALUES (?,?,?,?,?,?)",
        ("1000000001", "Administrador del sistema", "admin@universidad.edu.co",
         generate_password_hash(admin_password), rol_admin, "Oficina TIC"),
    )
    con.commit()


def sembrar_demo(con: sqlite3.Connection) -> None:
    """Datos de demostración: usuarios de cada rol, categorías y solicitudes en varios estados."""
    from .servicios.fabrica import construir_servicios  # import tardío para evitar ciclos

    roles = {r["nombre"]: r["id"] for r in con.execute("SELECT id, nombre FROM rol")}
    usuarios = [
        ("1000000002", "Sandra Supervisora", "supervisor@universidad.edu.co", "SUPERVISOR", "Bienestar Universitario"),
        ("1000000003", "Felipe Funcionario", "funcionario@universidad.edu.co", "FUNCIONARIO", "Registro Académico"),
        ("1000000004", "Laura Funcionaria", "funcionaria2@universidad.edu.co", "FUNCIONARIO", "Soporte TIC"),
        ("2020100001", "Esteban Estudiante", "estudiante@universidad.edu.co", "ESTUDIANTE", "Ingeniería de Sistemas"),
        ("2020100002", "María Estudiante", "estudiante2@universidad.edu.co", "ESTUDIANTE", "Administración"),
    ]
    for doc, nombre, correo, rol, dep in usuarios:
        con.execute(
            "INSERT INTO usuario (documento, nombre, correo, password_hash, rol_id, dependencia) VALUES (?,?,?,?,?,?)",
            (doc, nombre, correo, generate_password_hash("Clave123*"), roles[rol], dep),
        )
    categorias = [
        ("Certificados académicos", "Expedición de certificados de notas, estudio y paz y salvo", 48),
        ("Soporte tecnológico", "Correo institucional, plataforma virtual, Wi-Fi y equipos", 24),
        ("Matrícula y registro", "Inscripción de asignaturas, cancelaciones y novedades de matrícula", 72),
        ("Bienestar universitario", "Apoyos socioeconómicos, salud y actividades", 96),
        ("Biblioteca", "Préstamos, multas y acceso a bases de datos", 48),
    ]
    con.executemany(
        "INSERT INTO categoria (nombre, descripcion, tiempo_respuesta_horas) VALUES (?,?,?)", categorias
    )
    con.commit()

    srv = construir_servicios(con)
    u = {r["correo"].split("@")[0]: srv.usuarios.obtener(r["id"]) for r in con.execute("SELECT id, correo FROM usuario")}
    est, est2, fun, fun2, sup = u["estudiante"], u["estudiante2"], u["funcionario"], u["funcionaria2"], u["supervisor"]

    base = datetime.now() - timedelta(days=20)
    casos = [
        (est, 1, "Certificado de notas para beca", "Necesito certificado de notas de los semestres 1 a 6 para postular a beca.", "ALTA", "CERRADA", fun),
        (est, 2, "No puedo ingresar al correo institucional", "Al iniciar sesión aparece 'cuenta bloqueada'.", "ALTA", "RESUELTA", fun2),
        (est2, 3, "Cancelación de asignatura extemporánea", "Solicito cancelar Cálculo II por motivos de salud; adjunto incapacidad.", "MEDIA", "EN_PROCESO", fun),
        (est2, 4, "Apoyo de transporte", "Solicito información sobre el subsidio de transporte 2026-2.", "BAJA", "ASIGNADA", fun2),
        (est, 5, "Multa de biblioteca errada", "Aparece multa por un libro que ya devolví el 3 de noviembre.", "MEDIA", "REGISTRADA", None),
        (est2, 2, "Wi-Fi del bloque C sin conexión", "Desde el lunes no hay conexión en el bloque C, salones 301 a 310.", "ALTA", "RECHAZADA", None),
        (est, 1, "Constancia de estudio", "Constancia de estudio para trámite en EPS.", "BAJA", "REGISTRADA", None),
    ]
    for i, (sol, cat, asunto, desc, prio, destino, resp) in enumerate(casos):
        momento = base + timedelta(days=i * 2, hours=9)
        s = srv.solicitudes.registrar(sol, cat, asunto, desc, prio, "WEB", ahora=momento)
        t = momento
        if destino == "RECHAZADA":
            srv.solicitudes.cambiar_estado(s.id, "RECHAZADA", sup, "Reporte de infraestructura: debe tramitarse con Planta Física.", ahora=t + timedelta(hours=3))
            continue
        if resp is None:
            continue
        srv.solicitudes.asignar(s.id, resp.id, sup, "Asignada según la dependencia competente.", ahora=t + timedelta(hours=2))
        if destino == "ASIGNADA":
            continue
        srv.solicitudes.cambiar_estado(s.id, "EN_PROCESO", resp, "Se inicia la atención del caso.", ahora=t + timedelta(hours=5))
        srv.solicitudes.agregar_observacion(s.id, resp, "Se verificó la información en el sistema académico.", ahora=t + timedelta(hours=6))
        if destino == "EN_PROCESO":
            continue
        srv.solicitudes.cambiar_estado(s.id, "RESUELTA", resp, "Caso atendido.", solucion="Se generó y envió el documento / se desbloqueó la cuenta.", ahora=t + timedelta(hours=20))
        if destino == "RESUELTA":
            continue
        srv.solicitudes.cambiar_estado(s.id, "CERRADA", sol, "Conforme con la respuesta.", ahora=t + timedelta(hours=30))


def init_app(app: Flask) -> None:
    app.teardown_appcontext(close_db)

    @app.cli.command("init-db")
    @click.option("--demo/--sin-demo", default=True, help="Cargar datos de demostración")
    def init_db_command(demo: bool) -> None:
        """Crea las tablas y carga los datos iniciales."""
        con = get_db()
        crear_esquema(con)
        sembrar_basicos(con)
        if demo:
            sembrar_demo(con)
        click.echo("Base de datos inicializada" + (" con datos de demostración." if demo else "."))


def ahora_txt(momento: datetime | None = None) -> str:
    return (momento or datetime.now()).strftime(FORMATO_FECHA)


def a_fecha(texto: str | None) -> datetime | None:
    return datetime.strptime(texto, FORMATO_FECHA) if texto else None
