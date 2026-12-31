"""Detector de inactividad de Windows + Temporizador de Bloques de Enfoque (Pomodoro).

1. ``DetectorInactividadWindows``:
   - Usa la API nativa ``GetLastInputInfo`` de ``user32.dll`` (cero dependencias externas,
     cero consumo de CPU).
   - Detecta cuándo el usuario supera ``umbral_minutos`` sin mover mouse ni teclado mientras
     hay una actividad en curso, y dispara un único evento exactamente **al regresar** al equipo
     para preguntar si desea descontar ese tiempo como pausa o mantenerlo en la actividad.
2. ``TemporizadorPomodoro``:
   - Bloques de enfoque opcionales (ej. ``25/5 min`` o ``50/10 min``) integrados con el
     cronómetro diario y con reacciones de **Utilín**.
"""

from __future__ import annotations

import ctypes
from dataclasses import dataclass
from datetime import datetime, timedelta
import sys

from sqlalchemy.orm import Session

from data.enums import TipoPausa
from data.models import Actividad, Pausa, SesionTiempo
from data.repositorios.jornadas import RepoJornadas
from data.tiempo import ahora
from services.cronometro import ServicioCronometro


class _LASTINPUTINFO(ctypes.Structure):
    _fields_ = [
        ("cbSize", ctypes.c_uint),
        ("dwTime", ctypes.c_uint),
    ]


def segundos_inactivo_windows() -> float:
    """Devuelve cuántos segundos lleva el usuario sin tocar teclado ni ratón en Windows."""
    if sys.platform != "win32":
        return 0.0
    try:
        lii = _LASTINPUTINFO()
        lii.cbSize = ctypes.sizeof(_LASTINPUTINFO)
        if not ctypes.windll.user32.GetLastInputInfo(ctypes.byref(lii)):
            return 0.0
        tick_actual = ctypes.windll.kernel32.GetTickCount() & 0xFFFFFFFF
        delta_ms = (tick_actual - lii.dwTime) & 0xFFFFFFFF
        return max(0.0, delta_ms / 1000.0)
    except Exception:
        return 0.0


@dataclass(frozen=True)
class EventoRegresoInactividad:
    minutos_ausente: int
    segundos_ausente: int
    inicio_ausencia: datetime
    fin_ausencia: datetime


class MonitorRegresoInactividad:
    """Máquina de estados que detecta una ausencia prolongada y avisa al volver al PC."""

    def __init__(self) -> None:
        self._en_ausencia: bool = False
        self._max_segundos_ausente: float = 0.0
        self._inicio_ausencia: datetime | None = None

    def reiniciar(self) -> None:
        self._en_ausencia = False
        self._max_segundos_ausente = 0.0
        self._inicio_ausencia = None

    def evaluar_tick(
        self,
        *,
        hay_actividad_activa: bool,
        habilitado: bool,
        umbral_minutos: int,
        segundos_idle: float | None = None,
        momento: datetime | None = None,
    ) -> EventoRegresoInactividad | None:
        if not habilitado or not hay_actividad_activa or umbral_minutos <= 0:
            self.reiniciar()
            return None

        instante = momento or ahora()
        idle = segundos_inactivo_windows() if segundos_idle is None else max(0.0, float(segundos_idle))
        umbral_seg = max(60.0, umbral_minutos * 60.0)

        if idle >= umbral_seg:
            if not self._en_ausencia:
                self._en_ausencia = True
                self._inicio_ausencia = instante - timedelta(seconds=idle)
            self._max_segundos_ausente = max(self._max_segundos_ausente, idle)
            return None

        # Si estaba en ausencia prolongada y ahora idle bajó (< 15 s), el usuario acaba de regresar
        if self._en_ausencia and idle < 15.0:
            seg_tot = int(round(self._max_segundos_ausente))
            mins = max(1, round(seg_tot / 60.0))
            ini = self._inicio_ausencia or (instante - timedelta(seconds=seg_tot))
            self.reiniciar()
            return EventoRegresoInactividad(
                minutos_ausente=mins,
                segundos_ausente=seg_tot,
                inicio_ausencia=ini,
                fin_ausencia=instante,
            )

        return None


def descontar_ausencia_como_pausa(
    sesion_bd: Session,
    actividad: Actividad,
    *,
    minutos_ausente: int,
    tipo_pausa: TipoPausa | str = TipoPausa.PERSONAL,
    motivo: str = "Ausencia detectada automáticamente",
    reanudar_actividad: bool = True,
    momento_actual: datetime | None = None,
) -> Pausa | None:
    """Recorta ``minutos_ausente`` de la sesión abierta, registra la Pausa y opcionalmente reanuda."""
    instante = momento_actual or ahora()
    cron = ServicioCronometro(sesion_bd)
    abierta: SesionTiempo | None = cron.sesion_abierta(actividad.id)
    if abierta is None:
        return None

    inicio_pausa = max(abierta.inicio, instante - timedelta(minutes=max(1, minutos_ausente)))
    cron._cerrar_sesion_activa(actividad, inicio_pausa)

    jornada = RepoJornadas(sesion_bd).obtener_o_crear(instante.date(), instante)
    tipo_enum = TipoPausa(tipo_pausa)
    pausa = Pausa(
        jornada_id=jornada.id,
        actividad=actividad,
        inicio=inicio_pausa,
        fin=instante if reanudar_actividad else None,
        motivo=motivo.strip() or None,
        tipo=tipo_enum.value,
        es_externa=(tipo_enum == TipoPausa.EXTERNA),
    )
    sesion_bd.add(pausa)

    if reanudar_actividad:
        actividad.estado = "pendiente"
        sesion_bd.flush()
        cron.iniciar(actividad, momento=instante)
    else:
        actividad.estado = "pausada"
        sesion_bd.flush()

    return pausa


@dataclass
class EstadoPomodoro:
    activo: bool = False
    fase: str = "enfoque"  # 'enfoque' | 'descanso'
    minutos_enfoque: int = 25
    minutos_descanso: int = 5
    segundos_restantes: int = 25 * 60
    ciclos_completados: int = 0


class GestorPomodoro:
    """Controlador ligero de bloques de enfoque Pomodoro (25/5 o 50/10 min)."""

    def __init__(self) -> None:
        self.estado = EstadoPomodoro()

    def iniciar(self, minutos_enfoque: int = 25, minutos_descanso: int = 5) -> EstadoPomodoro:
        self.estado.minutos_enfoque = max(1, int(minutos_enfoque))
        self.estado.minutos_descanso = max(1, int(minutos_descanso))
        self.estado.fase = "enfoque"
        self.estado.segundos_restantes = self.estado.minutos_enfoque * 60
        self.estado.activo = True
        return self.estado

    def detener(self) -> EstadoPomodoro:
        self.estado.activo = False
        self.estado.fase = "enfoque"
        self.estado.segundos_restantes = self.estado.minutos_enfoque * 60
        return self.estado

    def tick_un_segundo(self) -> str | None:
        """Avanza 1 segundo. Devuelve ``'fin_enfoque'`` o ``'fin_descanso'`` al cambiar de fase."""
        if not self.estado.activo:
            return None
        self.estado.segundos_restantes = max(0, self.estado.segundos_restantes - 1)
        if self.estado.segundos_restantes > 0:
            return None

        if self.estado.fase == "enfoque":
            self.estado.ciclos_completados += 1
            self.estado.fase = "descanso"
            self.estado.segundos_restantes = self.estado.minutos_descanso * 60
            return "fin_enfoque"

        self.estado.fase = "enfoque"
        self.estado.segundos_restantes = self.estado.minutos_enfoque * 60
        return "fin_descanso"

    def etiqueta_reloj(self) -> str:
        mins, segs = divmod(max(0, self.estado.segundos_restantes), 60)
        pref = "Enfoque" if self.estado.fase == "enfoque" else "Descanso"
        return f"{pref} {mins:02d}:{segs:02d}"
