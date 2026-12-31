"""Prepara y/o publica los instaladores únicos (PC x64 + Android Universal) en GitHub Releases.

1. Verifica ambos artefactos en ``C:\\Users\\Usuario\\Desktop\\Release_GitHub``:
   - ``Control_de_Tiempos_Gente_Util_PC_x64_Setup.exe`` (Instalador único Windows 64-bit, sin UAC)
   - ``Control_de_Tiempos_Gente_Util_Android_Universal.apk`` (APK único Android 5.0 Lollipop → Android 15)
2. Genera ``SHA256SUMS.txt`` y ``NOTAS_RELEASE_GITHUB.md`` listos para copiar/pegar en GitHub Releases.
3. Si se define la variable ``GITHUB_TOKEN`` y se pasa ``--publicar``, crea automáticamente el Release
   en ``https://github.com/Nano5402/APP-CONTROL-DE-TIEMPOS/releases`` y sube ambos archivos vía HTTPS API.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request

RAIZ = Path(__file__).resolve().parent.parent
if str(RAIZ / "src") not in sys.path:
    sys.path.insert(0, str(RAIZ / "src"))

from config import rutas  # noqa: E402

REPO_GITHUB = "Nano5402/APP-CONTROL-DE-TIEMPOS"
CARPETA_RELEASE_DEFAULT = Path.home() / "Desktop" / "Release_GitHub"


def sha256_archivo(ruta: Path) -> str:
    h = hashlib.sha256()
    with ruta.open("rb") as f:
        while bloque := f.read(1024 * 1024):
            h.update(bloque)
    return h.hexdigest()


def preparar_carpeta_release(carpeta: Path = CARPETA_RELEASE_DEFAULT) -> dict[str, Path]:
    carpeta.mkdir(parents=True, exist_ok=True)
    exe = carpeta / "Control_de_Tiempos_Gente_Util_PC_x64_Setup.exe"
    apk = carpeta / "Control_de_Tiempos_Gente_Util_Android_Universal.apk"

    archivos: list[Path] = [p for p in (exe, apk) if p.is_file()]
    lineas_sha: list[str] = []
    for p in archivos:
        digest = sha256_archivo(p)
        lineas_sha.append(f"{digest}  {p.name}")

    ruta_sha = carpeta / "SHA256SUMS.txt"
    ruta_sha.write_text("\n".join(lineas_sha) + ("\n" if lineas_sha else ""), encoding="utf-8")

    tam_exe = f"{exe.stat().st_size / (1024 * 1024):.1f} MB" if exe.is_file() else "pendiente"
    tam_apk = f"{apk.stat().st_size / 1024:.0f} KB" if apk.is_file() else "pendiente"

    notas = f"""# Control de Tiempos — Gente Útil v{rutas.VERSION}

Descarga directa de un **único archivo instalable** según tu dispositivo (no requiere instalar Python, dependencias externas ni permisos de administrador):

## Descargas Directas

### 1. PC Windows (64 bits — Windows 10 / Windows 11 x64)
- **Archivo:** `Control_de_Tiempos_Gente_Util_PC_x64_Setup.exe` ({tam_exe})
- **Instalación en 1 clic:** Ejecuta el archivo descargado. Instala la aplicación completa en tu perfil de usuario (`%LOCALAPPDATA%\\Programs\\ControlTiempos`), crea accesos directos en Escritorio y Menú Inicio, configura inicio opcional con Windows e incluye desinstalador integrado.
- **Incluye:** Cronómetro de jornada, Planeación semanal y Macro-tareas, Recordatorios programados con sonidos personalizables por prioridad, Reportes PDF vectoriales, Estadísticas, Temas corporativos/oscuros y asistente **Utilín (2.5D y 3D)**.

### 2. Teléfonos y Tablets Android (Universal: Android 5.0 hasta Android 15)
- **Archivo:** `Control_de_Tiempos_Gente_Util_Android_Universal.apk` ({tam_apk})
- **Compatibilidad ampliada:** Soporta desde **Android 5.0 Lollipop (API 21)**, 5.1, 6.0, 7.x, 8.x, 9, 10, 11, 12, 13, 14 y **Android 15** (firmado con esquemas `v1 + v2 + v3` y motor JS compatible con WebViews antiguos).
- **100 % Independiente y Offline:** Funciona sin conexión a internet ni enlace con el PC, con alarmas exactas nativas en segundo plano, sonidos configurables por notificación, acciones rápidas (`Completar` / `+10 min`) desde la barra de notificaciones y exportación de reportes/copias JSON.

---

## Verificación de Integridad (SHA-256)
```text
{chr(10).join(lineas_sha)}
```
"""
    ruta_notas = carpeta / "NOTAS_RELEASE_GITHUB.md"
    ruta_notas.write_text(notas, encoding="utf-8")
    return {"exe": exe, "apk": apk, "sha256": ruta_sha, "notas": ruta_notas}


def publicar_en_github_api(tag: str, token: str, carpeta: Path = CARPETA_RELEASE_DEFAULT) -> str:
    info = preparar_carpeta_release(carpeta)
    notas_md = info["notas"].read_text(encoding="utf-8")
    headers_base = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "ControlTiempos-ReleasePublisher",
    }

    # Crear u obtener Release para el tag indicado
    url_crear = f"https://api.github.com/repos/{REPO_GITHUB}/releases"
    payload = json.dumps(
        {
            "tag_name": tag,
            "name": f"Control de Tiempos — Gente Útil {tag}",
            "body": notas_md,
            "draft": False,
            "prerelease": False,
        }
    ).encode("utf-8")

    req = urllib.request.Request(
        url_crear,
        data=payload,
        headers={**headers_base, "Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            release = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as err:
        if err.code == 422:
            url_tag = f"https://api.github.com/repos/{REPO_GITHUB}/releases/tags/{tag}"
            req_get = urllib.request.Request(url_tag, headers=headers_base, method="GET")
            with urllib.request.urlopen(req_get, timeout=60) as resp:
                release = json.loads(resp.read().decode("utf-8"))
        else:
            raise

    upload_url_base = release["upload_url"].split("{", 1)[0]
    for clave, mime in (
        ("exe", "application/vnd.microsoft.portable-executable"),
        ("apk", "application/vnd.android.package-archive"),
        ("sha256", "text/plain"),
    ):
        archivo = info[clave]
        if not archivo.is_file():
            continue
        # Eliminar asset previo con el mismo nombre si existe
        for existente in release.get("assets", []):
            if existente.get("name") == archivo.name:
                del_req = urllib.request.Request(
                    existente["url"], headers=headers_base, method="DELETE"
                )
                urllib.request.urlopen(del_req, timeout=30).close()

        q = urllib.parse.urlencode({"name": archivo.name})
        up_url = f"{upload_url_base}?{q}"
        print(f"Subiendo {archivo.name} ({archivo.stat().st_size / (1024 * 1024):.2f} MB)...")
        datos = archivo.read_bytes()
        up_req = urllib.request.Request(
            up_url,
            data=datos,
            headers={
                **headers_base,
                "Content-Type": mime,
                "Content-Length": str(len(datos)),
            },
            method="POST",
        )
        with urllib.request.urlopen(up_req, timeout=900) as up_resp:
            up_resp.read()

    return str(release["html_url"])


def obtener_token_autenticado() -> str:
    """Obtiene GITHUB_TOKEN del entorno o del administrador de credenciales de Git en Windows."""
    env_tok = os.environ.get("GITHUB_TOKEN", "").strip()
    if env_tok:
        return env_tok
    try:
        proc = subprocess.run(
            ["git", "credential", "fill"],
            input="protocol=https\nhost=github.com\n\n",
            text=True,
            capture_output=True,
            check=True,
            timeout=15,
        )
        for linea in proc.stdout.splitlines():
            if linea.startswith("password="):
                return linea.split("=", 1)[1].strip()
    except Exception:
        pass
    return ""


def main() -> int:
    parser = argparse.ArgumentParser(description="Preparar o publicar GitHub Release")
    parser.add_argument("--tag", default=f"v{rutas.VERSION}", help="Etiqueta del release (ej. v1.3.0)")
    parser.add_argument("--carpeta", default=str(CARPETA_RELEASE_DEFAULT), help="Carpeta con los binarios")
    parser.add_argument("--publicar", action="store_true", help="Publicar vía API usando GITHUB_TOKEN o Git Credential Manager")
    args = parser.parse_args()

    carpeta = Path(args.carpeta)
    info = preparar_carpeta_release(carpeta)
    print(f"Notas y SHA256 generados en: {carpeta}")
    for k, p in info.items():
        print(f"  - {k}: {p} ({'OK' if p.is_file() else 'FALTA'})")

    if args.publicar:
        token = obtener_token_autenticado()
        if not token:
            print("ERROR: No se encontró sesión de GitHub ni GITHUB_TOKEN.", file=sys.stderr)
            return 1
        url = publicar_en_github_api(args.tag, token, carpeta)
        print(f"Release publicado exitosamente en: {url}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
