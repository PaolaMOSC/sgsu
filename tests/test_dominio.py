"""Pruebas unitarias del dominio: ciclo de vida (patrón State) y entidades."""
from datetime import datetime, timedelta

import pytest

from sgsu.dominio import estados as E
from sgsu.dominio.entidades import Categoria, NombreRol, Prioridad, Solicitud, Usuario

ADMIN = Usuario(1, "1", "Admin", "a@u.co", NombreRol.ADMINISTRADOR)
SUP = Usuario(2, "2", "Sup", "s@u.co", NombreRol.SUPERVISOR)
FUN = Usuario(3, "3", "Fun", "f@u.co", NombreRol.FUNCIONARIO)
FUN2 = Usuario(4, "4", "Fun2", "f2@u.co", NombreRol.FUNCIONARIO)
EST = Usuario(5, "5", "Est", "e@u.co", NombreRol.ESTUDIANTE)
EST2 = Usuario(6, "6", "Est2", "e2@u.co", NombreRol.ESTUDIANTE)


def solicitud(estado, responsable=FUN.id):
    ahora = datetime(2026, 11, 1, 8)
    return Solicitud(1, "SOL-2026-0001", "Asunto", "Descripción larga", Prioridad.MEDIA, estado, EST.id, 1,
                     ahora, ahora + timedelta(hours=48), responsable_id=responsable)


# CP-01 Transiciones válidas del ciclo principal con el actor autorizado
@pytest.mark.parametrize("origen,destino,actor", [
    (E.REGISTRADA, E.ASIGNADA, SUP), (E.REGISTRADA, E.ASIGNADA, ADMIN), (E.ASIGNADA, E.EN_PROCESO, FUN),
    (E.EN_PROCESO, E.RESUELTA, FUN), (E.RESUELTA, E.CERRADA, EST), (E.RESUELTA, E.CERRADA, SUP),
    (E.REGISTRADA, E.RECHAZADA, SUP), (E.RESUELTA, E.REABIERTA, EST), (E.CERRADA, E.REABIERTA, SUP),
    (E.REABIERTA, E.EN_PROCESO, FUN), (E.REABIERTA, E.ASIGNADA, ADMIN), (E.EN_PROCESO, E.ASIGNADA, SUP),
])
def test_transiciones_validas(origen, destino, actor):
    E.estado_de(origen).validar(destino, actor, solicitud(origen))


# CP-02 Transiciones que el ciclo de vida no permite
@pytest.mark.parametrize("origen,destino", [
    (E.REGISTRADA, E.EN_PROCESO), (E.REGISTRADA, E.RESUELTA), (E.REGISTRADA, E.CERRADA),
    (E.ASIGNADA, E.RESUELTA), (E.EN_PROCESO, E.CERRADA), (E.CERRADA, E.EN_PROCESO),
    (E.RECHAZADA, E.ASIGNADA), (E.RECHAZADA, E.REABIERTA), (E.EN_PROCESO, E.RECHAZADA),
])
def test_transiciones_invalidas(origen, destino):
    with pytest.raises(E.TransicionInvalida):
        E.estado_de(origen).validar(destino, ADMIN, solicitud(origen))


# CP-03 Transiciones válidas pero ejecutadas por un actor sin permiso
@pytest.mark.parametrize("origen,destino,actor", [
    (E.REGISTRADA, E.ASIGNADA, FUN), (E.REGISTRADA, E.ASIGNADA, EST),
    (E.ASIGNADA, E.EN_PROCESO, FUN2), (E.ASIGNADA, E.EN_PROCESO, EST),
    (E.EN_PROCESO, E.RESUELTA, SUP), (E.RESUELTA, E.CERRADA, EST2), (E.RESUELTA, E.CERRADA, FUN),
    (E.CERRADA, E.REABIERTA, EST), (E.CERRADA, E.REABIERTA, FUN),
])
def test_transicion_sin_permiso(origen, destino, actor):
    with pytest.raises(E.TransicionInvalida, match="autorizado"):
        E.estado_de(origen).validar(destino, actor, solicitud(origen))


def test_estados_terminales_no_editables():
    assert not E.estado_de(E.CERRADA).editable
    assert not E.estado_de(E.RECHAZADA).editable
    assert E.estado_de(E.EN_PROCESO).editable
    assert E.estado_de(E.RECHAZADA).destinos_posibles() == []


def test_destinos_para_usuario():
    s = solicitud(E.ASIGNADA)
    assert E.estado_de(E.ASIGNADA).destinos_para(FUN, s) == [E.EN_PROCESO]
    assert set(E.estado_de(E.ASIGNADA).destinos_para(SUP, s)) == {E.ASIGNADA, E.RECHAZADA}
    assert E.estado_de(E.ASIGNADA).destinos_para(EST, s) == []


def test_estado_desconocido():
    with pytest.raises(E.TransicionInvalida):
        E.estado_de("INEXISTENTE")


def test_etiquetas():
    assert E.etiqueta(E.EN_PROCESO) == "En proceso"
    assert E.etiqueta(None) == "—"


def test_validacion_categoria():
    assert Categoria(None, "", "", 0).validar() and len(Categoria(None, "", "", 0).validar()) == 3
    assert Categoria(None, "Biblioteca", "Préstamos", 24).validar() == []


def test_solicitud_vencida():
    s = solicitud(E.EN_PROCESO)
    assert not s.esta_vencida(s.fecha_registro + timedelta(hours=10))
    assert s.esta_vencida(s.fecha_registro + timedelta(hours=60))
    s.estado, s.fecha_resolucion = E.RESUELTA, s.fecha_registro + timedelta(hours=10)
    assert not s.esta_vencida(s.fecha_registro + timedelta(days=30))


def test_usuario_es_gestor():
    assert ADMIN.es_gestor and SUP.es_gestor
    assert not FUN.es_gestor and not EST.es_gestor
