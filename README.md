# SGSU · Sistema de Gestión de Servicios y Solicitudes Universitarias

Proyecto final de Ingeniería de Software. Centraliza el registro, la asignación, la atención,
el seguimiento y la medición de las solicitudes que estudiantes y funcionarios hacen a las
dependencias de la universidad.

- **Lenguaje / framework:** Python 3.10+ · Flask 3
- **Base de datos:** SQLite 3 (relacional, integridad referencial activada)
- **Pruebas:** pytest (128 casos: unitarias, integración y sistema) · cobertura 97 %
- **Arquitectura:** por capas (Presentación → Servicios → Dominio → Repositorios → BD)
- **Patrones:** State, Observer, Repository, Factory, Decorator

## Informe final

El informe completo (Entregas 1 a 5) está en [docs/informe/Informe_Final_SGSU.docx](docs/informe/Informe_Final_SGSU.docx)
y en PDF en [docs/informe/Informe_Final_SGSU.pdf](docs/informe/Informe_Final_SGSU.pdf).

## Integrantes

- Zharick Brailey Roca Camargo
- Yesenia Paola Mosquera Chala

## Instalación

```bash
git clone <url-del-repositorio> sgsu && cd sgsu
python -m venv .venv
# Windows: .venv\Scripts\activate    ·    Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt
flask --app sgsu init-db          # crea la BD con datos de demostración (--sin-demo para vacía)
flask --app sgsu run              # http://127.0.0.1:5000
```

Variables opcionales: `SGSU_SECRET_KEY` (clave de sesión; obligatoria en producción) y
`SGSU_DATABASE` (ruta del archivo SQLite).

## Usuarios de demostración

| Rol | Correo | Contraseña |
|---|---|---|
| Administrador | administrador@sgsu.edu.co | Admin123* |
| Supervisor | supervisor@sgsu.edu.co | Clave123* |
| Funcionario | funcionario1@sgsu.edu.co · funcionario2@sgsu.edu.co | Clave123* |
| Estudiante | estudiante1@sgsu.edu.co · estudiante2@sgsu.edu.co | Clave123* |

## Uso rápido

1. **Estudiante:** *Nueva solicitud* → elige categoría, prioridad y describe el caso. Queda en estado *Registrada*.
2. **Supervisor:** abre la solicitud → *Asignar responsable* (funcionario + motivo). Pasa a *Asignada*.
3. **Funcionario:** en *Solicitudes asignadas* abre el caso → *En proceso* → registra observaciones →
   *Resuelta* (la solución es obligatoria).
4. **Estudiante:** confirma y pasa la solicitud a *Cerrada*, o la *Reabre* si no está conforme.
5. **Supervisor/Administrador:** *Reportes e indicadores* por estado, categoría, prioridad, responsable y periodo; exportación CSV.
6. **Administrador:** usuarios y roles, categorías (con tiempo de respuesta) y parámetros (factores de prioridad, correo).

Cada acción genera notificaciones internas para los involucrados. Con el parámetro
`correo_habilitado = 1` también se registran en `instance/correo_simulado.log`.

## Ciclo de vida

```
REGISTRADA → ASIGNADA → EN PROCESO → RESUELTA → CERRADA
REGISTRADA / ASIGNADA → RECHAZADA (gestor, con motivo; estado final)
RESUELTA → REABIERTA (solicitante o gestor) · CERRADA → REABIERTA (sólo gestor)
REABIERTA → ASIGNADA (gestor) | EN PROCESO (responsable)
```

## Pruebas y métricas

```bash
python -m pytest -q              # 128 pruebas
python scripts/metricas.py       # LOC, complejidad ciclomática y cobertura → docs/metricas.json
python scripts/prueba_plataforma.py   # pruebas E2E contra la plataforma en ejecución
```

Resultados y evidencia: [docs/pruebas/INFORME_PRUEBAS.md](docs/pruebas/INFORME_PRUEBAS.md)

## Estructura

```
sgsu/
  dominio/        entidades y máquina de estados (State)
  repositorios/   acceso a datos con SQL parametrizado (Repository)
  servicios/      reglas de negocio, eventos (Observer), reportes, fábrica (Factory)
  web/            controladores Flask, seguridad y control de acceso (Decorator)
  templates/      vistas Jinja2
  schema.sql      esquema relacional
tests/            pruebas unitarias, de integración y de sistema
scripts/          métricas de calidad
docs/             informe final, diagramas, prototipos, capturas, pruebas y métricas
```
