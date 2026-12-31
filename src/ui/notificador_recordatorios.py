"""Notificaciones nativas, iconos por prioridad y diálogo emergente para Recordatorios Programados.

Garantiza entrega confiable tanto sonora como visual en Windows 10/11:
1. Reproduce SIEMPRE el sonido configurado por el usuario para esa prioridad
   (``aviso.tono.recordatorio_alta`` / ``media`` / ``baja``, incluidos audios propios ``.mp3``/``.wav``)
   a través de ``QtMultimedia`` / ``winsound`` con el volumen elegido (0–100 %).
2. Publica notificación nativa de Windows (``winotify``, ``plyer`` o globo nativo
   de ``QSystemTrayIcon`` con el icono circular de color de la prioridad).
3. Muestra diálogo emergente al frente centrado en pantalla con acciones rápidas:
   **Marcar completado**, **Posponer** (con selector de minutos: 5m, 10m, 30m, 1h) y **Entendido**,
   deteniendo el sonido inmediatamente al responder.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Callable

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QFont, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSystemTrayIcon,
    QVBoxLayout,
    QWidget,
)

from config import rutas
from data.enums import PrioridadRecordatorio
from services.recordatorios_programados import (
    AlertaRecordatorioProgramado,
    formatear_fecha_hora_amigable,
)
from ui.iconos import configurar_boton, obtener_icono
from ui.sonido import detener_sonidos, reproducir_tono_aviso

log = logging.getLogger(__name__)

try:
    from winotify import Notification as _WinotifyNotification, audio as _winotify_audio

    WINOTIFY_DISPONIBLE = True
except ImportError:
    _WinotifyNotification = None
    _winotify_audio = None
    WINOTIFY_DISPONIBLE = False

try:
    from plyer import notification as _plyer_notification

    PLYER_DISPONIBLE = True
except ImportError:
    _plyer_notification = None
    PLYER_DISPONIBLE = False


_ESTILO_PRIORIDAD: dict[str, dict[str, str]] = {
    PrioridadRecordatorio.ALTA.value: {
        "color_circulo": "#E53935",
        "simbolo": "!",
        "badge_bg": "#FEE2E2",
        "badge_fg": "#B91C1C",
        "badge_borde": "#FCA5A5",
        "tono_interno": "alerta",
    },
    PrioridadRecordatorio.MEDIA.value: {
        "color_circulo": "#FFB300",
        "simbolo": "~",
        "badge_bg": "#FEF3C7",
        "badge_fg": "#B45309",
        "badge_borde": "#FCD34D",
        "tono_interno": "acorde",
    },
    PrioridadRecordatorio.BAJA.value: {
        "color_circulo": "#43A047",
        "simbolo": "OK",
        "badge_bg": "#DCFCE7",
        "badge_fg": "#15803D",
        "badge_borde": "#86EFAC",
        "tono_interno": "gotita",
    },
}


def asegurar_iconos_prioridad(carpeta_destino: Path | None = None) -> dict[str, str]:
    """Genera (si no existen) los iconos circulares PNG por prioridad y retorna sus rutas."""
    if QApplication.instance() is None:
        return {}

    destino = carpeta_destino or (rutas.carpeta_datos() / "iconos_recordatorios")
    destino.mkdir(parents=True, exist_ok=True)
    resultado: dict[str, str] = {}

    for prio, cfg in _ESTILO_PRIORIDAD.items():
        ruta_png = destino / f"icono_{prio}.png"
        resultado[prio] = str(ruta_png)
        if ruta_png.is_file():
            continue

        tam = 256
        pix = QPixmap(tam, tam)
        pix.fill(Qt.GlobalColor.transparent)

        p = QPainter(pix)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing)

        margen = 12
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(cfg["color_circulo"]))
        p.drawEllipse(margen, margen, tam - 2 * margen, tam - 2 * margen)

        simbolo = cfg["simbolo"]
        fuente = QFont("Montserrat", 84 if len(simbolo) <= 1 else 54)
        fuente.setWeight(QFont.Weight.ExtraBold)
        p.setFont(fuente)
        p.setPen(QColor("#FFFFFF"))
        p.drawText(pix.rect(), Qt.AlignmentFlag.AlignCenter, simbolo)
        p.end()

        try:
            pix.save(str(ruta_png), "PNG")
        except Exception as exc:
            log.warning("No se pudo guardar icono de prioridad %s: %s", prio, exc)

    return resultado


def enviar_notificacion_recordatorio(
    alerta: AlertaRecordatorioProgramado,
    *,
    bandeja: QSystemTrayIcon | None = None,
    sonido_habilitado: bool = True,
    tono: str | None = None,
    volumen: int = 75,
    rutas_iconos: dict[str, str] | None = None,
) -> str:
    """Reproduce el sonido personalizado del recordatorio y publica la notificación del sistema."""
    es_offscreen = (
        QApplication.instance() is not None
        and QApplication.platformName().lower() == "offscreen"
    )
    iconos = rutas_iconos if rutas_iconos is not None else asegurar_iconos_prioridad()
    ruta_icono = iconos.get(alerta.prioridad, "")

    cfg_prio = _ESTILO_PRIORIDAD.get(
        alerta.prioridad, _ESTILO_PRIORIDAD[PrioridadRecordatorio.ALTA.value]
    )
    tono_efectivo = (tono or "").strip() or cfg_prio["tono_interno"]
    es_alta = alerta.prioridad == PrioridadRecordatorio.ALTA.value

    # 1. Reproducir SIEMPRE mediante el motor multimedia propio para respetar el tono y volumen elegidos
    if sonido_habilitado:
        reproducir_tono_aviso(
            habilitado=True,
            es_repeticion=es_alta,
            tono=tono_efectivo,
            volumen=volumen,
            repeticiones=2 if es_alta else 1,
        )

    # 2. Notificación visual nativa de Windows
    if not es_offscreen and WINOTIFY_DISPONIBLE and _WinotifyNotification is not None:
        try:
            toast = _WinotifyNotification(
                app_id=rutas.NOMBRE_VISIBLE,
                title=alerta.encabezado,
                msg=alerta.mensaje,
                icon=ruta_icono,
                duration="long" if es_alta else "short",
            )
            if _winotify_audio is not None and hasattr(_winotify_audio, "Silent"):
                toast.set_audio(_winotify_audio.Silent, loop=False)
            toast.show()
            log.info("Recordatorio #%s notificado vía winotify.", alerta.recordatorio_id)
            return "winotify"
        except Exception as exc:
            log.warning("winotify falló, probando respaldo: %s", exc)

    if not es_offscreen and PLYER_DISPONIBLE and _plyer_notification is not None:
        try:
            _plyer_notification.notify(
                title=alerta.encabezado,
                message=alerta.mensaje,
                app_name=rutas.NOMBRE_VISIBLE,
                timeout=10,
            )
            log.info("Recordatorio #%s notificado vía plyer.", alerta.recordatorio_id)
            return "plyer"
        except Exception as exc:
            log.warning("plyer falló, usando bandeja del sistema: %s", exc)

    if bandeja is not None and bandeja.isSystemTrayAvailable():
        duracion_ms = 10_000 if es_alta else 7_000
        if ruta_icono and Path(ruta_icono).is_file():
            bandeja.showMessage(alerta.encabezado, alerta.mensaje, QIcon(ruta_icono), duracion_ms)
        else:
            icono_msg = (
                QSystemTrayIcon.MessageIcon.Warning
                if es_alta
                else QSystemTrayIcon.MessageIcon.Information
            )
            bandeja.showMessage(alerta.encabezado, alerta.mensaje, icono_msg, duracion_ms)
        log.info("Recordatorio #%s notificado vía bandeja del sistema.", alerta.recordatorio_id)
        return "bandeja"

    return "interno"


class DialogoAlertaRecordatorio(QDialog):
    """Ventana emergente moderna para avisar de un recordatorio vencido con acciones rápidas."""

    ACCION_ENTENDIDO = "entendido"
    ACCION_COMPLETAR = "completar"
    ACCION_POSPONER = "posponer"
    ACCION_CRONOMETRO = "cronometro"

    def __init__(
        self,
        alerta: AlertaRecordatorioProgramado,
        *,
        al_accion: Callable[[int, str, int], None] | Callable[[int, str], None] | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.alerta = alerta
        self.al_accion = al_accion
        self.accion_elegida: str = self.ACCION_ENTENDIDO
        self.minutos_posponer: int = 10

        self.setWindowTitle(f"Recordatorio · {alerta.etiqueta_prioridad}")
        self.setWindowFlags(self.windowFlags() | Qt.WindowType.WindowStaysOnTopHint)
        self.setMinimumWidth(510)

        cfg = _ESTILO_PRIORIDAD.get(
            alerta.prioridad, _ESTILO_PRIORIDAD[PrioridadRecordatorio.ALTA.value]
        )

        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 20, 22, 20)
        layout.setSpacing(14)

        # Cabecera con icono y badges
        fila_sup = QHBoxLayout()
        fila_sup.setSpacing(12)

        lbl_ico = QLabel(self)
        lbl_ico.setFixedSize(42, 42)
        lbl_ico.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lbl_ico.setStyleSheet(
            f"background-color: {cfg['badge_bg']}; "
            f"border: 1.5px solid {cfg['badge_borde']}; "
            f"border-radius: 11px;"
        )
        lbl_ico.setPixmap(
            obtener_icono("bell-ring", color=cfg["badge_fg"], tamano=22).pixmap(22, 22)
        )
        fila_sup.addWidget(lbl_ico)

        col_meta = QVBoxLayout()
        col_meta.setSpacing(4)

        fila_badges = QHBoxLayout()
        fila_badges.setSpacing(6)

        lbl_prio = QLabel(f"PRIORIDAD {alerta.etiqueta_prioridad.upper()}", self)
        lbl_prio.setStyleSheet(
            f"background-color: {cfg['badge_bg']}; color: {cfg['badge_fg']}; "
            f"border: 1px solid {cfg['badge_borde']}; border-radius: 6px; "
            f"padding: 2px 8px; font-size: 11px; font-weight: 700;"
        )
        fila_badges.addWidget(lbl_prio)

        if alerta.atrasado:
            lbl_atr = QLabel("ATRASADO", self)
            lbl_atr.setStyleSheet(
                "background-color: #FEF2F2; color: #DC2626; border: 1px solid #FECACA; "
                "border-radius: 6px; padding: 2px 8px; font-size: 11px; font-weight: 800;"
            )
            fila_badges.addWidget(lbl_atr)

        if getattr(alerta, "recurrencia", "ninguna") != "ninguna":
            lbl_rec = QLabel(alerta.etiqueta_recurrencia, self)
            lbl_rec.setStyleSheet(
                "background-color: #EFF6FF; color: #1D4ED8; border: 1px solid #BFDBFE; "
                "border-radius: 6px; padding: 2px 8px; font-size: 11px; font-weight: 700;"
            )
            fila_badges.addWidget(lbl_rec)

        fila_badges.addStretch(1)
        col_meta.addLayout(fila_badges)

        lbl_fecha = QLabel(
            f"Programado para: {formatear_fecha_hora_amigable(alerta.fecha_hora)}",
            self,
        )
        lbl_fecha.setObjectName("subtitulo")
        col_meta.addWidget(lbl_fecha)
        fila_sup.addLayout(col_meta, 1)
        layout.addLayout(fila_sup)

        # Tarjeta central con título y descripción
        tarjeta = QFrame(self)
        tarjeta.setProperty("card", True)
        col_card = QVBoxLayout(tarjeta)
        col_card.setContentsMargins(14, 12, 14, 12)
        col_card.setSpacing(6)

        self.lbl_titulo = QLabel(alerta.titulo, tarjeta)
        self.lbl_titulo.setWordWrap(True)
        self.lbl_titulo.setStyleSheet("font-size: 16px; font-weight: 700; background: transparent;")
        col_card.addWidget(self.lbl_titulo)

        texto_desc = alerta.descripcion or "Tienes este recordatorio pendiente."
        self.lbl_mensaje = QLabel(texto_desc, tarjeta)
        self.lbl_mensaje.setWordWrap(True)
        self.lbl_mensaje.setObjectName("subtitulo")
        self.lbl_mensaje.setStyleSheet("background: transparent;")
        col_card.addWidget(self.lbl_mensaje)

        layout.addWidget(tarjeta)

        # Botones de acción rápida + selector de tiempo para posponer
        fila_btns = QHBoxLayout()
        fila_btns.setSpacing(8)

        self.btn_completar = QPushButton("  Completar", self)
        self.btn_completar.setProperty("rol", "exito")
        self.btn_completar.setCursor(Qt.CursorShape.PointingHandCursor)
        configurar_boton(self.btn_completar, "check", color="#FFFFFF", tamano=15)
        self.btn_completar.clicked.connect(lambda: self._elegir(self.ACCION_COMPLETAR))

        self.btn_cronometro = QPushButton("  Iniciar cronómetro", self)
        self.btn_cronometro.setToolTip(
            "Convierte este recordatorio en una actividad de hoy y arranca el cronómetro"
        )
        self.btn_cronometro.setCursor(Qt.CursorShape.PointingHandCursor)
        configurar_boton(self.btn_cronometro, "play", color="#FFFFFF", tamano=14)
        self.btn_cronometro.clicked.connect(lambda: self._elegir(self.ACCION_CRONOMETRO))

        self.combo_posponer = QComboBox(self)
        for etq, mins in (
            ("5 min", 5),
            ("10 min", 10),
            ("30 min", 30),
            ("1 hora", 60),
            ("2 horas", 120),
        ):
            self.combo_posponer.addItem(etq, mins)
        self.combo_posponer.setCurrentIndex(1)  # 10 min por defecto

        self.btn_posponer = QPushButton("  Posponer", self)
        self.btn_posponer.setProperty("rol", "secundario")
        self.btn_posponer.setCursor(Qt.CursorShape.PointingHandCursor)
        configurar_boton(self.btn_posponer, "clock", color="#3B82F6", tamano=15)
        self.btn_posponer.clicked.connect(lambda: self._elegir(self.ACCION_POSPONER))

        self.btn_entendido = QPushButton("  Entendido", self)
        self.btn_entendido.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_entendido.setDefault(True)
        self.btn_entendido.clicked.connect(lambda: self._elegir(self.ACCION_ENTENDIDO))

        fila_btns.addWidget(self.btn_completar)
        fila_btns.addWidget(self.btn_cronometro)
        fila_btns.addWidget(self.combo_posponer)
        fila_btns.addWidget(self.btn_posponer)
        fila_btns.addStretch(1)
        fila_btns.addWidget(self.btn_entendido)
        layout.addLayout(fila_btns)

    def showEvent(self, event) -> None:
        super().showEvent(event)
        try:
            pantalla = QApplication.primaryScreen()
            if pantalla is not None and self.parentWidget() is None:
                geo = pantalla.availableGeometry()
                self.adjustSize()
                self.move(
                    geo.center().x() - self.width() // 2,
                    geo.center().y() - self.height() // 2,
                )
        except Exception:
            pass

    def _elegir(self, accion: str) -> None:
        detener_sonidos()
        self.accion_elegida = accion
        self.minutos_posponer = int(self.combo_posponer.currentData() or 10)
        if self.al_accion is not None:
            try:
                self.al_accion(self.alerta.recordatorio_id, accion, self.minutos_posponer)  # type: ignore[call-arg]
            except TypeError:
                self.al_accion(self.alerta.recordatorio_id, accion)  # type: ignore[call-arg]
        self.accept()

    def reject(self) -> None:
        detener_sonidos()
        super().reject()
