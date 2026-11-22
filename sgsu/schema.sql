-- SGSU - Sistema de Gestión de Servicios y Solicitudes Universitarias
-- Esquema relacional (SQLite 3). Compatible con MySQL/PostgreSQL con cambios menores de tipos.
PRAGMA foreign_keys = ON;

DROP TABLE IF EXISTS notificacion;
DROP TABLE IF EXISTS historial_estado;
DROP TABLE IF EXISTS observacion;
DROP TABLE IF EXISTS solicitud;
DROP TABLE IF EXISTS categoria;
DROP TABLE IF EXISTS usuario;
DROP TABLE IF EXISTS rol;
DROP TABLE IF EXISTS parametro;

CREATE TABLE rol (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    nombre      TEXT NOT NULL UNIQUE CHECK (nombre IN ('ADMINISTRADOR','ESTUDIANTE','FUNCIONARIO','SUPERVISOR')),
    descripcion TEXT NOT NULL
);

CREATE TABLE usuario (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    documento       TEXT NOT NULL UNIQUE,
    nombre          TEXT NOT NULL,
    correo          TEXT NOT NULL UNIQUE,
    password_hash   TEXT NOT NULL,
    rol_id          INTEGER NOT NULL REFERENCES rol(id),
    dependencia     TEXT,
    activo          INTEGER NOT NULL DEFAULT 1 CHECK (activo IN (0,1)),
    fecha_creacion  TEXT NOT NULL DEFAULT (datetime('now','localtime'))
);

CREATE TABLE categoria (
    id                    INTEGER PRIMARY KEY AUTOINCREMENT,
    nombre                TEXT NOT NULL UNIQUE,
    descripcion           TEXT NOT NULL,
    tiempo_respuesta_horas INTEGER NOT NULL CHECK (tiempo_respuesta_horas > 0),
    activa                INTEGER NOT NULL DEFAULT 1 CHECK (activa IN (0,1))
);

CREATE TABLE solicitud (
    id                INTEGER PRIMARY KEY AUTOINCREMENT,
    codigo            TEXT NOT NULL UNIQUE,
    asunto            TEXT NOT NULL,
    descripcion       TEXT NOT NULL,
    prioridad         TEXT NOT NULL CHECK (prioridad IN ('BAJA','MEDIA','ALTA')),
    estado            TEXT NOT NULL DEFAULT 'REGISTRADA'
                      CHECK (estado IN ('REGISTRADA','ASIGNADA','EN_PROCESO','RESUELTA','CERRADA','RECHAZADA','REABIERTA')),
    canal             TEXT NOT NULL DEFAULT 'WEB' CHECK (canal IN ('WEB','CORREO','PRESENCIAL','MENSAJERIA')),
    solicitante_id    INTEGER NOT NULL REFERENCES usuario(id),
    categoria_id      INTEGER NOT NULL REFERENCES categoria(id),
    responsable_id    INTEGER REFERENCES usuario(id),
    solucion          TEXT,
    fecha_registro    TEXT NOT NULL,
    fecha_limite      TEXT NOT NULL,
    fecha_resolucion  TEXT,
    fecha_cierre      TEXT
);
CREATE INDEX idx_solicitud_estado      ON solicitud(estado);
CREATE INDEX idx_solicitud_solicitante ON solicitud(solicitante_id);
CREATE INDEX idx_solicitud_responsable ON solicitud(responsable_id);
CREATE INDEX idx_solicitud_fecha       ON solicitud(fecha_registro);

CREATE TABLE observacion (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    solicitud_id  INTEGER NOT NULL REFERENCES solicitud(id) ON DELETE CASCADE,
    autor_id      INTEGER NOT NULL REFERENCES usuario(id),
    texto         TEXT NOT NULL,
    fecha         TEXT NOT NULL
);

CREATE TABLE historial_estado (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    solicitud_id     INTEGER NOT NULL REFERENCES solicitud(id) ON DELETE CASCADE,
    usuario_id       INTEGER NOT NULL REFERENCES usuario(id),
    estado_anterior  TEXT,
    estado_nuevo     TEXT NOT NULL,
    responsable_id   INTEGER REFERENCES usuario(id),
    motivo           TEXT NOT NULL,
    fecha            TEXT NOT NULL
);
CREATE INDEX idx_historial_solicitud ON historial_estado(solicitud_id);

CREATE TABLE notificacion (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    usuario_id    INTEGER NOT NULL REFERENCES usuario(id),
    solicitud_id  INTEGER REFERENCES solicitud(id) ON DELETE CASCADE,
    tipo          TEXT NOT NULL CHECK (tipo IN ('REGISTRO','ASIGNACION','CAMBIO_ESTADO','OBSERVACION')),
    mensaje       TEXT NOT NULL,
    leida         INTEGER NOT NULL DEFAULT 0 CHECK (leida IN (0,1)),
    fecha         TEXT NOT NULL
);
CREATE INDEX idx_notificacion_usuario ON notificacion(usuario_id, leida);

CREATE TABLE parametro (
    clave       TEXT PRIMARY KEY,
    valor       TEXT NOT NULL,
    descripcion TEXT NOT NULL
);
