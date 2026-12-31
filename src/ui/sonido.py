"""Reproducción y personalización de sonidos de notificación (estilo teléfono) (RF-04).

Soluciona las limitaciones del viejo ``winsound.Beep`` y los cortes en audífonos Bluetooth:
- Incluye 6 tonos agradables estilo smartphone en formato WAV (44.1 kHz) con
  pre-activación extendida (190 ms) y doble frase armónica (~1.4–1.8 s) para que
  audífonos inalámbricos (ej. AirPods Pro) y parlantes reproduzcan siempre el aviso
  completo sin perder las primeras notas.
- Reproduce mediante ``PySide6.QtMultimedia`` (``QMediaPlayer`` + ``QAudioOutput``)
  detectando cambios dinámicos de dispositivo de audio en Windows, con respaldo
  automático a ``winsound.PlaySound`` si el backend multimedia falla.
- Permite configurar un sonido independiente para cada tipo de notificación
  (incluyendo Recordatorios Programados de prioridad Alta, Media y Baja) o subir
  archivos propios (``.mp3``, ``.wav``, ``.ogg``, ``.m4a``, ``.aac``, ``.flac``, ``.wma``).
"""

from __future__ import annotations

import math
import os
import re
import shutil
import struct
import sys
import wave
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from config import rutas

EXTENSIONES_AUDIO_SOPORTADAS: tuple[str, ...] = (
    ".mp3",
    ".wav",
    ".ogg",
    ".m4a",
    ".aac",
    ".flac",
    ".wma",
)

FILTRO_ARCHIVOS_AUDIO = (
    "Archivos de audio (*.mp3 *.wav *.ogg *.m4a *.aac *.flac *.wma);;"
    "Todos los archivos (*.*)"
)


@dataclass(frozen=True)
class DefinicionTono:
    codigo: str
    etiqueta: str
    descripcion: str
    notas: tuple[tuple[float, float, float], ...]  # (freq_hz, inicio_s, duracion_s)


TONOS_INTEGRADOS: tuple[DefinicionTono, ...] = (
    DefinicionTono(
        codigo="gotita",
        etiqueta="Gotita Cristalina (Predeterminado)",
        descripcion="Doble motivo limpio y fresco estilo marimba",
        notas=(
            (783.99, 0.00, 0.32),
            (1046.50, 0.15, 0.48),
            (783.99, 0.72, 0.30),
            (1174.66, 0.87, 0.55),
        ),
    ),
    DefinicionTono(
        codigo="acorde",
        etiqueta="Acorde Ejecutivo",
        descripcion="Arpegio ascendente cálido tipo teléfono moderno",
        notas=(
            (523.25, 0.00, 0.30),
            (659.25, 0.12, 0.34),
            (783.99, 0.24, 0.40),
            (1046.50, 0.36, 0.65),
            (1318.51, 0.78, 0.62),
        ),
    ),
    DefinicionTono(
        codigo="campana",
        etiqueta="Campana Suave",
        descripcion="Doble timbre cristalino con resonancia armónica",
        notas=(
            (880.00, 0.00, 0.78),
            (1318.51, 0.02, 0.66),
            (1046.50, 0.68, 0.86),
            (1567.98, 0.70, 0.72),
        ),
    ),
    DefinicionTono(
        codigo="pulso",
        etiqueta="Pulso Moderno",
        descripcion="Secuencia rítmica clara y discreta para oficina",
        notas=(
            (698.46, 0.00, 0.22),
            (698.46, 0.18, 0.22),
            (932.33, 0.36, 0.44),
            (698.46, 0.88, 0.22),
            (1046.50, 1.06, 0.48),
        ),
    ),
    DefinicionTono(
        codigo="alerta",
        etiqueta="Aviso Enérgico",
        descripcion="Llamado doble ideal para recordatorios de prioridad Alta",
        notas=(
            (987.77, 0.00, 0.20),
            (1174.66, 0.15, 0.20),
            (1318.51, 0.30, 0.34),
            (1318.51, 0.52, 0.40),
            (987.77, 1.00, 0.20),
            (1174.66, 1.15, 0.20),
            (1567.98, 1.30, 0.52),
        ),
    ),
    DefinicionTono(
        codigo="brisa",
        etiqueta="Brisa Zen",
        descripcion="Intervalos cálidos y relajados",
        notas=(
            (440.00, 0.00, 0.48),
            (554.37, 0.20, 0.60),
            (659.25, 0.68, 0.75),
        ),
    ),
)

CODIGO_SILENCIO = "silencio"

TONOS_DEFECTO_POR_CLAVE: dict[str, str] = {
    "aviso.tono.recordatorio_alta": "alerta",
    "aviso.tono.recordatorio_media": "acorde",
    "aviso.tono.recordatorio_baja": "gotita",
    "aviso.tono.continuidad": "gotita",
    "aviso.tono.repeticion": "alerta",
    "aviso.tono.alerta": "acorde",
    "aviso.tono.jornada": "campana",
}

_MAPA_INTEGRADOS: dict[str, DefinicionTono] = {t.codigo: t for t in TONOS_INTEGRADOS}
_DURACION_MINIMA_WAV_SEG = 1.25


def _escribir_wav_melodia(
    ruta_destino: Path,
    notas: tuple[tuple[float, float, float], ...],
    *,
    frecuencia_muestreo: int = 44100,
) -> Path:
    """Genera un archivo WAV PCM de 16 bits claro, armónico y amigable con Bluetooth."""
    ruta_destino.parent.mkdir(parents=True, exist_ok=True)
    # 190 ms de flujo suave para despertar audífonos Bluetooth (AirPods) antes de la primera nota
    preroll_s = 0.19
    duracion_melodia = max((ini + dur for _, ini, dur in notas), default=0.8)
    total_s = preroll_s + duracion_melodia + 0.06
    total_muestras = int(total_s * frecuencia_muestreo)

    muestras = [0.0] * total_muestras

    n_pre = int(preroll_s * frecuencia_muestreo)
    for i in range(n_pre):
        envolvente_pre = min(1.0, i / max(1, int(0.03 * frecuencia_muestreo)))
        muestras[i] += (
            0.004 * envolvente_pre * math.sin(2.0 * math.pi * 180.0 * (i / frecuencia_muestreo))
        )

    for freq, inicio_s, dur_s in notas:
        idx_ini = int((preroll_s + inicio_s) * frecuencia_muestreo)
        n_nota = int(dur_s * frecuencia_muestreo)
        n_ataque = max(1, int(0.010 * frecuencia_muestreo))
        for k in range(n_nota):
            idx = idx_ini + k
            if idx >= total_muestras:
                break
            t = k / frecuencia_muestreo
            ataque = min(1.0, k / n_ataque)
            decaimento = math.exp(-4.2 * (k / max(1, n_nota)))
            onda = (
                0.76 * math.sin(2.0 * math.pi * freq * t)
                + 0.19 * math.sin(2.0 * math.pi * (freq * 2.0) * t)
                + 0.05 * math.sin(2.0 * math.pi * (freq * 3.0) * t)
            )
            muestras[idx] += onda * ataque * decaimento

    pico = max((abs(m) for m in muestras), default=1.0)
    escala = (0.88 * 32767.0) / max(pico, 1e-6)
    pcm = bytearray()
    for m in muestras:
        val = max(-32767, min(32767, int(m * escala)))
        pcm.extend(struct.pack("<h", val))

    with wave.open(str(ruta_destino), "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(frecuencia_muestreo)
        wav.writeframes(bytes(pcm))
    return ruta_destino


def _wav_requiere_actualizacion(archivo: Path) -> bool:
    if not archivo.is_file():
        return True
    try:
        with wave.open(str(archivo), "rb") as w:
            fr = w.getframerate() or 44100
            dur = w.getnframes() / float(fr)
            return dur < _DURACION_MINIMA_WAV_SEG
    except Exception:
        return True


def asegurar_tonos_integrados() -> Path:
    """Garantiza que todos los archivos WAV integrados existan con duración óptima Bluetooth."""
    carpeta = rutas.carpeta_sonidos_integrados()
    try:
        carpeta.mkdir(parents=True, exist_ok=True)
    except Exception:
        carpeta = rutas.carpeta_datos() / "sonidos_base"
        carpeta.mkdir(parents=True, exist_ok=True)

    for tono in TONOS_INTEGRADOS:
        archivo = carpeta / f"{tono.codigo}.wav"
        if _wav_requiere_actualizacion(archivo):
            try:
                _escribir_wav_melodia(archivo, tono.notas)
            except Exception:
                # Si la carpeta de instalación es de solo lectura, usar caché en carpeta de datos
                carpeta_fallback = rutas.carpeta_datos() / "sonidos_base"
                carpeta_fallback.mkdir(parents=True, exist_ok=True)
                alt = carpeta_fallback / f"{tono.codigo}.wav"
                if _wav_requiere_actualizacion(alt):
                    try:
                        _escribir_wav_melodia(alt, tono.notas)
                    except Exception:
                        pass
                carpeta = carpeta_fallback
    return carpeta


def listar_sonidos_usuario() -> list[tuple[str, str]]:
    """Lista los tonos personalizados subidos por el usuario como ``(codigo, etiqueta)``."""
    carpeta = rutas.carpeta_sonidos_usuario()
    resultado: list[tuple[str, str]] = []
    if not carpeta.is_dir():
        return resultado
    for p in sorted(carpeta.iterdir(), key=lambda x: x.name.lower()):
        if p.is_file() and p.suffix.lower() in EXTENSIONES_AUDIO_SOPORTADAS:
            nombre_limpio = p.stem.replace("_", " ").replace("-", " ").strip()
            resultado.append((f"custom:{p.name}", f"Mi audio: {nombre_limpio or p.name}"))
    return resultado


def listar_catalogo_sonidos() -> list[tuple[str, str]]:
    """Retorna todo el catálogo seleccionable: integrados + personalizados + silencio."""
    items: list[tuple[str, str]] = [(t.codigo, t.etiqueta) for t in TONOS_INTEGRADOS]
    items.extend(listar_sonidos_usuario())
    items.append((CODIGO_SILENCIO, "Silencio (solo aviso visual)"))
    return items


def importar_sonido_personalizado(ruta_origen: str | Path) -> str:
    """Copia un archivo de audio del usuario a la carpeta segura de la app y devuelve su código."""
    origen = Path(ruta_origen)
    if not origen.is_file():
        raise FileNotFoundError(f"No se encontró el archivo de audio: {origen}")
    ext = origen.suffix.lower()
    if ext not in EXTENSIONES_AUDIO_SOPORTADAS:
        raise ValueError(
            f"Formato de audio no compatible ({ext}). Usa {', '.join(EXTENSIONES_AUDIO_SOPORTADAS)}."
        )

    carpeta = rutas.carpeta_sonidos_usuario()
    base_segura = re.sub(r"[^A-Za-z0-9._-]+", "_", origen.stem).strip("_") or "tono_personalizado"
    destino = carpeta / f"{base_segura}{ext}"

    if destino.exists() and destino.stat().st_size != origen.stat().st_size:
        contador = 1
        while destino.exists():
            destino = carpeta / f"{base_segura}_{contador}{ext}"
            contador += 1

    if not destino.exists() or destino.resolve() != origen.resolve():
        shutil.copy2(origen, destino)
    return f"custom:{destino.name}"


def eliminar_sonido_personalizado(codigo_tono: str) -> bool:
    """Elimina un archivo de tono personalizado importado por el usuario."""
    if not codigo_tono.startswith("custom:"):
        return False
    nombre = codigo_tono.removeprefix("custom:")
    objetivo = rutas.carpeta_sonidos_usuario() / nombre
    if objetivo.is_file():
        try:
            objetivo.unlink()
            return True
        except Exception:
            return False
    return False


def resolver_ruta_sonido(codigo_o_ruta: str | None) -> Path | None:
    """Resuelve el código configurado (``gotita``, ``custom:...`` o ruta directa) a un archivo real."""
    val = (codigo_o_ruta or "").strip() or "gotita"
    if val == CODIGO_SILENCIO:
        return None

    if val.startswith("custom:"):
        nombre = val.removeprefix("custom:")
        candidato = rutas.carpeta_sonidos_usuario() / nombre
        if candidato.is_file():
            return candidato
        val = "gotita"

    if val in _MAPA_INTEGRADOS:
        carpeta = asegurar_tonos_integrados()
        archivo = carpeta / f"{val}.wav"
        if archivo.is_file():
            return archivo
        respaldo = rutas.carpeta_datos() / "sonidos_cache" / f"{val}.wav"
        if _wav_requiere_actualizacion(respaldo):
            _escribir_wav_melodia(respaldo, _MAPA_INTEGRADOS[val].notas)
        return respaldo

    ruta_directa = Path(val)
    if ruta_directa.is_file():
        return ruta_directa

    carpeta = asegurar_tonos_integrados()
    archivo = carpeta / "gotita.wav"
    if archivo.is_file():
        return archivo
    return None


def clave_tono_para_aviso(tipo_aviso: Any, es_repeticion: bool = False) -> str:
    """Devuelve la clave de configuración del tono que corresponde a un aviso operativo."""
    if es_repeticion:
        return "aviso.tono.repeticion"
    nombre_tipo = getattr(tipo_aviso, "value", str(tipo_aviso or "")).lower()
    if nombre_tipo in ("finalizacion", "sin_actividad"):
        return "aviso.tono.alerta"
    if nombre_tipo in ("almuerzo", "salida"):
        return "aviso.tono.jornada"
    return "aviso.tono.continuidad"


def clave_tono_para_prioridad_recordatorio(prioridad: str | None) -> str:
    """Devuelve la clave de configuración del sonido para un Recordatorio Programado."""
    prio = (prioridad or "alta").strip().lower()
    if prio == "media":
        return "aviso.tono.recordatorio_media"
    if prio == "baja":
        return "aviso.tono.recordatorio_baja"
    return "aviso.tono.recordatorio_alta"


class _GestorAudio:
    """Gestiona la reproducción de audio en Windows con soporte de cambio de salida Bluetooth."""

    def __init__(self) -> None:
        self._player = None
        self._audio_output = None
        self._ultimo_device_id: bytes | None = None
        self._ultima_ruta_resuelta: str | None = None

    def _asegurar_reproductor(self) -> tuple[Any, Any] | tuple[None, None]:
        try:
            from PySide6.QtMultimedia import QAudioOutput, QMediaDevices, QMediaPlayer
            from PySide6.QtWidgets import QApplication
        except Exception:
            return None, None

        app = QApplication.instance()
        if app is None:
            return None, None

        dispositivo = QMediaDevices.defaultAudioOutput()
        if dispositivo.isNull():
            return None, None

        dev_id = bytes(dispositivo.id())
        if self._player is None or self._audio_output is None:
            self._audio_output = QAudioOutput(dispositivo, app)
            self._player = QMediaPlayer(app)
            self._player.setAudioOutput(self._audio_output)
            self._ultimo_device_id = dev_id
            self._ultima_ruta_resuelta = None
        elif dev_id != self._ultimo_device_id:
            # Si el usuario conectó o desconectó audífonos Bluetooth, recrear QAudioOutput limpio
            try:
                self._player.stop()
            except Exception:
                pass
            viejo_out = self._audio_output
            self._audio_output = QAudioOutput(dispositivo, app)
            self._player.setAudioOutput(self._audio_output)
            if viejo_out is not None:
                viejo_out.deleteLater()
            self._ultimo_device_id = dev_id
            self._ultima_ruta_resuelta = None

        return self._player, self._audio_output

    def reproducir(self, ruta: Path, *, volumen: int = 70, repeticiones: int = 1) -> bool:
        player, output = self._asegurar_reproductor()
        if player is None or output is None:
            return False

        try:
            from PySide6.QtCore import QUrl
            from PySide6.QtMultimedia import QMediaPlayer

            vol_norm = max(0.0, min(1.0, float(volumen) / 100.0))
            output.setVolume(vol_norm)

            ruta_str = str(ruta.resolve())
            url = QUrl.fromLocalFile(ruta_str)

            player.stop()
            if hasattr(player, "setLoops"):
                player.setLoops(max(1, int(repeticiones)))

            if self._ultima_ruta_resuelta != ruta_str or player.source() != url:
                player.setSource(url)
                self._ultima_ruta_resuelta = ruta_str
            else:
                player.setPosition(0)

            player.play()
            if player.error() != QMediaPlayer.Error.NoError:
                self._ultima_ruta_resuelta = None
                return False
            return True
        except Exception:
            self._ultima_ruta_resuelta = None
            return False

    def detener(self) -> None:
        try:
            if self._player is not None:
                self._player.stop()
        except Exception:
            pass


_GESTOR_AUDIO = _GestorAudio()
_ULTIMO_EVENTO_SONIDO: dict[str, Any] | None = None


def ultimo_sonido_emitido() -> dict[str, Any] | None:
    """Devuelve información del último sonido solicitado (útil para pruebas automatizadas)."""
    return _ULTIMO_EVENTO_SONIDO


def limpiar_registro_sonido() -> None:
    global _ULTIMO_EVENTO_SONIDO
    _ULTIMO_EVENTO_SONIDO = None


def detener_sonidos() -> None:
    """Detiene cualquier sonido en reproducción de forma segura."""
    _GESTOR_AUDIO.detener()
    try:
        if sys.platform == "win32":
            import winsound

            winsound.PlaySound(None, winsound.SND_PURGE)
    except Exception:
        pass


def reproducir_tono_aviso(
    *,
    habilitado: bool = True,
    es_repeticion: bool = False,
    tono: str | None = None,
    volumen: int = 70,
    repeticiones: int = 1,
) -> None:
    """Emite el sonido del recordatorio o vista previa con soporte multimedia y respaldo seguro."""
    global _ULTIMO_EVENTO_SONIDO

    if not habilitado:
        return

    tono_elegido = (tono or "").strip() or ("alerta" if es_repeticion else "gotita")
    if tono_elegido == CODIGO_SILENCIO:
        return

    ruta = resolver_ruta_sonido(tono_elegido)
    vol_seguro = max(0, min(100, int(volumen)))
    _ULTIMO_EVENTO_SONIDO = {
        "tono": tono_elegido,
        "ruta": str(ruta) if ruta else None,
        "volumen": vol_seguro,
        "es_repeticion": es_repeticion,
    }

    if vol_seguro == 0:
        return

    # En pruebas / entornos sin pantalla nunca reproducir audio físico por los parlantes
    if os.environ.get("QT_QPA_PLATFORM") == "offscreen" or os.environ.get("PYTEST_CURRENT_TEST"):
        return

    if ruta is not None and _GESTOR_AUDIO.reproducir(
        ruta, volumen=vol_seguro, repeticiones=max(1, int(repeticiones))
    ):
        return

    # Respaldo nativo en Windows para archivos WAV si QtMultimedia no pudo iniciar
    try:
        if sys.platform == "win32" and ruta is not None and ruta.suffix.lower() == ".wav":
            import winsound

            winsound.PlaySound(str(ruta), winsound.SND_FILENAME | winsound.SND_ASYNC)
            return
    except Exception:
        pass

    try:
        from PySide6.QtWidgets import QApplication

        QApplication.beep()
    except Exception:
        pass
