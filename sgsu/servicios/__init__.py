class ErrorNegocio(Exception):
    """Error de validación o de regla de negocio que se muestra al usuario."""


class AccesoDenegado(ErrorNegocio):
    """El usuario no tiene permiso sobre el recurso solicitado."""
