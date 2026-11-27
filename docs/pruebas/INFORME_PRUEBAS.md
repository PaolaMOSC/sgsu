# Informe de pruebas · SGSU

**Fecha de ejecución:** 2026-11-27  
**Responsables:** Zharick Brailey Roca Camargo · Yesenia Paola Mosquera Chala

## Resumen

| Tipo de prueba | Casos | Aprobados | Fallidos |
|---|---:|---:|---:|
| Automatizadas (pytest) | 128 | 128 | 0 |
| Funcionales E2E sobre la plataforma en ejecución | 33 | 33 | 0 |
| **Total** | **161** | **161** | **0** |

- Cobertura de sentencias: **97.3 %** (1049 de 1078 sentencias)
- Complejidad ciclomática promedio: **2.57** (máxima 12)
- Tamaño: 1422 líneas de código, 41 clases, 160 funciones

## 1. Pruebas automatizadas (pytest)

| Nivel | Archivo | Casos |
|---|---|---:|
| Unitarias (dominio y máquina de estados) | `tests/test_dominio.py` | 37 |
| Integración (servicios + base de datos) | `tests/test_servicios.py` | 45 |
| Sistema (aplicación web completa) | `tests/test_web.py` | 46 |

Detalle caso por caso: [`pytest_detalle.txt`](pytest_detalle.txt) · formato JUnit: [`pytest_resultados.xml`](pytest_resultados.xml)

## 2. Pruebas funcionales de extremo a extremo (E2E)

Ejecutadas con [`scripts/prueba_plataforma.py`](../../scripts/prueba_plataforma.py) contra la plataforma en ejecución (HTTP real, inicio de sesión, token CSRF y formularios), usando los usuarios de cada rol. Los registros creados quedan en la plataforma con la marca **[PRUEBA E2E]**.

| Código | Caso | Rol | Resultado | Evidencia |
|---|---|---|---|---|
| E2E-01 | La página de inicio de sesión y la hoja de estilos cargan | Público | ✅ APROBADA | HTTP 200 en /login y /static/estilo.css (tema Vino tinto) |
| E2E-02 | Inicio de sesión con los 6 usuarios de demostración | Todos | ✅ APROBADA | 6/6 usuarios autenticados: administrador@sgsu.edu.co, supervisor@sgsu.edu.co, funcionario1@sgsu.edu.co, funcionario2@sgsu.edu.co, estudiante1@sgsu.edu.co, estudiante2@sgsu.edu.co |
| E2E-03 | Contraseña incorrecta es rechazada | Público | ✅ APROBADA | HTTP 401 y mensaje de error |
| E2E-04 | Los correos antiguos (@universidad.edu.co) ya no permiten ingresar | Público | ✅ APROBADA | HTTP 401 |
| E2E-05 | Sin sesión, las páginas internas redirigen al login | Público | ✅ APROBADA | HTTP 302 → /login |
| E2E-06 | Formulario sin token CSRF es rechazado | Estudiante | ✅ APROBADA | HTTP 400 |
| E2E-07 | Estudiante no accede a reportes ni administración | Estudiante | ✅ APROBADA | HTTP 403 en /reportes/, /admin/usuarios y /admin/parametros |
| E2E-08 | Funcionario no accede a administración | Funcionario | ✅ APROBADA | HTTP 403 |
| E2E-09 | Validación: solicitud sin asunto no se registra | Estudiante | ✅ APROBADA | Mensaje: «El asunto debe tener entre 5 y 120 caracteres.» |
| E2E-10 | Estudiante registra una solicitud (prioridad ALTA) | Estudiante | ✅ APROBADA | Solicitud SOL-2026-0014 registrada correctamente. |
| E2E-11 | Otro estudiante no puede ver la solicitud ajena (privacidad) | Estudiante | ✅ APROBADA | HTTP 403 |
| E2E-12 | Funcionario no puede asignar solicitudes | Funcionario | ✅ APROBADA | HTTP 403 |
| E2E-13 | Supervisor asigna la solicitud a Felipe Funcionario | Supervisor | ✅ APROBADA | Solicitud asignada a Felipe Funcionario. |
| E2E-14 | Funcionario pasa la solicitud a En proceso | Funcionario | ✅ APROBADA | Estado actualizado a En proceso. |
| E2E-15 | Funcionario registra una observación | Funcionario | ✅ APROBADA | Observación registrada. |
| E2E-16 | Regla: no se puede resolver sin registrar la solución | Funcionario | ✅ APROBADA | Mensaje: «Para marcar como Resuelta debe registrar la solución aplicada (mín. 5 caracteres).» |
| E2E-17 | Funcionario resuelve la solicitud con solución | Funcionario | ✅ APROBADA | Estado actualizado a Resuelta. |
| E2E-18 | Estudiante confirma y cierra la solicitud | Estudiante | ✅ APROBADA | Estado actualizado a Cerrada. |
| E2E-19 | Solicitud cerrada no admite cambios del estudiante | Estudiante | ✅ APROBADA | Transición rechazada |
| E2E-20 | El historial muestra todos los estados recorridos | Supervisor | ✅ APROBADA | Registrada → Asignada → En proceso → Resuelta → Cerrada |
| E2E-21 | Supervisor rechaza una solicitud con motivo | Supervisor | ✅ APROBADA | Estado actualizado a Rechazada. |
| E2E-22 | Estudiante reabre una solicitud resuelta no conforme | Estudiante | ✅ APROBADA | Estado actualizado a Reabierta. |
| E2E-23 | Búsqueda y filtros del listado | Supervisor | ✅ APROBADA | Filtro por texto + estado devuelve solo la solicitud cerrada |
| E2E-24 | El estudiante recibe notificaciones y las marca como leídas | Estudiante | ✅ APROBADA | 7 notificaciones nuevas; marcadas como leídas |
| E2E-25 | Tablero de reportes e indicadores | Supervisor | ✅ APROBADA | HTTP 200 con indicadores por estado, categoría, prioridad y responsable |
| E2E-26 | Exportación CSV de reportes | Supervisor | ✅ APROBADA | 16 filas exportadas (text/csv; charset=utf-8) |
| E2E-27 | Administrador crea un usuario nuevo | Administrador | ✅ APROBADA | prueba.20261127010226@sgsu.edu.co creado |
| E2E-28 | No se permite un correo de usuario duplicado | Administrador | ✅ APROBADA | Mensaje: «Ya existe un usuario con ese documento o correo.» |
| E2E-29 | El usuario nuevo puede iniciar sesión | Estudiante | ✅ APROBADA | HTTP 302 → solicitudes |
| E2E-30 | Administrador crea una categoría | Administrador | ✅ APROBADA | Categoría guardada. |
| E2E-31 | Página de parámetros del sistema | Administrador | ✅ APROBADA | HTTP 200 |
| E2E-32 | Cambio de contraseña con clave actual incorrecta es rechazado | Estudiante | ✅ APROBADA | Mensaje: «La contraseña actual no es correcta.» |
| E2E-33 | Cerrar sesión invalida el acceso | Estudiante | ✅ APROBADA | HTTP 302 → /login |

Evidencia completa: [`resultado_e2e.json`](resultado_e2e.json)

## 3. Cómo repetir las pruebas

```bash
python -m pytest -v                    # pruebas automatizadas
python scripts/metricas.py             # cobertura y complejidad → docs/metricas.json
flask --app sgsu run                   # en otra terminal
python scripts/prueba_plataforma.py    # pruebas E2E → docs/pruebas/resultado_e2e.json
```
