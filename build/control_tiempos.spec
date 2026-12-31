# -*- mode: python ; coding: utf-8 -*-
"""Especificación de PyInstaller para Control de Tiempos — Gente Util (v1.0.0).

Cumple la regla 6.2 / RNF-11 del plan:
- ``uac_admin=False`` y ``uac_uiaccess=False`` garantizan que el manifiesto de
  Windows use ``requestedExecutionLevel level="asInvoker"`` y nunca muestre el
  escudo de administrador ni solicite permisos elevados (UAC).
- Empaqueta las migraciones de Alembic y los activos visuales de ``src/assets``.
"""

from pathlib import Path

RAIZ = Path(SPECPATH).resolve().parent
SRC = RAIZ / "src"

datos_incluidos = [
    (str(RAIZ / "alembic.ini"), "."),
    (str(SRC / "data" / "migrations"), "data/migrations"),
]
for item in sorted((SRC / "assets").iterdir()):
    if item.suffix.lower() in {".glb", ".obj"}:
        continue
    if item.is_dir():
        datos_incluidos.append((str(item), f"assets/{item.name}"))
    else:
        datos_incluidos.append((str(item), "assets"))

a = Analysis(
    [str(SRC / "main.py")],
    pathex=[str(SRC)],
    binaries=[],
    datas=datos_incluidos,
    hiddenimports=[
        "logging.config",
        "alembic",
        "alembic.config",
        "alembic.context",
        "alembic.op",
        "alembic.operations",
        "alembic.ddl.sqlite",
        "alembic.runtime.environment",
        "alembic.runtime.migration",
        "alembic.script",
        "sqlalchemy.dialects.sqlite",
        "sqlalchemy.sql.default_comparator",
        "PySide6.QtSvg",
        "PySide6.QtMultimedia",
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        "tkinter",
        "matplotlib",
        "scipy",
        "numpy",
        "pandas",
        "pytest",
        "PIL",
        "PySide6.QtWebEngineCore",
        "PySide6.QtWebEngineWidgets",
        "PySide6.QtWebEngineQuick",
        "PySide6.QtQml",
        "PySide6.QtQuick",
        "PySide6.QtQuickWidgets",
        "PySide6.QtQuick3D",
        "PySide6.Qt3DCore",
        "PySide6.Qt3DRender",
        "PySide6.Qt3DInput",
        "PySide6.Qt3DLogic",
        "PySide6.Qt3DAnimation",
        "PySide6.Qt3DExtras",
        "PySide6.QtCharts",
        "PySide6.QtDataVisualization",
        "PySide6.QtDesigner",
        "PySide6.QtPdf",
        "PySide6.QtPdfWidgets",
        "PySide6.QtSensors",
        "PySide6.QtSerialPort",
        "PySide6.QtSpatialAudio",
        "PySide6.QtTest",
        "PySide6.QtWebChannel",
        "PySide6.QtWebSockets",
    ],
    noarchive=False,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="ControlTiempos",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    icon=str(SRC / "assets" / "icono_app.ico"),
    uac_admin=False,
    uac_uiaccess=False,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="ControlTiempos",
)
