"""Servicios de autenticación, usuarios, categorías y parámetros."""
from __future__ import annotations

import re
from typing import Optional

from werkzeug.security import check_password_hash, generate_password_hash

from ..dominio.entidades import Categoria, NombreRol, Usuario
from ..repositorios import CategoriaRepository, ParametroRepository, UsuarioRepository
from . import ErrorNegocio

PATRON_CORREO = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def validar_password(clave: str) -> list[str]:
    errores = []
    if len(clave) < 8:
        errores.append("La contraseña debe tener al menos 8 caracteres.")
    if not re.search(r"[A-Z]", clave) or not re.search(r"[a-z]", clave) or not re.search(r"\d", clave):
        errores.append("La contraseña debe combinar mayúsculas, minúsculas y números.")
    return errores


class AuthService:
    def __init__(self, usuarios: UsuarioRepository):
        self.usuarios = usuarios

    def autenticar(self, correo: str, clave: str) -> Usuario:
        u = self.usuarios.por_correo(correo or "")
        # Mensaje genérico: no revela si el correo existe.
        if u is None or not check_password_hash(u.password_hash, clave or ""):
            raise ErrorNegocio("Correo o contraseña incorrectos.")
        if not u.activo:
            raise ErrorNegocio("El usuario está inactivo. Contacte al administrador.")
        return u

    def cambiar_password(self, usuario: Usuario, actual: str, nueva: str) -> None:
        if not check_password_hash(usuario.password_hash, actual):
            raise ErrorNegocio("La contraseña actual no es correcta.")
        errores = validar_password(nueva)
        if errores:
            raise ErrorNegocio(" ".join(errores))
        usuario.password_hash = generate_password_hash(nueva)
        self.usuarios.guardar(usuario)


class UsuarioService:
    def __init__(self, usuarios: UsuarioRepository):
        self.repo = usuarios

    def obtener(self, id_: int) -> Optional[Usuario]:
        return self.repo.por_id(id_)

    def listar(self, rol: Optional[str] = None, texto: str = "") -> list[Usuario]:
        return self.repo.listar(rol=rol, texto=texto)

    def funcionarios_activos(self) -> list[Usuario]:
        return self.repo.listar(rol=NombreRol.FUNCIONARIO.value, solo_activos=True)

    def roles(self):
        return self.repo.roles()

    def _validar(self, id_, documento, nombre, correo, rol, clave) -> tuple[list[str], Optional[NombreRol]]:
        errores = []
        if not documento.isdigit() or not 5 <= len(documento) <= 15:
            errores.append("El documento debe tener entre 5 y 15 dígitos.")
        if len(nombre) < 3:
            errores.append("El nombre es obligatorio.")
        if not PATRON_CORREO.match(correo):
            errores.append("El correo no es válido.")
        rol_enum = NombreRol.__members__.get(rol or "")
        if rol_enum is None:
            errores.append("Rol no válido.")
        if id_ is None and not clave:
            errores.append("La contraseña es obligatoria para usuarios nuevos.")
        errores += validar_password(clave) if clave else []
        if not errores and self.repo.existe(documento, correo, excluir_id=id_):
            errores.append("Ya existe un usuario con ese documento o correo.")
        return errores, rol_enum

    def guardar(self, *, id_: Optional[int], documento: str, nombre: str, correo: str, rol: str,
                dependencia: str = "", activo: bool = True, clave: str = "") -> Usuario:
        documento, nombre, correo = (documento or "").strip(), (nombre or "").strip(), (correo or "").strip().lower()
        errores, rol_enum = self._validar(id_, documento, nombre, correo, rol, clave)
        if errores:
            raise ErrorNegocio(" ".join(errores))
        u = Usuario(id=None, documento=documento, nombre=nombre, correo=correo, rol=rol_enum) if id_ is None \
            else self.repo.por_id(id_)
        if u is None:
            raise ErrorNegocio("Usuario no encontrado.")
        u.documento, u.nombre, u.correo, u.rol = documento, nombre, correo, rol_enum
        u.dependencia, u.activo = dependencia or None, activo
        if clave:
            u.password_hash = generate_password_hash(clave)
        return self.repo.guardar(u)


class CategoriaService:
    def __init__(self, repo: CategoriaRepository):
        self.repo = repo

    def listar(self, solo_activas: bool = False) -> list[Categoria]:
        return self.repo.listar(solo_activas)

    def obtener(self, id_: int) -> Optional[Categoria]:
        return self.repo.por_id(id_)

    def guardar(self, *, id_: Optional[int], nombre: str, descripcion: str, horas, activa: bool = True) -> Categoria:
        try:
            horas = int(horas)
        except (TypeError, ValueError):
            horas = 0
        c = Categoria(id=id_, nombre=(nombre or "").strip(), descripcion=(descripcion or "").strip(),
                      tiempo_respuesta_horas=horas, activa=activa)
        errores = c.validar()
        if not errores and self.repo.nombre_existe(c.nombre, excluir_id=id_):
            errores.append("Ya existe una categoría con ese nombre.")
        if errores:
            raise ErrorNegocio(" ".join(errores))
        return self.repo.guardar(c)


class ParametroService:
    def __init__(self, repo: ParametroRepository):
        self.repo = repo

    def listar(self):
        return self.repo.listar()

    def obtener(self, clave: str, defecto: str = "") -> str:
        return self.repo.obtener(clave, defecto)

    def factor_prioridad(self, prioridad: str) -> float:
        try:
            return float(self.repo.obtener(f"factor_prioridad_{prioridad}", "1"))
        except ValueError:
            return 1.0

    def actualizar(self, clave: str, valor: str) -> None:
        valor = (valor or "").strip()
        if clave.startswith("factor_prioridad_"):
            try:
                if float(valor) <= 0:
                    raise ValueError
            except ValueError as exc:
                raise ErrorNegocio("Los factores de prioridad deben ser números positivos.") from exc
        if clave == "correo_habilitado" and valor not in ("0", "1"):
            raise ErrorNegocio("correo_habilitado debe ser 0 o 1.")
        if not valor:
            raise ErrorNegocio("El valor no puede estar vacío.")
        self.repo.actualizar(clave, valor)
