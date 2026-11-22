"""Métricas de calidad del SGSU sin dependencias externas.

- Tamaño: LOC físicas, líneas de código (sin blancos ni comentarios), clases, funciones.
- Complejidad ciclomática de McCabe por función (decisiones + 1).
- Cobertura de sentencias: ejecuta pytest bajo sys.settrace y cruza con las sentencias del AST.

Uso:  python scripts/metricas.py            (genera docs/metricas.json)
"""
from __future__ import annotations

import ast
import json
import sys
import threading
from collections import defaultdict
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
PAQUETE = RAIZ / "sgsu"
sys.path.insert(0, str(RAIZ))

DECISIONES = (ast.If, ast.For, ast.While, ast.IfExp, ast.ExceptHandler, ast.With, ast.Assert,
              ast.comprehension, ast.Match)


def complejidad(fn: ast.AST) -> int:
    cc = 1
    for n in ast.walk(fn):
        if isinstance(n, DECISIONES):
            cc += 1
        elif isinstance(n, ast.BoolOp):
            cc += len(n.values) - 1
    return cc


def sentencias(arbol: ast.AST) -> set[int]:
    lineas = set()
    for n in ast.walk(arbol):
        if isinstance(n, ast.stmt) and not isinstance(n, (ast.FunctionDef, ast.ClassDef, ast.AsyncFunctionDef)):
            # docstrings no cuentan como código ejecutable
            if isinstance(n, ast.Expr) and isinstance(getattr(n, "value", None), ast.Constant) and isinstance(n.value.value, str):
                continue
            lineas.add(n.lineno)
        elif isinstance(n, (ast.FunctionDef, ast.ClassDef)):
            lineas.add(n.lineno)
    return lineas


def medir_estatico() -> dict:
    archivos = {}
    for ruta in sorted(PAQUETE.rglob("*.py")):
        fuente = ruta.read_text(encoding="utf-8")
        arbol = ast.parse(fuente)
        lineas = fuente.splitlines()
        codigo = [l for l in lineas if l.strip() and not l.strip().startswith("#")]
        funciones = [(n.name, complejidad(n), n.lineno) for n in ast.walk(arbol)
                     if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]
        archivos[str(ruta.relative_to(RAIZ))] = {
            "loc": len(lineas), "sloc": len(codigo),
            "clases": sum(isinstance(n, ast.ClassDef) for n in ast.walk(arbol)),
            "funciones": funciones, "sentencias": sorted(sentencias(arbol)),
        }
    return archivos


def medir_cobertura(archivos: dict) -> dict[str, set[int]]:
    ejecutadas: dict[str, set[int]] = defaultdict(set)
    prefijo = str(PAQUETE)

    def rastro(frame, evento, _arg):
        archivo = frame.f_code.co_filename
        if not archivo.startswith(prefijo):
            return None
        if evento in ("line", "call"):
            ejecutadas[archivo].add(frame.f_lineno)
        return rastro

    import pytest
    sys.settrace(rastro)
    threading.settrace(rastro)
    try:
        codigo = pytest.main(["-q", "-p", "no:cacheprovider", str(RAIZ / "tests")])
    finally:
        sys.settrace(None)
        threading.settrace(None)
    if codigo != 0:
        raise SystemExit("Las pruebas fallaron; no se calcula cobertura.")
    return {str(Path(k).relative_to(RAIZ)): v for k, v in ejecutadas.items()}


def main() -> None:
    archivos = medir_estatico()
    cubiertas = medir_cobertura(archivos)
    resumen = {"archivos": [], "total": {}}
    tot = defaultdict(int)
    todas_cc = []
    for ruta, d in archivos.items():
        stm = set(d["sentencias"])
        hit = stm & cubiertas.get(ruta, set())
        cc = [c for _, c, _ in d["funciones"]]
        todas_cc += [(f"{ruta}:{n}", c) for n, c, _ in d["funciones"]]
        fila = {"archivo": ruta, "loc": d["loc"], "sloc": d["sloc"], "clases": d["clases"],
                "funciones": len(cc), "cc_prom": round(sum(cc) / len(cc), 2) if cc else 0, "cc_max": max(cc, default=0),
                "sentencias": len(stm), "cubiertas": len(hit),
                "cobertura": round(100 * len(hit) / len(stm), 1) if stm else 100.0}
        resumen["archivos"].append(fila)
        for k in ("loc", "sloc", "clases", "funciones", "sentencias", "cubiertas"):
            tot[k] += fila[k]
    tot["cobertura"] = round(100 * tot["cubiertas"] / tot["sentencias"], 1)
    tot["cc_prom"] = round(sum(c for _, c in todas_cc) / len(todas_cc), 2)
    tot["cc_max"] = max(c for _, c in todas_cc)
    tot["funciones_cc_mayor_10"] = [n for n, c in todas_cc if c > 10]
    tot["top_cc"] = sorted(todas_cc, key=lambda x: -x[1])[:5]
    resumen["total"] = dict(tot)
    plantillas = list((PAQUETE / "templates").rglob("*.html"))
    resumen["total"]["plantillas"] = len(plantillas)
    resumen["total"]["loc_plantillas"] = sum(len(p.read_text(encoding="utf-8").splitlines()) for p in plantillas)
    pruebas = list((RAIZ / "tests").glob("test_*.py"))
    resumen["total"]["loc_pruebas"] = sum(len(p.read_text(encoding="utf-8").splitlines()) for p in pruebas)
    salida = RAIZ / "docs" / "metricas.json"
    salida.parent.mkdir(exist_ok=True)
    salida.write_text(json.dumps(resumen, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\n{'Archivo':45} {'SLOC':>5} {'CC prom':>8} {'CC máx':>7} {'Cobertura':>10}")
    for f in resumen["archivos"]:
        print(f"{f['archivo']:45} {f['sloc']:>5} {f['cc_prom']:>8} {f['cc_max']:>7} {f['cobertura']:>9}%")
    t = resumen["total"]
    print(f"\nTOTAL SLOC={t['sloc']} clases={t['clases']} funciones={t['funciones']} "
          f"CC prom={t['cc_prom']} CC máx={t['cc_max']} cobertura={t['cobertura']}%")
    print("Top complejidad:", t["top_cc"])


if __name__ == "__main__":
    main()
