"""Componentes visuales de la vista de Macro-tareas y Proyectos de Largo Plazo.

Incluye la tarjeta ejecutiva con indicador de Eficiencia de Flujo (Lead Time vs
Effort Time), diálogo modal de alta/edición y panel general con KPIs.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import date, datetime
import math

from PySide6.QtCore import QDate, QPoint, QRectF, QSize, Qt
from PySide6.QtGui import QBrush, QColor, QFont, QIcon, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QDateEdit,
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMenu,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from data.db import BaseDatos
from data.enums import EstadoProyecto, Prioridad, UnidadTiempo
from data.models import Categoria, MacroTarea, Solicitante
from data.repositorios.catalogos import RepoCategorias, RepoSolicitantes
from services.macrotareas import (
    ServicioMacroTareas,
    convertir_a_minutos,
    formatear_duracion_legible,
)
from ui.iconos import configurar_boton, obtener_icono


def _es_tema_oscuro_macro(widget: QWidget | None = None) -> bool:
    if widget is not None:
        win = widget.window()
        if getattr(win, "_tema_actual", None) == "oscuro":
            return True
    app = QApplication.instance()
    return bool(app is not None and "#0B132B" in (app.styleSheet() or ""))


class BarraEficienciaFlujo(QWidget):
    """Barra gráfica que ilustra la proporción de trabajo activo frente al tiempo en espera."""

    def __init__(self, pct_activo: float, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.pct_activo = max(1.0, min(100.0, pct_activo))
        self.setFixedHeight(10)
        self.setMinimumWidth(120)
        self.setToolTip(
            f"Eficiencia de Flujo: {self.pct_activo:.1f}% de esfuerzo activo / "
            f"{100.0 - self.pct_activo:.1f}% tiempo calendario en espera o pausas"
        )

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)

        w = float(self.width())
        h = float(self.height())
        r = h / 2.0

        # Fondo general (Tiempo en espera / calendario total)
        path_bg = QPainterPath()
        path_bg.addRoundedRect(QRectF(0, 0, w, h), r, r)
        p.fillPath(path_bg, QColor("#E2E8F0"))

        # Segmento activo (Effort time)
        w_activo = max(r * 2.0, w * (self.pct_activo / 100.0))
        path_act = QPainterPath()
        path_act.addRoundedRect(QRectF(0, 0, w_activo, h), r, r)

        color_barra = QColor("#059669") if self.pct_activo >= 25.0 else QColor("#0284C7")
        p.fillPath(path_act, color_barra)
        p.end()


class TarjetaMacroTarea(QFrame):
    """Tarjeta ejecutiva que resume una macro-tarea o proyecto de largo plazo."""

    def __init__(
        self,
        macro: MacroTarea,
        metricas: dict,
        *,
        al_editar: Callable[[int], None],
        al_eliminar: Callable[[int], None],
        al_cambiar_estado: Callable[[int, str], None],
        al_trabajar_hoy: Callable[[int], None],
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.macro = macro
        self.metricas = metricas
        oscuro = _es_tema_oscuro_macro(parent)

        # Color según estado adaptable a temas claros y oscuro
        if macro.estado == EstadoProyecto.COMPLETADO.value:
            borde_izq = "#059669"
            bg_card = "rgba(19, 29, 53, 0.86)" if oscuro else "#FFFFFF"
        elif macro.estado == EstadoProyecto.EN_PAUSA.value:
            borde_izq = "#D97706"
            bg_card = "rgba(28, 35, 58, 0.86)" if oscuro else "#FFFDF9"
        elif macro.estado == EstadoProyecto.CANCELADO.value:
            borde_izq = "#94A3B8"
            bg_card = "rgba(15, 23, 42, 0.65)" if oscuro else "#F8FAFC"
        else:
            borde_izq = "#3B82F6" if oscuro else "#003D95"
            bg_card = "rgba(19, 29, 53, 0.86)" if oscuro else "#FFFFFF"

        bd_card = "rgba(100, 116, 139, 0.42)" if oscuro else "#E2E8F0"
        self.setObjectName("tarjetaMacroTarea")
        self.setStyleSheet(
            f"QFrame#tarjetaMacroTarea {{ "
            f"  background-color: {bg_card}; "
            f"  border: 1px solid {bd_card}; "
            f"  border-left: 4.5px solid {borde_izq}; "
            f"  border-radius: 10px; "
            f"}} "
            f"QFrame#tarjetaMacroTarea:hover {{ "
            f"  border-color: #60A5FA; "
            f"  border-left: 4.5px solid {borde_izq}; "
            f"}}"
        )

        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 14, 16, 14)
        layout.setSpacing(10)

        # 1. Cabecera: Título + Badges de Estado y Prioridad
        fila_sup = QHBoxLayout()
        fila_sup.setSpacing(8)

        lbl_titulo = QLabel(macro.titulo, self)
        f_tit = lbl_titulo.font()
        f_tit.setPointSize(11)
        f_tit.setWeight(QFont.Weight.Bold)
        lbl_titulo.setFont(f_tit)
        lbl_titulo.setStyleSheet(
            f"color: {'#F1F5F9' if oscuro else '#0F172A'}; background: transparent; border: none;"
        )
        fila_sup.addWidget(lbl_titulo, 1)

        # Badge de Estado
        est_badges = {
            EstadoProyecto.EN_CURSO.value: ("🚀 En curso", "#EFF6FF", "#1D4ED8", "#BFDBFE"),
            EstadoProyecto.EN_PAUSA.value: ("⏸️ En pausa", "#FFFBEB", "#B45309", "#FDE68A"),
            EstadoProyecto.COMPLETADO.value: ("✅ Completado", "#ECFDF5", "#047857", "#A7F3D0"),
            EstadoProyecto.CANCELADO.value: ("⏹️ Cancelado", "#F1F5F9", "#475569", "#CBD5E1"),
        }
        texto_est, bg_est, c_est, bd_est = est_badges.get(
            macro.estado, ("En curso", "#EFF6FF", "#1D4ED8", "#BFDBFE")
        )
        lbl_est = QLabel(texto_est, self)
        lbl_est.setStyleSheet(
            f"background-color: {bg_est}; color: {c_est}; border: 1px solid {bd_est}; "
            f"border-radius: 9px; padding: 2px 9px; font-size: 10.5px; font-weight: 700;"
        )
        fila_sup.addWidget(lbl_est)

        if macro.prioridad == Prioridad.MAXIMA.value:
            lbl_prio = QLabel("🔥 Urgente", self)
            lbl_prio.setStyleSheet(
                "background-color: #FEF2F2; color: #DC2626; border: 1px solid #FECACA; "
                "border-radius: 9px; padding: 2px 8px; font-size: 10px; font-weight: 700;"
            )
            fila_sup.addWidget(lbl_prio)

        layout.addLayout(fila_sup)

        # 2. Fila de Metadatos (Responsable, Categoría, Solicitante)
        fila_meta = QHBoxLayout()
        fila_meta.setSpacing(8)

        if macro.responsable:
            lbl_resp = QLabel(f"👤 {macro.responsable}", self)
            lbl_resp.setStyleSheet(
                "background-color: #EEF2FF; color: #3730A3; border: 1px solid #C7D2FE; "
                "font-size: 10px; font-weight: 600; padding: 1px 7px; border-radius: 8px;"
            )
            fila_meta.addWidget(lbl_resp)

        if macro.categoria:
            c_cat = macro.categoria.color or "#003D95"
            lbl_cat = QLabel(f"🏷️ {macro.categoria.nombre}", self)
            lbl_cat.setStyleSheet(
                f"background-color: {c_cat}14; color: {c_cat}; border: 1px solid {c_cat}33; "
                f"font-size: 10px; font-weight: 600; padding: 1px 7px; border-radius: 8px;"
            )
            fila_meta.addWidget(lbl_cat)

        if macro.solicitante:
            lbl_sol = QLabel(f"🤝 Solicitado por: {macro.solicitante.nombre}", self)
            lbl_sol.setStyleSheet("color: #64748B; font-size: 10.5px; font-weight: 500; background: transparent; border: none;")
            fila_meta.addWidget(lbl_sol)

        fila_meta.addStretch()
        layout.addLayout(fila_meta)

        # 3. Cuadro comparativo: Lead Time vs. Effort Time
        box_tiempos = QFrame(self)
        box_tiempos.setObjectName("boxTiempos")
        bg_box = "rgba(15, 23, 42, 0.58)" if oscuro else "#F8FAFC"
        bd_box = "rgba(100, 116, 139, 0.35)" if oscuro else "#E2E8F0"
        box_tiempos.setStyleSheet(
            f"QFrame#boxTiempos {{ background-color: {bg_box}; border: 1px solid {bd_box}; border-radius: 8px; }} "
            "QFrame#boxTiempos QLabel { background: transparent; border: none; }"
        )
        lay_t = QHBoxLayout(box_tiempos)
        lay_t.setContentsMargins(14, 12, 14, 12)
        lay_t.setSpacing(16)

        col_cal = QVBoxLayout()
        col_cal.setSpacing(3)
        lbl_cal_tit = QLabel("TIEMPO CALENDARIO (LEAD TIME)", box_tiempos)
        lbl_cal_tit.setStyleSheet("color: #94A3B8; font-size: 9.5px; font-weight: 700; letter-spacing: 0.5px;")
        
        f_fin_txt = macro.fecha_fin.strftime("%d %b %Y") if macro.fecha_fin else "En desarrollo hoy"
        lbl_rango = QLabel(f"{macro.fecha_inicio.strftime('%d %b %Y')} → {f_fin_txt}", box_tiempos)
        lbl_rango.setStyleSheet(
            f"color: {'#E2E8F0' if oscuro else '#1E293B'}; font-size: 12px; font-weight: 700;"
        )
        
        lbl_dias_cal = QLabel(f"{metricas['dias_calendario']} días transcurridos", box_tiempos)
        lbl_dias_cal.setStyleSheet("color: #475569; font-size: 10.5px; font-style: italic;")
        
        col_cal.addWidget(lbl_cal_tit)
        col_cal.addWidget(lbl_rango)
        col_cal.addWidget(lbl_dias_cal)
        lay_t.addLayout(col_cal, 2)

        # Separador vertical
        sep = QFrame(box_tiempos)
        sep.setFrameShape(QFrame.Shape.VLine)
        sep.setStyleSheet("color: #CBD5E1;")
        lay_t.addWidget(sep)

        # Columna Esfuerzo Real (Effort Time)
        col_esf = QVBoxLayout()
        col_esf.setSpacing(3)
        lbl_esf_tit = QLabel("⏱ TRABAJO EFECTIVO (DEDICACIÓN REAL)", box_tiempos)
        lbl_esf_tit.setStyleSheet("color: #059669; font-size: 9.5px; font-weight: 700; letter-spacing: 0.5px;")
        
        lbl_esf_val = QLabel(metricas["texto_tiempo_dedicado"], box_tiempos)
        lbl_esf_val.setStyleSheet("color: #059669; font-size: 13.5px; font-weight: 800;")
        
        lbl_esf_detalle = QLabel(
            f"Equivalente a {metricas['horas_trabajadas']:.0f} horas laborales de esfuerzo real",
            box_tiempos,
        )
        lbl_esf_detalle.setStyleSheet("color: #475569; font-size: 10.5px;")
        
        col_esf.addWidget(lbl_esf_tit)
        col_esf.addWidget(lbl_esf_val)
        col_esf.addWidget(lbl_esf_detalle)
        lay_t.addLayout(col_esf, 2)

        # Columna Eficiencia de Flujo
        col_ef = QVBoxLayout()
        col_ef.setSpacing(5)
        lbl_ef_tit = QLabel("⚡ EFICIENCIA DE FLUJO", box_tiempos)
        lbl_ef_tit.setStyleSheet("color: #0284C7; font-size: 9.5px; font-weight: 700; letter-spacing: 0.5px;")
        
        barra = BarraEficienciaFlujo(metricas["eficiencia_flujo_pct"], box_tiempos)
        lbl_ef_num = QLabel(f"{metricas['eficiencia_flujo_pct']}% tiempo activo", box_tiempos)
        lbl_ef_num.setStyleSheet("color: #0284C7; font-size: 11px; font-weight: 700;")
        
        col_ef.addWidget(lbl_ef_tit)
        col_ef.addWidget(barra)
        col_ef.addWidget(lbl_ef_num)
        lay_t.addLayout(col_ef, 1)

        layout.addWidget(box_tiempos)

        # 4. Motivo de Espera / Pausas si existe
        if macro.motivo_espera:
            pildora_espera = QLabel(f"⏸️ Esperas / Pausas: {macro.motivo_espera}", self)
            pildora_espera.setWordWrap(True)
            pildora_espera.setStyleSheet(
                "background-color: #FFFBEB; color: #92400E; border: 1px solid #FDE68A; "
                "font-size: 10.5px; padding: 5px 10px; border-radius: 6px; font-style: italic;"
            )
            layout.addWidget(pildora_espera)

        if macro.descripcion:
            lbl_desc = QLabel(macro.descripcion, self)
            lbl_desc.setWordWrap(True)
            lbl_desc.setStyleSheet("color: #64748B; font-size: 11px; padding: 2px 0;")
            layout.addWidget(lbl_desc)

        # 5. Fila inferior de acciones
        fila_acc = QHBoxLayout()
        fila_acc.setSpacing(8)

        if macro.estado == EstadoProyecto.EN_CURSO.value:
            btn_trabajar = QPushButton(" ▶ Trabajar en esto hoy", self)
            btn_trabajar.setCursor(Qt.CursorShape.PointingHandCursor)
            btn_trabajar.setToolTip("Agregar un bloque de 2h a mi plan diario en Hoy · Cronómetro")
            btn_trabajar.setStyleSheet(
                "QPushButton { background-color: #EFF6FF; color: #003D95; border: 1px solid #BFDBFE; "
                "border-radius: 6px; font-size: 11px; font-weight: 700; padding: 4px 10px; } "
                "QPushButton:hover { background-color: #003D95; color: #FFFFFF; border-color: #003D95; }"
            )
            btn_trabajar.clicked.connect(lambda: al_trabajar_hoy(macro.id))
            fila_acc.addWidget(btn_trabajar)

        # Menú rápido para cambiar estado
        btn_cambiar_est = QPushButton("Cambiar estado ▾", self)
        btn_cambiar_est.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_cambiar_est.setStyleSheet(
            "QPushButton { background-color: #F8FAFC; border: 1px solid #CBD5E1; "
            "border-radius: 6px; font-size: 11px; font-weight: 500; color: #334155; padding: 4px 9px; } "
            "QPushButton:hover { background-color: #F1F5F9; border-color: #94A3B8; }"
        )
        menu_est = QMenu(btn_cambiar_est)
        menu_est.addAction("🚀 En curso", lambda: al_cambiar_estado(macro.id, EstadoProyecto.EN_CURSO.value))
        menu_est.addAction("⏸️ En pausa", lambda: al_cambiar_estado(macro.id, EstadoProyecto.EN_PAUSA.value))
        menu_est.addAction("✅ Completado", lambda: al_cambiar_estado(macro.id, EstadoProyecto.COMPLETADO.value))
        menu_est.addAction("⏹️ Cancelado", lambda: al_cambiar_estado(macro.id, EstadoProyecto.CANCELADO.value))
        btn_cambiar_est.setMenu(menu_est)
        fila_acc.addWidget(btn_cambiar_est)

        fila_acc.addStretch()

        btn_edit = QPushButton("Editar", self)
        btn_edit.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_edit.setStyleSheet(
            "QPushButton { background: transparent; border: 1px solid #CBD5E1; border-radius: 6px; "
            "padding: 4px 10px; font-size: 11px; color: #475569; font-weight: 500; } "
            "QPushButton:hover { background-color: #F1F5F9; color: #0F172A; }"
        )
        configurar_boton(btn_edit, "pencil", color="#475569", tamano=11)
        btn_edit.clicked.connect(lambda: al_editar(macro.id))
        fila_acc.addWidget(btn_edit)

        btn_del = QPushButton("Eliminar", self)
        btn_del.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_del.setStyleSheet(
            "QPushButton { background: transparent; border: 1px solid #FCA5A5; border-radius: 6px; "
            "padding: 4px 10px; font-size: 11px; color: #DC2626; font-weight: 500; } "
            "QPushButton:hover { background-color: #FEF2F2; }"
        )
        configurar_boton(btn_del, "trash", color="#DC2626", tamano=11)
        btn_del.clicked.connect(lambda: al_eliminar(macro.id))
        fila_acc.addWidget(btn_del)

        layout.addLayout(fila_acc)


class DialogoMacroTarea(QDialog):
    """Diálogo modal para crear o editar una macro-tarea o proyecto de largo plazo."""

    def __init__(
        self,
        bd: BaseDatos,
        *,
        macro: MacroTarea | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.bd = bd
        self.macro = macro

        self.setWindowTitle("Editar proyecto / macro-tarea" if macro else "Nuevo proyecto o macro-tarea")
        self.setMinimumWidth(540)
        oscuro = _es_tema_oscuro_macro(parent)
        if not oscuro:
            self.setStyleSheet(
                "QDialog { background-color: #FFFFFF; } "
                "QLabel { color: #0F172A; font-size: 12px; } "
                "QLineEdit, QComboBox, QDoubleSpinBox, QDateEdit, QTextEdit { "
                "  background-color: #F8FAFC; border: 1px solid #CBD5E1; border-radius: 6px; "
                "  padding: 6px 10px; font-size: 12px; color: #0F172A; "
                "} "
                "QLineEdit:focus, QComboBox:focus, QDoubleSpinBox:focus, QDateEdit:focus, QTextEdit:focus { "
                "  border-color: #003D95; background-color: #FFFFFF; "
                "}"
            )

        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 20, 22, 18)
        layout.setSpacing(14)

        # Encabezado con icono vectorial
        fila_cab = QHBoxLayout()
        fila_cab.setSpacing(12)
        lbl_icon = QLabel(self)
        lbl_icon.setFixedSize(40, 40)
        lbl_icon.setStyleSheet(
            "background-color: rgba(59, 130, 246, 0.14); border: 1px solid rgba(59, 130, 246, 0.35); border-radius: 10px;"
        )
        lbl_icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lbl_icon.setPixmap(obtener_icono("rocket", color="#3B82F6", tamano=20).pixmap(20, 20))

        col_tit = QVBoxLayout()
        col_tit.setSpacing(2)
        tit = QLabel("Proyecto / Macro-tarea de Largo Plazo", self)
        f_t = tit.font()
        f_t.setPointSize(13)
        f_t.setWeight(QFont.Weight.Bold)
        tit.setFont(f_t)
        tit.setStyleSheet("color: #003D95;")

        sub = QLabel(
            "Registra iniciativas de semanas o meses y mide el esfuerzo real vs tiempo calendario.",
            self,
        )
        sub.setStyleSheet("color: #64748B; font-size: 11px;")
        col_tit.addWidget(tit)
        col_tit.addWidget(sub)

        fila_cab.addWidget(lbl_icon)
        fila_cab.addLayout(col_tit, 1)
        layout.addLayout(fila_cab)

        # Formulario
        form = QFormLayout()
        form.setSpacing(10)
        form.setLabelAlignment(Qt.AlignmentFlag.AlignRight)

        # 1. Título
        self.txt_titulo = QLineEdit(self)
        self.txt_titulo.setPlaceholderText("Ej. Mejorar portafolio de servicios 2026")
        if macro:
            self.txt_titulo.setText(macro.titulo)
        form.addRow("Título *:", self.txt_titulo)

        # 2. Fechas: Inicio (encargo) y Fin (entrega)
        box_fechas = QWidget(self)
        lay_f = QHBoxLayout(box_fechas)
        lay_f.setContentsMargins(0, 0, 0, 0)
        lay_f.setSpacing(8)

        self.dt_inicio = QDateEdit(self)
        self.dt_inicio.setCalendarPopup(True)
        self.dt_inicio.setDisplayFormat("dd/MM/yyyy")
        if macro:
            self.dt_inicio.setDate(QDate(macro.fecha_inicio.year, macro.fecha_inicio.month, macro.fecha_inicio.day))
        else:
            self.dt_inicio.setDate(QDate.currentDate())
        lay_f.addWidget(self.dt_inicio)

        lbl_a = QLabel("hasta", box_fechas)
        lbl_a.setStyleSheet("color: #64748B; font-size: 11px;")
        lay_f.addWidget(lbl_a)

        self.chk_en_curso = QCheckBox("Aún en curso", box_fechas)
        self.dt_fin = QDateEdit(box_fechas)
        self.dt_fin.setCalendarPopup(True)
        self.dt_fin.setDisplayFormat("dd/MM/yyyy")

        if macro and macro.fecha_fin:
            self.dt_fin.setDate(QDate(macro.fecha_fin.year, macro.fecha_fin.month, macro.fecha_fin.day))
            self.chk_en_curso.setChecked(False)
        else:
            self.dt_fin.setDate(QDate.currentDate())
            self.chk_en_curso.setChecked(True if not macro else (macro.fecha_fin is None))

        self.dt_fin.setEnabled(not self.chk_en_curso.isChecked())
        self.chk_en_curso.toggled.connect(lambda c: self.dt_fin.setEnabled(not c))

        lay_f.addWidget(self.dt_fin)
        lay_f.addWidget(self.chk_en_curso)
        lay_f.addStretch()
        form.addRow("Lapso calendario *:", box_fechas)

        # 3. Tiempo trabajado estimado / real (Unidad + Cantidad)
        box_dedicacion = QWidget(self)
        lay_ded = QVBoxLayout(box_dedicacion)
        lay_ded.setContentsMargins(0, 0, 0, 0)
        lay_ded.setSpacing(4)

        fila_inputs_ded = QHBoxLayout()
        fila_inputs_ded.setSpacing(8)

        self.spin_valor = QDoubleSpinBox(box_dedicacion)
        self.spin_valor.setRange(0.0, 9999.0)
        self.spin_valor.setDecimals(1)
        self.spin_valor.setSingleStep(0.5)
        self.spin_valor.setValue(macro.valor_unidad if macro else 3.0)

        self.combo_unidad = QComboBox(box_dedicacion)
        self.combo_unidad.addItem("Semanas (40h/sem)", UnidadTiempo.SEMANAS.value)
        self.combo_unidad.addItem("Días laborales (8h/día)", UnidadTiempo.DIAS.value)
        self.combo_unidad.addItem("Horas efectivas", UnidadTiempo.HORAS.value)

        if macro:
            idx_u = self.combo_unidad.findData(macro.unidad_tiempo)
            if idx_u >= 0:
                self.combo_unidad.setCurrentIndex(idx_u)

        fila_inputs_ded.addWidget(self.spin_valor)
        fila_inputs_ded.addWidget(self.combo_unidad)
        fila_inputs_ded.addStretch()
        lay_ded.addLayout(fila_inputs_ded)

        self.lbl_conversion_est = QLabel(box_dedicacion)
        self.lbl_conversion_est.setStyleSheet("color: #059669; font-size: 11px; font-weight: 600;")
        lay_ded.addWidget(self.lbl_conversion_est)

        self.spin_valor.valueChanged.connect(self._actualizar_texto_conversion)
        self.combo_unidad.currentIndexChanged.connect(self._actualizar_texto_conversion)
        self._actualizar_texto_conversion()

        form.addRow("Dedicación real:", box_dedicacion)

        # 4. Responsable
        self.combo_resp = QComboBox(self)
        self.combo_resp.setEditable(True)
        self.combo_resp.lineEdit().setPlaceholderText("Nombre del responsable")
        with self.bd.sesion() as s:
            from services.planeacion import ServicioPlaneacion
            srv_p = ServicioPlaneacion(s)
            for r in srv_p.listar_responsables_conocidos():
                self.combo_resp.addItem(r)
        if macro and macro.responsable:
            self.combo_resp.setCurrentText(macro.responsable)
        form.addRow("Responsable:", self.combo_resp)

        # 5. Categoría y Solicitante
        box_cats = QWidget(self)
        lay_cats = QHBoxLayout(box_cats)
        lay_cats.setContentsMargins(0, 0, 0, 0)
        lay_cats.setSpacing(8)

        self.combo_cat = QComboBox(box_cats)
        self.combo_cat.addItem("— Sin categoría —", None)
        with self.bd.sesion() as s:
            repo_cat = RepoCategorias(s)
            for cat in repo_cat.listar_activas():
                self.combo_cat.addItem(f"🏷️ {cat.nombre}", cat.id)
        if macro and macro.categoria_id:
            idx_c = self.combo_cat.findData(macro.categoria_id)
            if idx_c >= 0:
                self.combo_cat.setCurrentIndex(idx_c)

        self.combo_sol = QComboBox(box_cats)
        self.combo_sol.addItem("— Solicitante opcional —", None)
        with self.bd.sesion() as s:
            repo_sol = RepoSolicitantes(s)
            for sol in repo_sol.listar_activos():
                self.combo_sol.addItem(f"👤 {sol.nombre}", sol.id)
        if macro and macro.solicitante_id:
            idx_s = self.combo_sol.findData(macro.solicitante_id)
            if idx_s >= 0:
                self.combo_sol.setCurrentIndex(idx_s)

        lay_cats.addWidget(self.combo_cat)
        lay_cats.addWidget(self.combo_sol)
        form.addRow("Categoría / Solicitante:", box_cats)

        # 6. Prioridad y Estado
        box_prio_est = QWidget(self)
        lay_pe = QHBoxLayout(box_prio_est)
        lay_pe.setContentsMargins(0, 0, 0, 0)
        lay_pe.setSpacing(8)

        self.combo_prio = QComboBox(box_prio_est)
        self.combo_prio.addItem("🔽 Baja", Prioridad.MINIMA.value)
        self.combo_prio.addItem("Normal", Prioridad.NORMAL.value)
        self.combo_prio.addItem("🔥 Urgente", Prioridad.MAXIMA.value)
        if macro:
            idx_p = self.combo_prio.findData(macro.prioridad)
            if idx_p >= 0:
                self.combo_prio.setCurrentIndex(idx_p)
        else:
            self.combo_prio.setCurrentIndex(1)

        self.combo_estado = QComboBox(box_prio_est)
        self.combo_estado.addItem("🚀 En curso", EstadoProyecto.EN_CURSO.value)
        self.combo_estado.addItem("⏸️ En pausa", EstadoProyecto.EN_PAUSA.value)
        self.combo_estado.addItem("✅ Completado", EstadoProyecto.COMPLETADO.value)
        self.combo_estado.addItem("⏹️ Cancelado", EstadoProyecto.CANCELADO.value)
        if macro:
            idx_e = self.combo_estado.findData(macro.estado)
            if idx_e >= 0:
                self.combo_estado.setCurrentIndex(idx_e)

        lay_pe.addWidget(self.combo_prio)
        lay_pe.addWidget(self.combo_estado)
        form.addRow("Prioridad / Estado:", box_prio_est)

        # 7. Motivo de espera
        self.txt_espera = QLineEdit(self)
        self.txt_espera.setPlaceholderText("Ej. Esperando aprobación de gerencia y fotos en alta")
        if macro and macro.motivo_espera:
            self.txt_espera.setText(macro.motivo_espera)
        form.addRow("Notas de espera / pausa:", self.txt_espera)

        # 8. Descripción / Notas
        self.txt_desc = QTextEdit(self)
        self.txt_desc.setPlaceholderText("Detalles de alcance, entregables o bitácora de la tarea...")
        self.txt_desc.setFixedHeight(60)
        if macro and macro.descripcion:
            self.txt_desc.setPlainText(macro.descripcion)
        form.addRow("Descripción:", self.txt_desc)

        layout.addLayout(form)

        # Botones aceptar / cancelar
        botones = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel,
            self,
        )
        botones.button(QDialogButtonBox.StandardButton.Ok).setText("Guardar proyecto")
        botones.button(QDialogButtonBox.StandardButton.Cancel).setText("Cancelar")
        botones.setStyleSheet(
            "QPushButton { border-radius: 6px; padding: 6px 14px; font-weight: 600; font-size: 11.5px; } "
            "QPushButton[text='Guardar proyecto'] { background-color: #003D95; color: #FFFFFF; border: none; } "
            "QPushButton[text='Guardar proyecto']:hover { background-color: #002D70; } "
            "QPushButton[text='Cancelar'] { background-color: #F1F5F9; color: #475569; border: 1px solid #CBD5E1; }"
        )
        botones.accepted.connect(self._validar_y_aceptar)
        botones.rejected.connect(self.reject)
        layout.addWidget(botones)

    def _actualizar_texto_conversion(self) -> None:
        val = self.spin_valor.value()
        unidad = self.combo_unidad.currentData()
        minutos = convertir_a_minutos(val, unidad)
        horas = minutos / 60.0
        dias_8h = horas / 8.0
        self.lbl_conversion_est.setText(
            f"≈ {horas:.0f} horas laborales efectivas ({dias_8h:.1f} días de trabajo de 8h)"
        )

    def _validar_y_aceptar(self) -> None:
        titulo = self.txt_titulo.text().strip()
        if not titulo:
            QMessageBox.warning(self, "Campo requerido", "El título del proyecto es obligatorio.")
            self.txt_titulo.setFocus()
            return
        if not self.chk_en_curso.isChecked():
            if self.dt_fin.date() < self.dt_inicio.date():
                QMessageBox.warning(
                    self,
                    "Fechas no válidas",
                    "La fecha de finalización no puede ser anterior a la fecha de inicio.",
                )
                self.dt_fin.setFocus()
                return
        self.accept()

    def obtener_datos(self) -> dict:
        q_ini = self.dt_inicio.date()
        f_ini = date(q_ini.year(), q_ini.month(), q_ini.day())
        f_fin = None
        if not self.chk_en_curso.isChecked():
            q_fin = self.dt_fin.date()
            f_fin = date(q_fin.year(), q_fin.month(), q_fin.day())

        return {
            "titulo": self.txt_titulo.text().strip(),
            "fecha_inicio": f_ini,
            "fecha_fin": f_fin,
            "valor_unidad": self.spin_valor.value(),
            "unidad_tiempo": self.combo_unidad.currentData(),
            "responsable": self.combo_resp.currentText().strip(),
            "categoria_id": self.combo_cat.currentData(),
            "solicitante_id": self.combo_sol.currentData(),
            "prioridad": self.combo_prio.currentData(),
            "estado": self.combo_estado.currentData(),
            "motivo_espera": self.txt_espera.text().strip() or None,
            "descripcion": self.txt_desc.toPlainText().strip() or None,
        }


class PanelMacroTareas(QWidget):
    """Panel visual completo de proyectos y macro-tareas de largo plazo."""

    def __init__(
        self,
        bd: BaseDatos,
        *,
        al_trabajar_en_hoy: Callable[[], None] | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.bd = bd
        self.al_trabajar_en_hoy = al_trabajar_en_hoy

        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 16, 18, 16)
        layout.setSpacing(14)

        # 1. Cabecera ejecutiva adaptable al tema
        card_cab = QFrame(self)
        card_cab.setProperty("card", True)
        lay_cab = QVBoxLayout(card_cab)
        lay_cab.setContentsMargins(16, 14, 16, 14)
        lay_cab.setSpacing(10)

        fila_sup = QHBoxLayout()
        fila_sup.setSpacing(12)

        col_t = QVBoxLayout()
        col_t.setSpacing(2)
        lbl_tit = QLabel("Proyectos & Macro-tareas de Largo Plazo", card_cab)
        f_t = lbl_tit.font()
        f_t.setPointSize(14)
        f_t.setWeight(QFont.Weight.Bold)
        lbl_tit.setFont(f_t)
        lbl_tit.setStyleSheet("background: transparent; border: none;")

        lbl_sub = QLabel(
            "Mide la diferencia real entre el tiempo calendario transcurrido (Lead Time) y las semanas/horas efectivamente trabajadas (Effort Time).",
            card_cab,
        )
        lbl_sub.setObjectName("subtitulo")
        lbl_sub.setStyleSheet("background: transparent; border: none;")
        col_t.addWidget(lbl_tit)
        col_t.addWidget(lbl_sub)
        fila_sup.addLayout(col_t, 1)

        self.btn_nueva = QPushButton("  Nuevo proyecto", card_cab)
        self.btn_nueva.setProperty("compact", True)
        self.btn_nueva.setCursor(Qt.CursorShape.PointingHandCursor)
        configurar_boton(self.btn_nueva, "plus", color="#FFFFFF", tamano=13)
        self.btn_nueva.clicked.connect(self.accion_nueva_macrotarea)
        fila_sup.addWidget(self.btn_nueva)
        lay_cab.addLayout(fila_sup)

        # 2. Controles de filtrado y KPIs
        fila_controles = QHBoxLayout()
        fila_controles.setSpacing(8)

        self.txt_buscar = QLineEdit(card_cab)
        self.txt_buscar.setPlaceholderText("Filtrar proyectos...")
        self.txt_buscar.setClearButtonEnabled(True)
        self.txt_buscar.setFixedWidth(180)
        self.txt_buscar.textChanged.connect(lambda _t: self.refrescar())
        fila_controles.addWidget(self.txt_buscar)

        self.combo_filtro_est = QComboBox(card_cab)
        self.combo_filtro_est.addItem("Todos los estados", "todas")
        self.combo_filtro_est.addItem("En curso", EstadoProyecto.EN_CURSO.value)
        self.combo_filtro_est.addItem("En pausa", EstadoProyecto.EN_PAUSA.value)
        self.combo_filtro_est.addItem("Completados", EstadoProyecto.COMPLETADO.value)
        self.combo_filtro_est.currentIndexChanged.connect(lambda _i: self.refrescar())
        fila_controles.addWidget(self.combo_filtro_est)

        self.combo_filtro_resp = QComboBox(card_cab)
        self.combo_filtro_resp.currentIndexChanged.connect(lambda _i: self.refrescar())
        fila_controles.addWidget(self.combo_filtro_resp)

        fila_controles.addStretch()

        # Chips de KPIs
        self.lbl_kpi_total = QLabel(card_cab)
        self.lbl_kpi_total.setStyleSheet(
            "background-color: #F1F5F9; color: #334155; border: 1px solid #CBD5E1; "
            "border-radius: 7px; padding: 3px 8px; font-size: 10.5px; font-weight: 600;"
        )
        self.lbl_kpi_horas = QLabel(card_cab)
        self.lbl_kpi_horas.setStyleSheet(
            "background-color: #ECFDF5; color: #047857; border: 1px solid #A7F3D0; "
            "border-radius: 7px; padding: 3px 8px; font-size: 10.5px; font-weight: 600;"
        )
        self.lbl_kpi_eficiencia = QLabel(card_cab)
        self.lbl_kpi_eficiencia.setStyleSheet(
            "background-color: #EFF6FF; color: #1D4ED8; border: 1px solid #BFDBFE; "
            "border-radius: 7px; padding: 3px 8px; font-size: 10.5px; font-weight: 600;"
        )
        fila_controles.addWidget(self.lbl_kpi_total)
        fila_controles.addWidget(self.lbl_kpi_horas)
        fila_controles.addWidget(self.lbl_kpi_eficiencia)

        lay_cab.addLayout(fila_controles)
        layout.addWidget(card_cab)

        # 3. Área de Scroll con lista vertical de tarjetas
        scroll = QScrollArea(self)
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setStyleSheet("background: transparent;")

        self.cont_lista = QWidget(scroll)
        self.lay_lista = QVBoxLayout(self.cont_lista)
        self.lay_lista.setContentsMargins(0, 4, 0, 8)
        self.lay_lista.setSpacing(12)
        self.lay_lista.setAlignment(Qt.AlignmentFlag.AlignTop)

        scroll.setWidget(self.cont_lista)
        layout.addWidget(scroll, 1)

    def refrescar(self) -> None:
        """Carga y actualiza todas las tarjetas y métricas en pantalla."""
        self._cargar_combo_responsables()

        # Limpiar tarjetas anteriores
        while self.lay_lista.count() > 0:
            item = self.lay_lista.takeAt(0)
            w = item.widget()
            if w:
                w.deleteLater()

        texto = self.txt_buscar.text().strip()
        estado = self.combo_filtro_est.currentData()
        resp = self.combo_filtro_resp.currentData()

        with self.bd.sesion() as s:
            srv = ServicioMacroTareas(s)
            macros = srv.listar(
                estado=estado,
                responsable=resp,
                texto_busqueda=texto,
            )

            total_proyectos = len(macros)
            total_horas = 0.0
            sum_eficiencias = 0.0

            if not macros:
                empty = QFrame(self.cont_lista)
                empty.setProperty("card", True)
                lay_e = QVBoxLayout(empty)
                lay_e.setAlignment(Qt.AlignmentFlag.AlignCenter)
                lay_e.setSpacing(8)

                ico_e = QLabel(empty)
                ico_e.setAlignment(Qt.AlignmentFlag.AlignCenter)
                ico_e.setStyleSheet("background: transparent;")
                ico_e.setPixmap(obtener_icono("rocket", color="#3B82F6", tamano=28).pixmap(28, 28))
                lbl_e1 = QLabel("No hay macro-tareas o proyectos registrados", empty)
                lbl_e1.setStyleSheet("font-size: 14px; font-weight: 700; background: transparent;")
                lbl_e1.setAlignment(Qt.AlignmentFlag.AlignCenter)

                lbl_e2 = QLabel(
                    "Agrega iniciativas de largo plazo para medir el tiempo calendario vs el esfuerzo real trabajado.",
                    empty,
                )
                lbl_e2.setObjectName("subtitulo")
                lbl_e2.setStyleSheet("background: transparent;")
                lbl_e2.setAlignment(Qt.AlignmentFlag.AlignCenter)

                btn_crear_primero = QPushButton("  Crear primer proyecto", empty)
                btn_crear_primero.setCursor(Qt.CursorShape.PointingHandCursor)
                configurar_boton(btn_crear_primero, "plus", color="#FFFFFF", tamano=14)
                btn_crear_primero.clicked.connect(self.accion_nueva_macrotarea)

                lay_e.addWidget(ico_e)
                lay_e.addWidget(lbl_e1)
                lay_e.addWidget(lbl_e2)
                lay_e.addWidget(btn_crear_primero, 0, Qt.AlignmentFlag.AlignCenter)

                self.lay_lista.addWidget(empty)
            else:
                for m in macros:
                    metricas = srv.calcular_metricas(m)
                    total_horas += metricas["horas_trabajadas"]
                    sum_eficiencias += metricas["eficiencia_flujo_pct"]

                    card = TarjetaMacroTarea(
                        m,
                        metricas,
                        al_editar=self.accion_editar_macrotarea,
                        al_eliminar=self.accion_eliminar_macrotarea,
                        al_cambiar_estado=self.accion_cambiar_estado,
                        al_trabajar_hoy=self.accion_trabajar_hoy,
                        parent=self.cont_lista,
                    )
                    self.lay_lista.addWidget(card)

            # Actualizar KPIs
            ef_prom = (sum_eficiencias / total_proyectos) if total_proyectos > 0 else 0.0
            self.lbl_kpi_total.setText(f"📁 Proyectos: {total_proyectos}")
            self.lbl_kpi_horas.setText(f"⏱️ Esfuerzo acumulado: {total_horas:.0f}h")
            self.lbl_kpi_eficiencia.setText(f"⚡ Eficiencia prom.: {ef_prom:.1f}%")

    def _cargar_combo_responsables(self) -> None:
        sel_ant = self.combo_filtro_resp.currentData()
        self.combo_filtro_resp.blockSignals(True)
        self.combo_filtro_resp.clear()
        self.combo_filtro_resp.addItem("👤 Todos los responsables", "")
        with self.bd.sesion() as s:
            from services.planeacion import ServicioPlaneacion
            srv_p = ServicioPlaneacion(s)
            for r in srv_p.listar_responsables_conocidos():
                self.combo_filtro_resp.addItem(f"👤 {r}", r)
        if sel_ant:
            idx = self.combo_filtro_resp.findData(sel_ant)
            if idx >= 0:
                self.combo_filtro_resp.setCurrentIndex(idx)
        self.combo_filtro_resp.blockSignals(False)

    def accion_nueva_macrotarea(self) -> None:
        dlg = DialogoMacroTarea(self.bd, parent=self)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            datos = dlg.obtener_datos()
            with self.bd.sesion() as s:
                srv = ServicioMacroTareas(s)
                srv.crear(
                    datos["titulo"],
                    fecha_inicio=datos["fecha_inicio"],
                    fecha_fin=datos["fecha_fin"],
                    valor_unidad=datos["valor_unidad"],
                    unidad_tiempo=datos["unidad_tiempo"],
                    responsable=datos["responsable"],
                    categoria_id=datos["categoria_id"],
                    solicitante_id=datos["solicitante_id"],
                    prioridad=datos["prioridad"],
                    estado=datos["estado"],
                    motivo_espera=datos["motivo_espera"],
                    descripcion=datos["descripcion"],
                )
            self.refrescar()

    def accion_editar_macrotarea(self, macro_id: int) -> None:
        with self.bd.sesion() as s:
            srv = ServicioMacroTareas(s)
            macro = srv.obtener(macro_id)
            if not macro:
                return
            dlg = DialogoMacroTarea(self.bd, macro=macro, parent=self)
            if dlg.exec() == QDialog.DialogCode.Accepted:
                datos = dlg.obtener_datos()
                srv.actualizar(
                    macro_id,
                    titulo=datos["titulo"],
                    fecha_inicio=datos["fecha_inicio"],
                    fecha_fin=datos["fecha_fin"],
                    valor_unidad=datos["valor_unidad"],
                    unidad_tiempo=datos["unidad_tiempo"],
                    responsable=datos["responsable"],
                    categoria_id=datos["categoria_id"],
                    solicitante_id=datos["solicitante_id"],
                    prioridad=datos["prioridad"],
                    estado=datos["estado"],
                    motivo_espera=datos["motivo_espera"],
                    descripcion=datos["descripcion"],
                )
        self.refrescar()

    def accion_eliminar_macrotarea(self, macro_id: int) -> None:
        resp = QMessageBox.question(
            self,
            "Confirmar eliminación",
            "¿Estás seguro de que deseas eliminar este proyecto o macro-tarea?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if resp == QMessageBox.StandardButton.Yes:
            with self.bd.sesion() as s:
                srv = ServicioMacroTareas(s)
                srv.eliminar(macro_id)
            self.refrescar()

    def accion_cambiar_estado(self, macro_id: int, nuevo_estado: str) -> None:
        with self.bd.sesion() as s:
            srv = ServicioMacroTareas(s)
            srv.cambiar_estado(macro_id, nuevo_estado)
        self.refrescar()

    def accion_trabajar_hoy(self, macro_id: int) -> None:
        with self.bd.sesion() as s:
            srv = ServicioMacroTareas(s)
            act = srv.vincular_actividad_a_hoy(macro_id)
            titulo = act.nombre
        QMessageBox.information(
            self,
            "Tarea agregada a Hoy",
            f"Se ha creado el bloque de trabajo:\n\n«{titulo}»\nen tu pantalla de Hoy · Cronómetro.",
        )
        if self.al_trabajar_en_hoy:
            self.al_trabajar_en_hoy()
        self.refrescar()

