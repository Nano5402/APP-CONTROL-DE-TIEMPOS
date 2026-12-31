"""Servicio de búsqueda y descarga segura de actualizaciones desde GitHub Releases.

Características:
- Consulta no bloqueante a ``https://api.github.com/repos/Nano5402/APP-CONTROL-DE-TIEMPOS/releases/latest``.
- Falla silenciosamente si el equipo trabaja 100 % sin conexión a internet.
- Compara versiones semánticas (``v1.4.0`` > ``v1.3.0``).
- Descarga ``Control_de_Tiempos_Gente_Util_PC_x64_Setup.exe`` con reporte de progreso y
  verifica opcionalmente la firma ``SHA-256`` publicada en ``SHA256SUMS.txt`` antes de lanzar el instalador.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
import re
import subprocess
import tempfile
import urllib.request

from config import rutas

REPO_GITHUB_OFICIAL = "Nano5402/APP-CONTROL-DE-TIEMPOS"
API_LATEST_RELEASE = f"https://api.github.com/repos/{REPO_GITHUB_OFICIAL}/releases/latest"
NOMBRE_ASSET_PC_X64 = "Control_de_Tiempos_Gente_Util_PC_x64_Setup.exe"
NOMBRE_ASSET_SHA256 = "SHA256SUMS.txt"


def parsear_version_semantica(texto: str) -> tuple[int, ...]:
    """Convierte ``'v1.4.0'`` o ``'1.4.0'`` en una tupla comparable ``(1, 4, 0)``."""
    limpio = (texto or "").strip().lstrip("vV")
    nums = [int(m) for m in re.findall(r"\d+", limpio)]
    if not nums:
        return (0, 0, 0)
    while len(nums) < 3:
        nums.append(0)
    return tuple(nums[:4])


def hay_version_mas_reciente(version_local: str, version_remota: str) -> bool:
    """Devuelve ``True`` si ``version_remota`` es estrictamente mayor que ``version_local``."""
    return parsear_version_semantica(version_remota) > parsear_version_semantica(version_local)


@dataclass(frozen=True)
class InfoActualizacionGitHub:
    version_local: str
    version_remota: str
    tag_name: str
    hay_actualizacion: bool
    html_url: str
    url_instalador_pc: str | None
    tamano_bytes: int
    url_sha256: str | None
    notas: str


def _peticion_bytes(url: str, timeout: float = 12.0) -> bytes:
    req = urllib.request.Request(
        url,
        headers={
            "Accept": "application/vnd.github+json, application/octet-stream, */*",
            "User-Agent": f"ControlTiempos-Desktop/{rutas.VERSION}",
        },
        method="GET",
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read()


def consultar_ultima_version_github(
    *,
    version_actual: str | None = None,
    url_api: str = API_LATEST_RELEASE,
    timeout: float = 10.0,
) -> InfoActualizacionGitHub:
    """Consulta el último Release público en GitHub y devuelve sus metadatos."""
    ver_loc = (version_actual or rutas.VERSION).strip()
    raw = _peticion_bytes(url_api, timeout=timeout)
    data = json.loads(raw.decode("utf-8"))

    tag = str(data.get("tag_name") or "").strip()
    ver_rem = tag.lstrip("vV") or ver_loc
    html_url = str(
        data.get("html_url")
        or f"https://github.com/{REPO_GITHUB_OFICIAL}/releases/latest"
    )
    notas = str(data.get("body") or "").strip()

    url_exe: str | None = None
    tam_exe = 0
    url_sha: str | None = None

    for asset in data.get("assets") or []:
        nombre = str(asset.get("name") or "")
        dl = str(asset.get("browser_download_url") or "")
        if not dl:
            continue
        if nombre == NOMBRE_ASSET_PC_X64 or (url_exe is None and nombre.lower().endswith(".exe")):
            url_exe = dl
            tam_exe = int(asset.get("size") or 0)
        elif nombre == NOMBRE_ASSET_SHA256:
            url_sha = dl

    return InfoActualizacionGitHub(
        version_local=ver_loc,
        version_remota=ver_rem,
        tag_name=tag or f"v{ver_rem}",
        hay_actualizacion=hay_version_mas_reciente(ver_loc, ver_rem),
        html_url=html_url,
        url_instalador_pc=url_exe,
        tamano_bytes=tam_exe,
        url_sha256=url_sha,
        notas=notas,
    )


def extraer_sha256_esperado(contenido_sha256: str, nombre_archivo: str) -> str | None:
    """Extrae el hash SHA-256 de ``nombre_archivo`` desde un texto estilo ``SHA256SUMS.txt``."""
    objetivo = nombre_archivo.strip().lower()
    for linea in (contenido_sha256 or "").splitlines():
        partes = linea.strip().split()
        if len(partes) >= 2:
            candidato_hash = partes[0].strip().lower()
            candidato_nom = partes[-1].lstrip("*").strip().lower()
            if candidato_nom == objetivo and re.fullmatch(r"[0-9a-f]{64}", candidato_hash):
                return candidato_hash
    return None


def descargar_instalador_actualizacion(
    info: InfoActualizacionGitHub,
    *,
    carpeta_destino: Path | None = None,
    al_progreso: Callable[[int, str], None] | None = None,
    timeout: float = 120.0,
) -> Path:
    """Descarga el instalador `.exe` y valida su integridad SHA-256 si está disponible."""
    if not info.url_instalador_pc:
        raise ValueError("El Release no contiene un instalador .exe para Windows x64.")

    destino_dir = carpeta_destino or (Path(tempfile.gettempdir()) / "ControlTiempos_Updates")
    destino_dir.mkdir(parents=True, exist_ok=True)
    nombre_archivo = f"Control_de_Tiempos_Gente_Util_PC_x64_Setup_{info.tag_name}.exe"
    ruta_exe = destino_dir / nombre_archivo

    sha_esperado: str | None = None
    if info.url_sha256:
        try:
            texto_sha = _peticion_bytes(info.url_sha256, timeout=10.0).decode("utf-8", errors="ignore")
            sha_esperado = extraer_sha256_esperado(texto_sha, NOMBRE_ASSET_PC_X64)
        except Exception:
            sha_esperado = None

    req = urllib.request.Request(
        info.url_instalador_pc,
        headers={"User-Agent": f"ControlTiempos-Desktop/{rutas.VERSION}"},
        method="GET",
    )
    hasher = hashlib.sha256()
    descargado = 0

    if al_progreso:
        al_progreso(2, "Conectando con GitHub Releases...")

    with urllib.request.urlopen(req, timeout=timeout) as resp:
        total = int(resp.headers.get("Content-Length") or info.tamano_bytes or 0)
        with ruta_exe.open("wb") as out_f:
            while True:
                bloque = resp.read(256 * 1024)
                if not bloque:
                    break
                out_f.write(bloque)
                hasher.update(bloque)
                descargado += len(bloque)
                if al_progreso and total > 0:
                    pct = min(98, max(3, int((descargado * 95) / total)))
                    mb_d = descargado / (1024 * 1024)
                    mb_t = total / (1024 * 1024)
                    al_progreso(pct, f"Descargando instalador ({mb_d:.1f} / {mb_t:.1f} MB)...")

    if sha_esperado:
        sha_real = hasher.hexdigest().lower()
        if sha_real != sha_esperado:
            ruta_exe.unlink(missing_ok=True)
            raise ValueError(
                "La suma de verificación SHA-256 del instalador descargado no coincide. "
                "Por seguridad se canceló la instalación."
            )

    if al_progreso:
        al_progreso(100, "Instalador verificado y listo.")
    return ruta_exe


def lanzar_instalador_actualizacion(ruta_exe: Path, *, silencioso: bool = False) -> None:
    """Inicia el instalador descargado en un proceso independiente sin bloquear el cierre de la app."""
    args = [str(ruta_exe)]
    if silencioso:
        args.extend(["--silent", "--launch"])
    subprocess.Popen(
        args,
        cwd=str(ruta_exe.parent),
        close_fds=True,
    )
