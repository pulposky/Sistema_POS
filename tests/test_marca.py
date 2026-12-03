# Marca configurable. Ejecutar: .venv\Scripts\python tests\test_marca.py
import os
import re
import sys

RAIZ = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
sys.path.insert(0, os.path.join(RAIZ, 'App'))
from models import configModel
from utils import marca


def test_sin_sena():
    for carpeta, _, archivos in os.walk(os.path.join(RAIZ, 'App')):
        if '.venv' in carpeta or '__pycache__' in carpeta:
            continue
        for nombre in archivos:
            if nombre.endswith('.py'):
                ruta = os.path.join(carpeta, nombre)
                with open(ruta, encoding='utf-8') as f:
                    assert not re.search(r'\bsena\b', f.read(), re.I), ruta


def test_sin_empresas_fijas():
    for carpeta, _, archivos in os.walk(os.path.join(RAIZ, 'App')):
        if '.venv' in carpeta or '__pycache__' in carpeta:
            continue
        for nombre in archivos:
            if nombre.endswith('.py'):
                ruta = os.path.join(carpeta, nombre)
                with open(ruta, encoding='utf-8') as f:
                    assert not re.search(r'senaempresa|campesena', f.read(), re.I), ruta


def test_logo_inexistente_usa_generico():
    configModel._cache = {**configModel.DEFECTOS, "logo": "assets/no_existe.png"}
    try:
        d = marca.datos_negocio()
        assert d["logo"].endswith(os.path.join("assets", "logo_generico.png")), d["logo"]
        assert os.path.exists(d["logo"])
        assert marca.logo_ui() == "logo_generico.png"
    finally:
        configModel._cache = None


def test_logo_subido_va_junto_al_exe_si_esta_congelado():  # M6
    import tempfile
    carpeta = tempfile.mkdtemp()
    sys.frozen, sys.executable_real = True, sys.executable
    sys.executable = os.path.join(carpeta, "pos.exe")
    try:
        assert marca.ruta_logo_guardado() == os.path.join(carpeta, "logo_negocio.png")
        open(marca.ruta_logo_guardado(), "wb").write(b"x")
        configModel._cache = {**configModel.DEFECTOS, "logo": "assets/logo_negocio.png"}
        assert marca.datos_negocio()["logo"] == os.path.normpath(marca.ruta_logo_guardado())
        assert marca.logo_ui() == os.path.normpath(marca.ruta_logo_guardado())
    finally:
        del sys.frozen
        sys.executable = sys.executable_real
        configModel._cache = None


def test_titulo_ventana():
    configModel._cache = {**configModel.DEFECTOS, "nombre_negocio": "Ferretería X"}
    try:
        assert marca.titulo_ventana() == "Ferretería X · POS"
    finally:
        configModel._cache = None


test_sin_sena()
test_sin_empresas_fijas()
test_logo_inexistente_usa_generico()
test_logo_subido_va_junto_al_exe_si_esta_congelado()
test_titulo_ventana()
print("OK")
