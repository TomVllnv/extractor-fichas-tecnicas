"""Verificación sin efectos secundarios de los archivos de SIGIP.

Ejecutar desde SIGIP: python verificar_integridad.py
No abre bases de datos, no instala dependencias ni inicia Streamlit.
"""
from __future__ import annotations

import ast
import hashlib
import json
import sys
from pathlib import Path

BASE = Path(__file__).resolve().parent
MANIFIESTO = BASE / 'integridad_sigip.json'


def _hash_archivo(ruta: Path) -> str:
    digesto = hashlib.sha256()
    with ruta.open('rb') as archivo:
        for bloque in iter(lambda: archivo.read(1024 * 1024), b''):
            digesto.update(bloque)
    return digesto.hexdigest()


def _simbolos(modulo: ast.Module) -> dict[str, ast.AST]:
    nombres = {}
    for nodo in modulo.body:
        if isinstance(nodo, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            nombres[nodo.name] = nodo
        elif isinstance(nodo, (ast.Import, ast.ImportFrom)):
            for alias in nodo.names:
                if alias.name != '*':
                    nombres[alias.asname or alias.name.split('.')[0]] = nodo
        elif isinstance(nodo, (ast.Assign, ast.AnnAssign)):
            destinos = nodo.targets if isinstance(nodo, ast.Assign) else [nodo.target]
            for destino in destinos:
                if isinstance(destino, ast.Name):
                    nombres[destino.id] = nodo
    return nombres


def analizar():
    errores = []
    avisos = []
    if not MANIFIESTO.is_file():
        return ['Falta integridad_sigip.json. No se puede verificar la versión.'], []
    try:
        datos = json.loads(MANIFIESTO.read_text(encoding='utf-8'))
        archivos = datos['archivos']
        assert isinstance(archivos, dict) and archivos
    except (ValueError, KeyError, AssertionError, TypeError) as exc:
        return [f'Manifiesto inválido: {exc}'], []

    for nombre, hash_esperado in sorted(archivos.items()):
        ruta = (BASE / nombre).resolve()
        try:
            ruta.relative_to(BASE)
        except ValueError:
            errores.append(f'Ruta fuera del proyecto: {nombre}')
            continue
        if not ruta.is_file():
            errores.append(f'Falta archivo: {nombre}')
        elif _hash_archivo(ruta) != hash_esperado:
            errores.append(f'Versión distinta a la auditada: {nombre}')

    for requerido in ('app.py', 'README.md', 'CRSCO.png', 'Pestaña.png',
                      'recursos_iniciales/Homologacion_de_test.xlsx'):
        if not (BASE / requerido).is_file():
            errores.append(f'Falta recurso necesario: {requerido}')

    codigos = {}
    for ruta in BASE.glob('*.py'):
        try:
            codigos[ruta.stem] = ast.parse(ruta.read_text(encoding='utf-8'),
                                           filename=str(ruta))
        except (OSError, SyntaxError, UnicodeError) as exc:
            errores.append(f'No se pudo analizar {ruta.name}: {exc}')
    simbolos = {nombre: _simbolos(arbol) for nombre, arbol in codigos.items()}

    for nombre, arbol in codigos.items():
        alias_modulos = {}
        for nodo in ast.walk(arbol):
            if isinstance(nodo, ast.Import):
                for alias in nodo.names:
                    if alias.name in codigos:
                        alias_modulos[alias.asname or alias.name] = alias.name
            elif isinstance(nodo, ast.ImportFrom) and nodo.module in codigos:
                for alias in nodo.names:
                    if alias.name != '*' and alias.name not in simbolos[nodo.module]:
                        errores.append(f'{nombre}.py:{nodo.lineno}: falta '
                                       f'{nodo.module}.{alias.name}')
        for nodo in ast.walk(arbol):
            if not isinstance(nodo, ast.Attribute) or not isinstance(nodo.value, ast.Name):
                continue
            otro = alias_modulos.get(nodo.value.id)
            if not otro:
                continue
            if nodo.attr not in simbolos[otro]:
                errores.append(f'{nombre}.py:{nodo.lineno}: no existe '
                               f'{otro}.{nodo.attr}')
                continue
            if not isinstance(nodo.ctx, ast.Load):
                continue
        for nodo in ast.walk(arbol):
            if not isinstance(nodo, ast.Call) or not isinstance(nodo.func, ast.Attribute):
                continue
            if not isinstance(nodo.func.value, ast.Name):
                continue
            otro = alias_modulos.get(nodo.func.value.id)
            if not otro:
                continue
            funcion = simbolos[otro].get(nodo.func.attr)
            if not isinstance(funcion, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            args = funcion.args
            pos = [arg.arg for arg in args.posonlyargs + args.args]
            kwargs = [arg.arg for arg in args.kwonlyargs]
            supplied = len(nodo.args)
            min_required = len(pos) - len(args.defaults)
            has_star = any(isinstance(x, ast.Starred) for x in nodo.args)
            if not has_star and (supplied < min_required or (supplied > len(pos) and args.vararg is None)):
                errores.append(f'{nombre}.py:{nodo.lineno}: cantidad de argumentos incompatible '
                               f'con {otro}.{nodo.func.attr}')
            if args.kwarg is None:
                for kw in nodo.keywords:
                    if kw.arg and kw.arg not in pos + kwargs:
                        errores.append(f'{nombre}.py:{nodo.lineno}: argumento {kw.arg} '
                                       f'inválido en {otro}.{nodo.func.attr}')

    try:
        perfil = json.loads((BASE / 'perfiles_derivados.json').read_text(encoding='utf-8'))
        if not perfil:
            errores.append('Los perfiles de Derivados están vacíos.')
    except (ValueError, OSError) as exc:
        errores.append(f'No se puede leer perfiles_derivados.json: {exc}')

    for nombre in ('base_de_datos.db',):
        if (BASE / nombre).exists():
            avisos.append(f'{nombre} está presente; el verificador no lo modifica.')
    return sorted(set(errores)), avisos


def main():
    errores, avisos = analizar()
    print('SIGIP — comprobación de integridad y compatibilidad de archivos')
    for aviso in avisos:
        print('AVISO:', aviso)
    if errores:
        print(f'ERROR: se encontraron {len(errores)} incompatibilidades:')
        for error in errores:
            print(' -', error)
        print('No utilices una actualización parcial hasta unificar la versión.')
        return 1
    print('CORRECTO: archivos esperados, hashes, sintaxis, referencias y firmas compatibles.')
    print('Esta prueba NO sustituye la ejecución funcional de Streamlit con datos institucionales.')
    return 0


if __name__ == '__main__':
    sys.exit(main())
