"""Pantalla de Recordatorios Programados con prioridades, cuenta regresiva y notificaciones nativas.

Integra todas las funciones de ``app_recordatorios`` con diseño Glassmorphism ejecutivo
adaptable a los 4 temas (incluyendo modo oscuro):
- Creación y edición de recordatorios con Título, Descripción, Fecha/Hora (con vista
  previa en vivo de cuánto tiempo falta y alerta si la hora ya pasó) y Prioridad (Alta, Media, Baja).
- Tarjetas KPI clicables en tiempo real (Pendientes, Para hoy, Prioridad Alta, Completados).
- Acceso directo en 1 clic a la configuración de sonido por notificación.
- Tarjetas visuales con barra semántica de prioridad, cuenta regresiva relativa,
  posposición rápida (+10m / +1h), Completar/Reabrir (con rearme automático), Editar y Eliminar.
"""

from __future__ import annotations

import os
from collections.abc import Callable
from datetime import datetime, timedelta
from pathlib import Path

from PySide6.QtCore import QDate, QDateTime, QTime, Qt
from PySide6.QtGui import QColor, QIcon, QMouseEvent, QPainter, QPixmap
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QDateTimeEdit,
    QFileDialog,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from data.db import BaseDatos
from data.enums import PrioridadRecordatorio, RecurrenciaRecordatorio
from data.models import RecordatorioProgramado
from data.tiempo import ahora
from services.recordatorios_programados import (
    ServicioRecordatoriosProgramados,
    describir_tiempo_relativo,
    etiqueta_recurrencia,
    formatear_fecha_hora_amigable,
    normalizar_dias_semana,
    normalizar_prioridad,
    normalizar_recurrencia,
    rutas_candidatas_db_legada,
)
from ui.iconos import configurar_boton, obtener_icono

_PALETA_PRIORIDAD: dict[str, dict[str, str]] = {
    PrioridadRecordatorio.ALTA.value: {
        "etiqueta": "Alta",
        "barra": "#EF4444",
        "bg": "#FEE2E2",
        "fg": "#B91C1C",
        "borde": "#FCA5A5",
        "dark_bg": "rgba(239, 68, 68, 0.20)",
        "dark_fg": "#FCA5A5",
        "dark_borde": "rgba(239, 68, 68, 0.45)",
    },
    PrioridadRecordatorio.MEDIA.value: {
        "etiqueta": "Media",
        "barra": "#F59E0B",
        "bg": "#FEF3C7",
        "fg": "#B45309",
        "borde": "#FCD34D",
        "dark_bg": "rgba(245, 158, 11, 0.20)",
        "dark_fg": "#FCD34D",
        "dark_borde": "rgba(245, 158, 11, 0.45)",
    },
    PrioridadRecordatorio.BAJA.value: {
        "etiqueta": "Baja",
        "barra": "#22C55E",
        "bg": "#DCFCE7",
        "fg": "#15803D",
        "borde": "#86EFAC",
        "dark_bg": "rgba(34, 197, 94, 0.20)",
        "dark_fg": "#86EFAC",
        "dark_borde": "rgba(34, 197, 94, 0.45)",
    },
}


def _es_tema_oscuro(widget: QWidget | None) -> bool:
    if widget is not None:
        win = widget.window()
        if getattr(win, "_tema_actual", None) == "oscuro":
            return True
    app = QApplication.instance()
    if app is not None and "#0B132B" in (app.styleSheet() or ""):
        return True
    return False


def _icono_punto_color(color_hex: str, tamano: int = 12) -> QIcon:
    pix = QPixmap(tamano * 2, tamano * 2)
    pix.fill(Qt.GlobalColor.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(color_hex))
    m = 3
    p.drawEllipse(m, m, tamano * 2 - 2 * m, tamano * 2 - 2 * m)
    p.end()
    return QIcon(pix)


class _TarjetaKPI(QFrame):
    """Indicador numérico clicable con estética Glassmorphism adaptable a modo oscuro."""

    def __init__(
        self,
        titulo: str,
        color_claro: str,
        color_oscuro: str,
        icono_nombre: str,
        *,
        al_clic: Callable[[], None] | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setProperty("card", True)
        self._color_claro = color_claro
        self._color_oscuro = color_oscuro
        self._icono_nombre = icono_nombre
        self._al_clic = al_clic
        if al_clic is not None:
            self.setCursor(Qt.CursorShape.PointingHandCursor)
            self.setToolTip(f"Filtrar vista por «{titulo}»")

        layout = QHBoxLayout(self)
        layout.setContentsMargins(10, 8, 10, 8)
        layout.setSpacing(10)

        self.lbl_ico = QLabel(self)
        self.lbl_ico.setFixedSize(34, 34)
        self.lbl_ico.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.lbl_ico)

        col = QVBoxLayout()
        col.setSpacing(1)
        self.lbl_valor = QLabel("0", self)
        self.lbl_titulo = QLabel(titulo, self)
        self.lbl_titulo.setObjectName("subtitulo")
        col.addWidget(self.lbl_valor)
        col.addWidget(self.lbl_titulo)
        layout.addLayout(col, 1)

        self.aplicar_colores(False)

    def aplicar_colores(self, oscuro: bool) -> None:
        acento = self._color_oscuro if oscuro else self._color_claro
        self.lbl_ico.setStyleSheet(
            f"background-color: rgba(148, 163, 184, 0.14); "
            f"border: 1px solid {acento}; border-radius: 9px;"
        )
        self.lbl_ico.setPixmap(
            obtener_icono(self._icono_nombre, color=acento, tamano=18).pixmap(18, 18)
        )
        self.lbl_valor.setStyleSheet(
            f"font-size: 19px; font-weight: 800; color: {acento}; background: transparent;"
        )

    def actualizar_valor(self, valor: int, oscuro: bool = False) -> None:
        self.lbl_valor.setText(str(valor))
        self.aplicar_colores(oscuro)

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton and self._al_clic is not None:
            self._al_clic()
            event.accept()
            return
        super().mousePressEvent(event)


class TarjetaRecordatorio(QFrame):
    """Tarjeta visual de un recordatorio programado con cuenta regresiva y acciones rápidas."""

    def __init__(
        self,
        rec: RecordatorioProgramado,
        *,
        referencia: datetime,
        oscuro: bool = False,
        al_completar: Callable[[int, bool], None],
        al_posponer: Callable[[int, int], None],
        al_iniciar_cronometro: Callable[[int], None] | None = None,
        al_editar: Callable[[int], None],
        al_eliminar: Callable[[int], None],
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.rec = rec
        self.setProperty("card", True)

        prio_canon = normalizar_prioridad(rec.prioridad)
        pal = _PALETA_PRIORIDAD.get(
            prio_canon, _PALETA_PRIORIDAD[PrioridadRecordatorio.ALTA.value]
        )
        color_barra = "#94A3B8" if rec.completado else pal["barra"]
        color_icono_sec = "#CBD5E1" if oscuro else "#334155"

        fila_raiz = QHBoxLayout(self)
        fila_raiz.setContentsMargins(6, 6, 8, 6)
        fila_raiz.setSpacing(12)

        barra = QFrame(self)
        barra.setFixedWidth(5)
        barra.setStyleSheet(f"background-color: {color_barra}; border-radius: 2px;")
        fila_raiz.addWidget(barra)

        col_cuerpo = QVBoxLayout()
        col_cuerpo.setSpacing(6)

        # 1. Fila superior: Título + Badges adaptativos
        fila_top = QHBoxLayout()
        fila_top.setSpacing(7)

        self.lbl_titulo = QLabel(rec.titulo, self)
        self.lbl_titulo.setWordWrap(True)
        if rec.completado:
            self.lbl_titulo.setStyleSheet(
                "font-size: 14px; font-weight: 600; color: #94A3B8; text-decoration: line-through; background: transparent;"
            )
        else:
            self.lbl_titulo.setStyleSheet(
                "font-size: 14px; font-weight: 700; background: transparent;"
            )
        fila_top.addWidget(self.lbl_titulo, 1)

        bg_p = pal["dark_bg"] if oscuro else pal["bg"]
        fg_p = pal["dark_fg"] if oscuro else pal["fg"]
        bd_p = pal["dark_borde"] if oscuro else pal["borde"]
        lbl_prio = QLabel(f"Prioridad {pal['etiqueta']}", self)
        lbl_prio.setStyleSheet(
            f"background-color: {bg_p}; color: {fg_p}; "
            f"border: 1px solid {bd_p}; border-radius: 6px; "
            f"padding: 2px 8px; font-size: 11px; font-weight: 700;"
        )
        fila_top.addWidget(lbl_prio)

        rec_canon = normalizar_recurrencia(getattr(rec, "recurrencia", None))
        if rec_canon != RecurrenciaRecordatorio.NINGUNA.value:
            lbl_rec = QLabel(etiqueta_recurrencia(rec_canon, getattr(rec, "dias_semana", None)), self)
            rec_css = (
                "background-color: rgba(139, 92, 246, 0.22); color: #C4B5FD; border: 1px solid rgba(139, 92, 246, 0.45);"
                if oscuro
                else "background-color: #F5F3FF; color: #6D28D9; border: 1px solid #DDD6FE;"
            )
            lbl_rec.setStyleSheet(
                f"{rec_css} border-radius: 6px; padding: 2px 8px; font-size: 11px; font-weight: 700;"
            )
            fila_top.addWidget(lbl_rec)

        txt_rel, cat_rel = describir_tiempo_relativo(rec.fecha_hora, referencia)
        if rec.completado:
            lbl_est = QLabel("Completado", self)
            est_css = (
                "background-color: rgba(148, 163, 184, 0.20); color: #CBD5E1; border: 1px solid rgba(148, 163, 184, 0.35);"
                if oscuro
                else "background-color: #E2E8F0; color: #334155; border: 1px solid #CBD5E1;"
            )
            lbl_est.setStyleSheet(
                f"{est_css} border-radius: 6px; padding: 2px 8px; font-size: 11px; font-weight: 700;"
            )
            fila_top.addWidget(lbl_est)
        elif rec.fecha_hora < referencia:
            pref = "Sonó" if rec.notificado else "Atrasado"
            lbl_est = QLabel(f"{pref} · {txt_rel}", self)
            est_css = (
                "background-color: rgba(239, 68, 68, 0.22); color: #FCA5A5; border: 1px solid rgba(239, 68, 68, 0.45);"
                if oscuro
                else "background-color: #FEF2F2; color: #DC2626; border: 1px solid #FECACA;"
            )
            lbl_est.setStyleSheet(
                f"{est_css} border-radius: 6px; padding: 2px 8px; font-size: 11px; font-weight: 700;"
            )
            fila_top.addWidget(lbl_est)
        else:
            lbl_est = QLabel(txt_rel, self)
            if cat_rel == "pronto":
                est_css = (
                    "background-color: rgba(245, 158, 11, 0.22); color: #FCD34D; border: 1px solid rgba(245, 158, 11, 0.45);"
                    if oscuro
                    else "background-color: #FEF3C7; color: #B45309; border: 1px solid #FCD34D;"
                )
            else:
                est_css = (
                    "background-color: rgba(59, 130, 246, 0.22); color: #93C5FD; border: 1px solid rgba(59, 130, 246, 0.45);"
                    if oscuro
                    else "background-color: #EFF6FF; color: #003D95; border: 1px solid #BFDBFE;"
                )
            lbl_est.setStyleSheet(
                f"{est_css} border-radius: 6px; padding: 2px 8px; font-size: 11px; font-weight: 700;"
            )
            fila_top.addWidget(lbl_est)

        col_cuerpo.addLayout(fila_top)

        # 2. Descripción opcional
        if rec.descripcion and rec.descripcion.strip():
            lbl_desc = QLabel(rec.descripcion.strip(), self)
            lbl_desc.setWordWrap(True)
            lbl_desc.setObjectName("subtitulo")
            lbl_desc.setStyleSheet("background: transparent;")
            col_cuerpo.addWidget(lbl_desc)

        # 3. Fila inferior: Fecha/Hora amigable + Acciones rápidas
        fila_inf = QHBoxLayout()
        fila_inf.setSpacing(6)

        lbl_ico_reloj = QLabel(self)
        lbl_ico_reloj.setFixedSize(16, 16)
        lbl_ico_reloj.setStyleSheet("background: transparent;")
        lbl_ico_reloj.setPixmap(obtener_icono("clock", color="#64748B", tamano=14).pixmap(14, 14))
        fila_inf.addWidget(lbl_ico_reloj)

        lbl_fecha = QLabel(
            f"Programado: {formatear_fecha_hora_amigable(rec.fecha_hora, referencia)}",
            self,
        )
        lbl_fecha.setObjectName("subtitulo")
        lbl_fecha.setStyleSheet("background: transparent; font-weight: 600;")
        fila_inf.addWidget(lbl_fecha)
        fila_inf.addStretch(1)

        if not rec.completado:
            if al_iniciar_cronometro is not None:
                self.btn_iniciar_cron = QPushButton("  Cronómetro", self)
                self.btn_iniciar_cron.setProperty("compact", True)
                self.btn_iniciar_cron.setToolTip(
                    "Crear actividad en Hoy con este recordatorio e iniciar el cronómetro ahora"
                )
                self.btn_iniciar_cron.setCursor(Qt.CursorShape.PointingHandCursor)
                configurar_boton(self.btn_iniciar_cron, "play", color="#FFFFFF", tamano=13)
                self.btn_iniciar_cron.clicked.connect(lambda: al_iniciar_cronometro(rec.id))
                fila_inf.addWidget(self.btn_iniciar_cron)

            self.btn_posponer_10 = QPushButton("+10m", self)
            self.btn_posponer_10.setProperty("rol", "secundario")
            self.btn_posponer_10.setProperty("compact", True)
            self.btn_posponer_10.setToolTip("Posponer 10 minutos")
            self.btn_posponer_10.setCursor(Qt.CursorShape.PointingHandCursor)
            self.btn_posponer_10.clicked.connect(lambda: al_posponer(rec.id, 10))
            fila_inf.addWidget(self.btn_posponer_10)

            self.btn_posponer_60 = QPushButton("+1h", self)
            self.btn_posponer_60.setProperty("rol", "secundario")
            self.btn_posponer_60.setProperty("compact", True)
            self.btn_posponer_60.setToolTip("Posponer 1 hora")
            self.btn_posponer_60.setCursor(Qt.CursorShape.PointingHandCursor)
            self.btn_posponer_60.clicked.connect(lambda: al_posponer(rec.id, 60))
            fila_inf.addWidget(self.btn_posponer_60)

        if rec.completado:
            self.btn_completar = QPushButton("  Reabrir", self)
            self.btn_completar.setProperty("rol", "secundario")
            self.btn_completar.setProperty("compact", True)
            configurar_boton(self.btn_completar, "refresh-cw", color=color_icono_sec, tamano=14)
            self.btn_completar.clicked.connect(lambda: al_completar(rec.id, False))
        else:
            self.btn_completar = QPushButton("  Completar", self)
            self.btn_completar.setProperty("rol", "exito")
            self.btn_completar.setProperty("compact", True)
            configurar_boton(self.btn_completar, "check", color="#FFFFFF", tamano=14)
            self.btn_completar.clicked.connect(lambda: al_completar(rec.id, True))

        self.btn_editar = QPushButton("  Editar", self)
        self.btn_editar.setProperty("rol", "secundario")
        self.btn_editar.setProperty("compact", True)
        configurar_boton(self.btn_editar, "edit", color=color_icono_sec, tamano=14)
        self.btn_editar.clicked.connect(lambda: al_editar(rec.id))

        self.btn_eliminar = QPushButton("  Eliminar", self)
        self.btn_eliminar.setProperty("rol", "peligro")
        self.btn_eliminar.setProperty("compact", True)
        configurar_boton(self.btn_eliminar, "trash-2", color="#FFFFFF", tamano=14)
        self.btn_eliminar.clicked.connect(lambda: al_eliminar(rec.id))

        for btn in (self.btn_completar, self.btn_editar, self.btn_eliminar):
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            fila_inf.addWidget(btn)

        col_cuerpo.addLayout(fila_inf)
        fila_raiz.addLayout(col_cuerpo, 1)


class PantallaRecordatorios(QWidget):
    """Pantalla integrada de Recordatorios Programados con diseño Glassmorphism."""

    def __init__(self, bd: BaseDatos, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.bd = bd
        self.id_en_edicion: int | None = None
        self.tarjetas_visibles: list[TarjetaRecordatorio] = []

        layout_ext = QVBoxLayout(self)
        layout_ext.setContentsMargins(24, 18, 24, 18)
        layout_ext.setSpacing(12)

        # Cabecera principal con acceso rápido a sonidos e importación
        fila_header = QHBoxLayout()
        fila_header.setSpacing(10)

        col_tit = QVBoxLayout()
        col_tit.setSpacing(3)
        lbl_tit = QLabel("Recordatorios Programados", self)
        lbl_tit.setObjectName("tituloPantalla")
        lbl_sub = QLabel(
            "Programa avisos por fecha, hora y prioridad (Alta, Media o Baja) con sonidos independientes.",
            self,
        )
        lbl_sub.setWordWrap(True)
        lbl_sub.setObjectName("subtitulo")
        col_tit.addWidget(lbl_tit)
        col_tit.addWidget(lbl_sub)
        fila_header.addLayout(col_tit, 1)

        self.btn_ir_sonidos = QPushButton("  Sonidos", self)
        self.btn_ir_sonidos.setProperty("rol", "secundario")
        self.btn_ir_sonidos.setProperty("compact", True)
        self.btn_ir_sonidos.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_ir_sonidos.setToolTip(
            "Configurar el tono y volumen de cada tipo de notificación"
        )
        configurar_boton(self.btn_ir_sonidos, "volume-2", color="#3B82F6", tamano=15)
        self.btn_ir_sonidos.clicked.connect(self._ir_a_sonidos_config)
        fila_header.addWidget(self.btn_ir_sonidos, 0, Qt.AlignmentFlag.AlignTop)

        self.btn_importar = QPushButton("  Importar .db", self)
        self.btn_importar.setProperty("rol", "secundario")
        self.btn_importar.setProperty("compact", True)
        self.btn_importar.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_importar.setToolTip(
            "Importar recordatorios desde un archivo recordatorios.db anterior"
        )
        configurar_boton(self.btn_importar, "database", color="#64748B", tamano=15)
        self.btn_importar.clicked.connect(self.accion_importar_db)
        fila_header.addWidget(self.btn_importar, 0, Qt.AlignmentFlag.AlignTop)

        layout_ext.addLayout(fila_header)

        # Área desplazable principal
        self.scroll = QScrollArea(self)
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.scroll.setStyleSheet(
            "QScrollArea, QScrollArea > QWidget > QWidget { background: transparent; border: none; }"
        )

        contenedor = QWidget(self.scroll)
        layout = QVBoxLayout(contenedor)
        layout.setContentsMargins(0, 0, 4, 8)
        layout.setSpacing(12)

        # 1. Fila de KPIs clicables
        fila_kpis = QHBoxLayout()
        fila_kpis.setSpacing(10)
        self.kpi_pendientes = _TarjetaKPI(
            "Pendientes",
            "#003D95",
            "#60A5FA",
            "bell-ring",
            al_clic=lambda: self._filtrar_rapido("pendientes", "todas"),
            parent=contenedor,
        )
        self.kpi_hoy = _TarjetaKPI(
            "Para hoy",
            "#0284C7",
            "#38BDF8",
            "calendar",
            al_clic=lambda: self._filtrar_rapido("hoy", "todas"),
            parent=contenedor,
        )
        self.kpi_alta = _TarjetaKPI(
            "Prioridad Alta",
            "#DC2626",
            "#F87171",
            "zap",
            al_clic=lambda: self._filtrar_rapido("pendientes", PrioridadRecordatorio.ALTA.value),
            parent=contenedor,
        )
        self.kpi_completados = _TarjetaKPI(
            "Completados",
            "#15803D",
            "#4ADE80",
            "check",
            al_clic=lambda: self._filtrar_rapido("completados", "todas"),
            parent=contenedor,
        )
        for kpi in (self.kpi_pendientes, self.kpi_hoy, self.kpi_alta, self.kpi_completados):
            fila_kpis.addWidget(kpi, 1)
        layout.addLayout(fila_kpis)

        # 2. Tarjeta de formulario (Alta y Edición)
        self.card_form = QFrame(contenedor)
        self.card_form.setProperty("card", True)
        col_form = QVBoxLayout(self.card_form)
        col_form.setSpacing(10)

        self.lbl_modo_form = QLabel("Nuevo recordatorio", self.card_form)
        self.lbl_modo_form.setStyleSheet("font-size: 14px; font-weight: 700; background: transparent;")
        col_form.addWidget(self.lbl_modo_form)

        form = QFormLayout()
        form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.ExpandingFieldsGrow)
        form.setSpacing(9)

        self.input_titulo = QLineEdit(self.card_form)
        self.input_titulo.setPlaceholderText(
            "Ej. Día del piloto, Enviar reporte mensual, Reunión de seguimiento..."
        )
        form.addRow("Título:", self.input_titulo)

        self.input_descripcion = QPlainTextEdit(self.card_form)
        self.input_descripcion.setPlaceholderText(
            "Descripción o notas opcionales que aparecerán en la notificación..."
        )
        self.input_descripcion.setMaximumHeight(58)
        form.addRow("Descripción:", self.input_descripcion)

        fila_fh_prio = QHBoxLayout()
        fila_fh_prio.setSpacing(10)

        self.input_fecha = QDateTimeEdit(self.card_form)
        self.input_fecha.setCalendarPopup(True)
        self.input_fecha.setDisplayFormat("dd/MM/yyyy hh:mm AP")
        self.input_fecha.setDateTime(QDateTime.currentDateTime().addSecs(1800))
        self.input_fecha.setMinimumWidth(195)
        self.input_fecha.dateTimeChanged.connect(self._actualizar_preview_fecha)
        fila_fh_prio.addWidget(self.input_fecha, 1)

        lbl_p = QLabel("Prioridad:", self.card_form)
        fila_fh_prio.addWidget(lbl_p)

        self.input_prioridad = QComboBox(self.card_form)
        self.input_prioridad.setMinimumWidth(135)
        for prio_enum in (
            PrioridadRecordatorio.ALTA,
            PrioridadRecordatorio.MEDIA,
            PrioridadRecordatorio.BAJA,
        ):
            pal = _PALETA_PRIORIDAD[prio_enum.value]
            self.input_prioridad.addItem(
                _icono_punto_color(pal["barra"]),
                pal["etiqueta"],
                prio_enum.value,
            )
        fila_fh_prio.addWidget(self.input_prioridad)

        lbl_rec_f = QLabel("Repetir:", self.card_form)
        fila_fh_prio.addWidget(lbl_rec_f)

        self.input_recurrencia = QComboBox(self.card_form)
        self.input_recurrencia.setMinimumWidth(160)
        for etq_r, cod_r in (
            ("Una sola vez", RecurrenciaRecordatorio.NINGUNA.value),
            ("Todos los días", RecurrenciaRecordatorio.DIARIA.value),
            ("Lunes a viernes", RecurrenciaRecordatorio.LABORALES.value),
            ("Semanal (días elegidos)", RecurrenciaRecordatorio.SEMANAL.value),
            ("Mensual", RecurrenciaRecordatorio.MENSUAL.value),
        ):
            self.input_recurrencia.addItem(etq_r, cod_r)
        self.input_recurrencia.currentIndexChanged.connect(self._actualizar_visibilidad_dias_semana)
        fila_fh_prio.addWidget(self.input_recurrencia)
        form.addRow("Fecha y hora:", fila_fh_prio)

        # Selector de días de la semana cuando la recurrencia es Semanal
        self.cont_dias_semana = QWidget(self.card_form)
        fila_dias_sem = QHBoxLayout(self.cont_dias_semana)
        fila_dias_sem.setContentsMargins(0, 0, 0, 0)
        fila_dias_sem.setSpacing(6)
        self.botones_dias_semana: list[QPushButton] = []
        for idx_dia, nom_dia in enumerate(("Lun", "Mar", "Mié", "Jue", "Vie", "Sáb", "Dom")):
            btn_d = QPushButton(nom_dia, self.cont_dias_semana)
            btn_d.setCheckable(True)
            btn_d.setProperty("chip", True)
            btn_d.setCursor(Qt.CursorShape.PointingHandCursor)
            btn_d.setChecked(idx_dia == ahora().weekday())
            self.botones_dias_semana.append(btn_d)
            fila_dias_sem.addWidget(btn_d)
        fila_dias_sem.addStretch(1)
        self.cont_dias_semana.setVisible(False)
        form.addRow("Días semanales:", self.cont_dias_semana)

        # Chips de ajuste rápido de fecha/hora
        fila_chips = QHBoxLayout()
        fila_chips.setSpacing(6)
        for texto_chip, fn_ajuste in (
            ("+5 min", lambda: self._ajustar_rapido_minutos(5)),
            ("+15 min", lambda: self._ajustar_rapido_minutos(15)),
            ("+30 min", lambda: self._ajustar_rapido_minutos(30)),
            ("+1 hora", lambda: self._ajustar_rapido_minutos(60)),
            ("Hoy 5:00 p. m.", self._ajustar_hoy_tarde),
            ("Mañana 8:00 a. m.", self._ajustar_manana_ocho),
        ):
            btn_c = QPushButton(texto_chip, self.card_form)
            btn_c.setProperty("chip", True)
            btn_c.setCursor(Qt.CursorShape.PointingHandCursor)
            btn_c.clicked.connect(fn_ajuste)
            fila_chips.addWidget(btn_c)
        fila_chips.addStretch(1)
        form.addRow("Atajos:", fila_chips)

        self.lbl_preview_fecha = QLabel("", self.card_form)
        self.lbl_preview_fecha.setWordWrap(True)
        form.addRow("", self.lbl_preview_fecha)

        col_form.addLayout(form)

        fila_acc_form = QHBoxLayout()
        fila_acc_form.setSpacing(10)

        self.boton_agregar = QPushButton("  Agregar recordatorio", self.card_form)
        self.boton_agregar.setCursor(Qt.CursorShape.PointingHandCursor)
        configurar_boton(self.boton_agregar, "plus", color="#FFFFFF", tamano=16)
        self.boton_agregar.clicked.connect(self.accion_agregar_o_guardar)
        fila_acc_form.addWidget(self.boton_agregar)

        self.boton_cancelar_edicion = QPushButton("  Cancelar edición", self.card_form)
        self.boton_cancelar_edicion.setProperty("rol", "secundario")
        self.boton_cancelar_edicion.setCursor(Qt.CursorShape.PointingHandCursor)
        configurar_boton(self.boton_cancelar_edicion, "x", color="#64748B", tamano=15)
        self.boton_cancelar_edicion.setVisible(False)
        self.boton_cancelar_edicion.clicked.connect(self.accion_cancelar_edicion)
        fila_acc_form.addWidget(self.boton_cancelar_edicion)

        fila_acc_form.addStretch(1)
        col_form.addLayout(fila_acc_form)
        layout.addWidget(self.card_form)

        # 3. Barra de búsqueda y filtros
        card_filtros = QFrame(contenedor)
        card_filtros.setProperty("card", True)
        fila_filtros = QHBoxLayout(card_filtros)
        fila_filtros.setContentsMargins(10, 6, 10, 6)
        fila_filtros.setSpacing(10)

        self.txt_buscar = QLineEdit(card_filtros)
        self.txt_buscar.setPlaceholderText("Buscar recordatorio por título o descripción...")
        self.txt_buscar.textChanged.connect(self.refrescar)
        fila_filtros.addWidget(self.txt_buscar, 2)

        self.combo_filtro_estado = QComboBox(card_filtros)
        self.combo_filtro_estado.addItem("Todos los estados", "todos")
        self.combo_filtro_estado.addItem("Solo pendientes", "pendientes")
        self.combo_filtro_estado.addItem("Para hoy", "hoy")
        self.combo_filtro_estado.addItem("Recurrentes", "recurrentes")
        self.combo_filtro_estado.addItem("Solo completados", "completados")
        self.combo_filtro_estado.currentIndexChanged.connect(self.refrescar)
        fila_filtros.addWidget(self.combo_filtro_estado, 1)

        self.combo_filtro_prioridad = QComboBox(card_filtros)
        self.combo_filtro_prioridad.addItem("Todas las prioridades", "todas")
        self.combo_filtro_prioridad.addItem("Prioridad Alta", PrioridadRecordatorio.ALTA.value)
        self.combo_filtro_prioridad.addItem("Prioridad Media", PrioridadRecordatorio.MEDIA.value)
        self.combo_filtro_prioridad.addItem("Prioridad Baja", PrioridadRecordatorio.BAJA.value)
        self.combo_filtro_prioridad.currentIndexChanged.connect(self.refrescar)
        fila_filtros.addWidget(self.combo_filtro_prioridad, 1)

        layout.addWidget(card_filtros)

        # 4. Contenedor dinámico de tarjetas de recordatorios
        self.contenedor_lista = QWidget(contenedor)
        self.layout_lista = QVBoxLayout(self.contenedor_lista)
        self.layout_lista.setContentsMargins(0, 0, 0, 0)
        self.layout_lista.setSpacing(10)
        layout.addWidget(self.contenedor_lista)
        layout.addStretch(1)

        self.scroll.setWidget(contenedor)
        layout_ext.addWidget(self.scroll, 1)

        self._actualizar_visibilidad_dias_semana()
        self._actualizar_preview_fecha()
        self.refrescar()

    def _actualizar_visibilidad_dias_semana(self) -> None:
        es_semanal = (
            str(self.input_recurrencia.currentData() or "")
            == RecurrenciaRecordatorio.SEMANAL.value
        )
        self.cont_dias_semana.setVisible(es_semanal)

    def _dias_semana_seleccionados(self) -> list[int]:
        seleccion = [i for i, b in enumerate(self.botones_dias_semana) if b.isChecked()]
        if not seleccion:
            seleccion = [self._fecha_py_seleccionada().weekday()]
        return seleccion

    # ------------------------------------------------------------------
    # Navegación, filtros rápidos y vista previa de fecha/hora
    # ------------------------------------------------------------------

    def _ir_a_sonidos_config(self) -> None:
        win = self.window()
        if hasattr(win, "abrir_configuracion_sonidos"):
            win.abrir_configuracion_sonidos()

    def _filtrar_rapido(self, estado: str, prioridad: str) -> None:
        self.combo_filtro_estado.blockSignals(True)
        self.combo_filtro_prioridad.blockSignals(True)
        idx_e = self.combo_filtro_estado.findData(estado)
        if idx_e >= 0:
            self.combo_filtro_estado.setCurrentIndex(idx_e)
        idx_p = self.combo_filtro_prioridad.findData(prioridad)
        if idx_p >= 0:
            self.combo_filtro_prioridad.setCurrentIndex(idx_p)
        self.combo_filtro_estado.blockSignals(False)
        self.combo_filtro_prioridad.blockSignals(False)
        self.refrescar()

    def _fecha_py_seleccionada(self) -> datetime:
        qdt = self.input_fecha.dateTime()
        qd = qdt.date()
        qt = qdt.time()
        return datetime(qd.year(), qd.month(), qd.day(), qt.hour(), qt.minute(), 0)

    def _actualizar_preview_fecha(self) -> None:
        fh = self._fecha_py_seleccionada()
        ref = ahora()
        oscuro = _es_tema_oscuro(self)
        amigable = formatear_fecha_hora_amigable(fh, ref)
        rel_txt, _ = describir_tiempo_relativo(fh, ref)
        es_pasado = (fh - ref).total_seconds() < -55

        if es_pasado:
            color = "#FCA5A5" if oscuro else "#DC2626"
            self.lbl_preview_fecha.setText(
                f"Atención: la hora elegida ({amigable}) ya pasó ({rel_txt}). Si lo guardas sonará de inmediato."
            )
            self.lbl_preview_fecha.setStyleSheet(
                f"color: {color}; font-size: 12px; font-weight: 700; background: transparent;"
            )
        else:
            color = "#93C5FD" if oscuro else "#003D95"
            self.lbl_preview_fecha.setText(f"Sonará: {amigable} ({rel_txt})")
            self.lbl_preview_fecha.setStyleSheet(
                f"color: {color}; font-size: 12px; font-weight: 600; background: transparent;"
            )

    def _ajustar_rapido_minutos(self, minutos: int) -> None:
        dt = ahora() + timedelta(minutes=minutos)
        self.input_fecha.setDateTime(
            QDateTime(
                QDate(dt.year, dt.month, dt.day),
                QTime(dt.hour, dt.minute, 0),
            )
        )

    def _ajustar_hoy_tarde(self) -> None:
        ref = ahora()
        dia = ref.date() if ref.hour < 17 else ref.date() + timedelta(days=1)
        self.input_fecha.setDateTime(
            QDateTime(QDate(dia.year, dia.month, dia.day), QTime(17, 0, 0))
        )

    def _ajustar_manana_ocho(self) -> None:
        manana = ahora().date() + timedelta(days=1)
        self.input_fecha.setDateTime(
            QDateTime(QDate(manana.year, manana.month, manana.day), QTime(8, 0, 0))
        )

    def _notificar_cambio_a_ventana(self) -> None:
        win = self.window()
        if hasattr(win, "actualizar_badge_recordatorios"):
            win.actualizar_badge_recordatorios()
        coord = getattr(win, "coordinador_recordatorios", None)
        if coord is not None and coord.timer.isActive():
            coord.verificar_ahora()

    # ------------------------------------------------------------------
    # Acciones CRUD
    # ------------------------------------------------------------------

    def accion_agregar_o_guardar(self) -> None:
        titulo = self.input_titulo.text().strip()
        if not titulo:
            QMessageBox.warning(self, "Falta información", "El título es obligatorio.")
            self.input_titulo.setFocus()
            return

        descripcion = self.input_descripcion.toPlainText().strip()
        fecha_py = self._fecha_py_seleccionada()
        ref = ahora()
        diff_seg = (fecha_py - ref).total_seconds()

        # Si el usuario eligió exactamente el minuto actual en curso, ajustar segundos para aviso puntual
        if -59 <= diff_seg <= 0 and fecha_py.strftime("%Y-%m-%d %H:%M") == ref.strftime("%Y-%m-%d %H:%M"):
            fecha_py = (ref + timedelta(seconds=2)).replace(microsecond=0)
        elif diff_seg < -60 and not os.environ.get("PYTEST_CURRENT_TEST"):
            es_offscreen = (
                QApplication.instance() is not None
                and QApplication.platformName().lower() == "offscreen"
            )
            if not es_offscreen:
                resp = QMessageBox.question(
                    self,
                    "Hora en el pasado",
                    "La fecha y hora seleccionadas ya pasaron.\n\n"
                    "¿Deseas guardarlo de todos modos para que el aviso suene inmediatamente?",
                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                )
                if resp != QMessageBox.StandardButton.Yes:
                    return

        prioridad = str(self.input_prioridad.currentData() or PrioridadRecordatorio.ALTA.value)
        recurrencia = str(
            self.input_recurrencia.currentData() or RecurrenciaRecordatorio.NINGUNA.value
        )
        dias_semana = (
            self._dias_semana_seleccionados()
            if recurrencia == RecurrenciaRecordatorio.SEMANAL.value
            else None
        )

        with self.bd.sesion() as s:
            srv = ServicioRecordatoriosProgramados(s)
            if self.id_en_edicion is None:
                srv.crear(
                    titulo=titulo,
                    fecha_hora=fecha_py,
                    prioridad=prioridad,
                    descripcion=descripcion,
                    recurrencia=recurrencia,
                    dias_semana=dias_semana,
                )
            else:
                srv.actualizar(
                    self.id_en_edicion,
                    titulo=titulo,
                    fecha_hora=fecha_py,
                    prioridad=prioridad,
                    descripcion=descripcion,
                    recurrencia=recurrencia,
                    dias_semana=dias_semana,
                )

        self.accion_cancelar_edicion()
        self.refrescar()
        self._notificar_cambio_a_ventana()

    def cargar_en_formulario(self, recordatorio_id: int) -> None:
        with self.bd.sesion() as s:
            rec = ServicioRecordatoriosProgramados(s).obtener(recordatorio_id)
            if rec is None:
                return
            titulo = rec.titulo
            desc = rec.descripcion or ""
            fh = rec.fecha_hora
            prio = normalizar_prioridad(rec.prioridad)
            recurrencia_actual = normalizar_recurrencia(rec.recurrencia)
            dias_actuales = normalizar_dias_semana(rec.dias_semana, fh)

        self.id_en_edicion = recordatorio_id
        self.lbl_modo_form.setText(f"Editando recordatorio: {titulo}")
        self.input_titulo.setText(titulo)
        self.input_descripcion.setPlainText(desc)
        self.input_fecha.setDateTime(
            QDateTime(
                QDate(fh.year, fh.month, fh.day),
                QTime(fh.hour, fh.minute, fh.second),
            )
        )
        idx = self.input_prioridad.findData(prio)
        if idx >= 0:
            self.input_prioridad.setCurrentIndex(idx)

        idx_rec = self.input_recurrencia.findData(recurrencia_actual)
        if idx_rec >= 0:
            self.input_recurrencia.setCurrentIndex(idx_rec)
        conjunto_dias = (
            {int(x) for x in dias_actuales.split(",")}
            if dias_actuales
            else {fh.weekday()}
        )
        for i, btn_d in enumerate(self.botones_dias_semana):
            btn_d.setChecked(i in conjunto_dias)
        self._actualizar_visibilidad_dias_semana()

        self.boton_agregar.setText("  Guardar cambios")
        configurar_boton(self.boton_agregar, "save", color="#FFFFFF", tamano=16)
        self.boton_cancelar_edicion.setVisible(True)
        self.scroll.verticalScrollBar().setValue(0)
        self.input_titulo.setFocus()

    def accion_cancelar_edicion(self) -> None:
        self.id_en_edicion = None
        self.lbl_modo_form.setText("Nuevo recordatorio")
        self.boton_agregar.setText("  Agregar recordatorio")
        configurar_boton(self.boton_agregar, "plus", color="#FFFFFF", tamano=16)
        self.boton_cancelar_edicion.setVisible(False)
        self._limpiar_formulario()

    def _limpiar_formulario(self) -> None:
        self.input_titulo.clear()
        self.input_descripcion.clear()
        self._ajustar_rapido_minutos(30)
        self.input_prioridad.setCurrentIndex(0)
        self.input_recurrencia.setCurrentIndex(0)
        hoy_wd = ahora().weekday()
        for i, btn_d in enumerate(self.botones_dias_semana):
            btn_d.setChecked(i == hoy_wd)
        self._actualizar_visibilidad_dias_semana()

    def accion_iniciar_cronometro(self, recordatorio_id: int) -> None:
        with self.bd.sesion() as s:
            ServicioRecordatoriosProgramados(s).convertir_en_actividad_en_curso(recordatorio_id)
        self.refrescar()
        self._notificar_cambio_a_ventana()
        win = self.window()
        if hasattr(win, "pantalla_hoy"):
            win.pantalla_hoy.refrescar()
        if hasattr(win, "navegar_a_pantalla"):
            win.navegar_a_pantalla("hoy")

    def accion_alternar_completado(self, recordatorio_id: int, completado: bool) -> None:
        with self.bd.sesion() as s:
            ServicioRecordatoriosProgramados(s).marcar_completado(recordatorio_id, completado)
        self.refrescar()
        self._notificar_cambio_a_ventana()

    def accion_posponer(self, recordatorio_id: int, minutos: int = 10) -> None:
        with self.bd.sesion() as s:
            ServicioRecordatoriosProgramados(s).posponer(recordatorio_id, minutos=minutos)
        self.refrescar()
        self._notificar_cambio_a_ventana()

    def accion_eliminar(self, recordatorio_id: int) -> None:
        resp = QMessageBox.question(
            self,
            "Confirmar eliminación",
            "¿Deseas eliminar este recordatorio definitivamente?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if resp != QMessageBox.StandardButton.Yes:
            return

        if self.id_en_edicion == recordatorio_id:
            self.accion_cancelar_edicion()

        with self.bd.sesion() as s:
            ServicioRecordatoriosProgramados(s).eliminar(recordatorio_id)
        self.refrescar()
        self._notificar_cambio_a_ventana()

    def accion_importar_db(self) -> None:
        dir_inicial = str(Path.home() / "Desktop")
        for cand in rutas_candidatas_db_legada():
            if cand.parent.is_dir():
                dir_inicial = str(cand.parent)
                break

        archivo, _ = QFileDialog.getOpenFileName(
            self,
            "Seleccionar base de datos de recordatorios",
            dir_inicial,
            "Base de datos SQLite (*.db *.sqlite *.sqlite3);;Todos los archivos (*.*)",
        )
        if not archivo:
            return

        with self.bd.sesion() as s:
            importados = ServicioRecordatoriosProgramados(s).importar_desde_sqlite(archivo)

        self.refrescar()
        self._notificar_cambio_a_ventana()
        if importados > 0:
            QMessageBox.information(
                self,
                "Importación completada",
                f"Se importaron {importados} recordatorio(s) nuevo(s) correctamente.",
            )
        else:
            QMessageBox.information(
                self,
                "Sin registros nuevos",
                "No se encontraron recordatorios nuevos por importar en ese archivo.",
            )

    # ------------------------------------------------------------------
    # Refresco visual
    # ------------------------------------------------------------------

    def refrescar(self) -> None:
        ref = ahora()
        oscuro = _es_tema_oscuro(self)

        # Evitar que una fecha por defecto vieja quede en el pasado si el formulario está limpio
        if self.id_en_edicion is None and not self.input_titulo.text().strip():
            if self._fecha_py_seleccionada() < ref:
                self._ajustar_rapido_minutos(30)
        self._actualizar_preview_fecha()

        est = str(self.combo_filtro_estado.currentData() or "todos")
        prio = str(self.combo_filtro_prioridad.currentData() or "todas")
        busq = self.txt_buscar.text().strip()

        with self.bd.sesion() as s:
            srv = ServicioRecordatoriosProgramados(s)
            kpis = srv.resumen_kpis(ref)
            items = srv.listar(
                filtro_estado=est,
                filtro_prioridad=prio,
                busqueda=busq,
            )

        self.kpi_pendientes.actualizar_valor(kpis["pendientes"], oscuro)
        self.kpi_hoy.actualizar_valor(kpis["para_hoy"], oscuro)
        self.kpi_alta.actualizar_valor(kpis["alta_pendientes"], oscuro)
        self.kpi_completados.actualizar_valor(kpis["completados"], oscuro)

        self.tarjetas_visibles.clear()
        while self.layout_lista.count():
            item = self.layout_lista.takeAt(0)
            w = item.widget()
            if w is not None:
                w.deleteLater()

        if not items:
            vacio = QFrame(self.contenedor_lista)
            vacio.setProperty("card", True)
            col_v = QVBoxLayout(vacio)
            col_v.setContentsMargins(20, 24, 20, 24)
            col_v.setSpacing(6)
            col_v.setAlignment(Qt.AlignmentFlag.AlignCenter)

            lbl_ico = QLabel(vacio)
            lbl_ico.setAlignment(Qt.AlignmentFlag.AlignCenter)
            lbl_ico.setStyleSheet("background: transparent;")
            lbl_ico.setPixmap(obtener_icono("bell", color="#94A3B8", tamano=28).pixmap(28, 28))
            col_v.addWidget(lbl_ico)

            lbl_v1 = QLabel("No hay recordatorios para mostrar", vacio)
            lbl_v1.setAlignment(Qt.AlignmentFlag.AlignCenter)
            lbl_v1.setStyleSheet("font-size: 14px; font-weight: 700; background: transparent;")
            col_v.addWidget(lbl_v1)

            lbl_v2 = QLabel(
                "Agrega un nuevo recordatorio arriba con su fecha, hora y prioridad para que la app te avise.",
                vacio,
            )
            lbl_v2.setWordWrap(True)
            lbl_v2.setAlignment(Qt.AlignmentFlag.AlignCenter)
            lbl_v2.setObjectName("subtitulo")
            lbl_v2.setStyleSheet("background: transparent;")
            col_v.addWidget(lbl_v2)

            self.layout_lista.addWidget(vacio)
            return

        for rec in items:
            tarjeta = TarjetaRecordatorio(
                rec,
                referencia=ref,
                oscuro=oscuro,
                al_completar=self.accion_alternar_completado,
                al_posponer=self.accion_posponer,
                al_iniciar_cronometro=self.accion_iniciar_cronometro,
                al_editar=self.cargar_en_formulario,
                al_eliminar=self.accion_eliminar,
                parent=self.contenedor_lista,
            )
            self.tarjetas_visibles.append(tarjeta)
            self.layout_lista.addWidget(tarjeta)
