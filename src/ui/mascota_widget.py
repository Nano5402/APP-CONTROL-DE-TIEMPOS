"""Mascota de escritorio «UTILÍN» en 3D ultra-pulida con físicas fluidas.

Muestra la imagen 3D original de Utilín con su máxima nitidez y textura de felpa,
combinada con:
- Flotación y levitación continua (bobbing suave).
- Respiración elástica orgánica (squash & stretch sutil).
- Física de inercia e inclinación en vuelo al arrastrar por la pantalla.
- Rebote elástico (hop) de respuesta táctil al hacer clic.
- Sombra elíptica 3D dinámica en el suelo que reacciona a la altura.
- Globo de texto cómic vectorial con colita apuntando a su cabeza.
- Arrastre libre universal y restauración instantánea con doble clic.
"""

from __future__ import annotations

import math
import random
from collections.abc import Callable
from typing import Any

from PySide6.QtCore import (
    QEvent,
    QObject,
    QPoint,
    QPointF,
    QRectF,
    QSize,
    Qt,
    QThread,
    QTimer,
    Signal,
)
from PySide6.QtGui import (
    QColor,
    QCursor,
    QFont,
    QLinearGradient,
    QMouseEvent,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QRadialGradient,
    QTransform,
)
from PySide6.QtWidgets import (
    QApplication,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMenu,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from config import rutas
from ui.iconos import configurar_boton, obtener_icono
from ui.mini_widget import formatear_reloj_hms
from ui.motor_3d_utilin import renderizar_utilin_3d


class HiloConsultaIA(QThread):
    """Hilo secundario para no bloquear la interfaz gráfica al consultar a la IA."""

    respuesta_lista = Signal(object)

    def __init__(self, srv_ia: Any, mensaje: str, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self.srv_ia = srv_ia
        self.mensaje = mensaje

    def run(self) -> None:
        try:
            res = self.srv_ia.consultar(self.mensaje)
            self.respuesta_lista.emit(res)
        except Exception as e:
            from services.ia_utilin import RespuestaUtilin

            self.respuesta_lista.emit(RespuestaUtilin(mensaje=f"Lo siento, ocurrió un error: {e}"))


class GloboTextoWidget(QWidget):
    """Globo de diálogo tipo cómic vectorial moderno con cuerpo redondeado, sombra y chat IA."""

    _ancho_compacto: int = 300
    _ancho_expandido: int = 330

    def __init__(
        self,
        parent: QWidget | None = None,
        al_cerrar: Callable[[], None] | None = None,
        al_pausar: Callable[[], None] | None = None,
        al_enviar_chat: Callable[[str], None] | None = None,
    ) -> None:
        super().__init__(parent)
        self.al_cerrar = al_cerrar
        self.al_pausar = al_pausar
        self.al_enviar_chat = al_enviar_chat
        self._modo_chat: bool = False
        self._modo_respuesta_ia: bool = False
        self._ultimo_mensaje_ia: str = ""

        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setFixedWidth(self._ancho_compacto)

        self.layout_globo = QVBoxLayout(self)
        self.layout_globo.setContentsMargins(14, 9, 14, 22)
        self.layout_globo.setSpacing(4)
        self.layout_globo.setAlignment(Qt.AlignmentFlag.AlignCenter)

        # Fila superior: Cabecera con Reloj / Título y controles
        self.fila_cabecera = QHBoxLayout()
        self.fila_cabecera.setContentsMargins(0, 0, 0, 0)
        self.fila_cabecera.setSpacing(4)

        # Botón volver al cronómetro (visible solo en modo IA/pensando)
        self.btn_volver_reloj = QPushButton(" Reloj", self)
        self.btn_volver_reloj.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_volver_reloj.setToolTip("Volver a ver el cronómetro")
        self.btn_volver_reloj.setStyleSheet(
            "QPushButton { background: #EFF6FF; color: #003D95; border: 1px solid #BFDBFE; "
            "border-radius: 9px; padding: 2px 7px; margin: 0px; min-height: 18px; max-height: 20px; font-size: 9.5px; font-weight: 700; } "
            "QPushButton:hover { background-color: #DBEAFE; color: #1E40AF; }"
        )
        configurar_boton(self.btn_volver_reloj, "clock", color="#003D95", tamano=11)
        self.btn_volver_reloj.setVisible(False)
        self.btn_volver_reloj.clicked.connect(self.volver_a_cronometro)
        self.fila_cabecera.addWidget(self.btn_volver_reloj)

        # Espaciador dummy para centrar el título en modo cronómetro
        self.espaciador_izq = QWidget(self)
        self.espaciador_izq.setFixedSize(16, 16)
        self.fila_cabecera.addWidget(self.espaciador_izq)

        # Título o Reloj
        self.lbl_reloj = QLabel("¡Hola, soy Utilín!", self)
        f_reloj = self.lbl_reloj.font()
        f_reloj.setPointSize(11)
        f_reloj.setWeight(QFont.Weight.ExtraBold)
        self.lbl_reloj.setFont(f_reloj)
        self.lbl_reloj.setStyleSheet("color: #003D95; background: transparent; border: none;")
        self.lbl_reloj.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.fila_cabecera.addWidget(self.lbl_reloj, 1)

        # Botón sutil de cerrar globo con icono vectorial X
        self.btn_cerrar = QPushButton(self)
        self.btn_cerrar.setFixedSize(18, 18)
        self.btn_cerrar.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_cerrar.setToolTip("Ocultar globo de texto")
        self.btn_cerrar.setStyleSheet(
            "QPushButton { background: transparent; border: none; border-radius: 9px; "
            "padding: 0px; margin: 0px; min-width: 18px; max-width: 18px; min-height: 18px; max-height: 18px; } "
            "QPushButton:hover { background-color: #F1F5F9; }"
        )
        configurar_boton(self.btn_cerrar, "x", color="#64748B", tamano=11)
        if self.al_cerrar:
            self.btn_cerrar.clicked.connect(self.al_cerrar)
        self.fila_cabecera.addWidget(self.btn_cerrar)

        self.layout_globo.addLayout(self.fila_cabecera)

        # ScrollArea para mensaje o actividad (evita cortes de texto y da fluidez)
        self.scroll_mensaje = QScrollArea(self)
        self.scroll_mensaje.setWidgetResizable(True)
        self.scroll_mensaje.setFrameShape(QFrame.Shape.NoFrame)
        self.scroll_mensaje.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.scroll_mensaje.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.scroll_mensaje.setStyleSheet(
            "QScrollArea { background: transparent; border: none; } "
            "QScrollBar:vertical { background: #F1F5F9; width: 4px; border-radius: 2px; margin: 0; } "
            "QScrollBar::handle:vertical { background: #CBD5E1; border-radius: 2px; min-height: 14px; } "
            "QScrollBar::handle:vertical:hover { background: #94A3B8; } "
            "QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; } "
            "QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: transparent; }"
        )
        self.scroll_mensaje.setFixedHeight(28)

        self.lbl_actividad = QLabel("Doble clic para abrir app", self.scroll_mensaje)
        self.lbl_actividad.setWordWrap(True)
        self.lbl_actividad.setFixedWidth(264)
        self.lbl_actividad.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lbl_actividad.setStyleSheet(
            "color: #64748B; font-size: 10.5px; font-weight: 500; background: transparent; border: none; padding: 1px 2px;"
        )
        self.scroll_mensaje.setWidget(self.lbl_actividad)
        self.layout_globo.addWidget(self.scroll_mensaje)

        # Fila de acciones contextuales
        self.fila_acciones = QHBoxLayout()
        self.fila_acciones.setSpacing(4)
        self.fila_acciones.setContentsMargins(0, 2, 0, 0)
        self.fila_acciones.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.btn_abrir = QPushButton("Abrir app", self)
        self.btn_abrir.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_abrir.setStyleSheet(
            "QPushButton { background-color: #003D95; color: #FFFFFF; border: 1px solid #002D6E; "
            "border-radius: 11px; padding: 2px 8px; margin: 0px; min-height: 20px; max-height: 22px; font-size: 9.5px; font-weight: 700; } "
            "QPushButton:hover { background-color: #0284C7; border-color: #0284C7; color: #FFFFFF; } "
            "QPushButton:pressed { background-color: #002255; }"
        )
        configurar_boton(self.btn_abrir, "play", color="#FFFFFF", tamano=10)
        self.fila_acciones.addWidget(self.btn_abrir)

        self.btn_pausar = QPushButton("Pausar", self)
        self.btn_pausar.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_pausar.setStyleSheet(
            "QPushButton { background-color: #FEF3C7; color: #92400E; border: 1px solid #FDE68A; "
            "border-radius: 11px; padding: 2px 8px; margin: 0px; min-height: 20px; max-height: 22px; font-size: 9.5px; font-weight: 700; } "
            "QPushButton:hover { background-color: #FDE68A; color: #78350F; border-color: #FCD34D; } "
            "QPushButton:pressed { background-color: #F59E0B; color: #FFFFFF; }"
        )
        configurar_boton(self.btn_pausar, "pause", color="#92400E", tamano=10)
        self.btn_pausar.setVisible(False)
        if self.al_pausar:
            self.btn_pausar.clicked.connect(self.al_pausar)
        self.fila_acciones.addWidget(self.btn_pausar)

        self.btn_finalizar = QPushButton("Finalizar", self)
        self.btn_finalizar.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_finalizar.setStyleSheet(
            "QPushButton { background-color: #FEF2F2; color: #DC2626; border: 1px solid #FECACA; "
            "border-radius: 11px; padding: 2px 8px; margin: 0px; min-height: 20px; max-height: 22px; font-size: 9.5px; font-weight: 700; } "
            "QPushButton:hover { background-color: #DC2626; color: #FFFFFF; border-color: #DC2626; } "
            "QPushButton:pressed { background-color: #B91C1C; color: #FFFFFF; }"
        )
        configurar_boton(self.btn_finalizar, "stop", color="#DC2626", tamano=10)
        self.btn_finalizar.setVisible(False)
        self.fila_acciones.addWidget(self.btn_finalizar)

        self.btn_copiar = QPushButton(" Copiar", self)
        self.btn_copiar.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_copiar.setToolTip("Copiar texto al portapapeles")
        self.btn_copiar.setStyleSheet(
            "QPushButton { background-color: #F8FAFC; color: #1E293B; border: 1px solid #CBD5E1; "
            "border-radius: 11px; padding: 2px 10px; margin: 0px; min-height: 20px; max-height: 22px; font-size: 9.5px; font-weight: 700; } "
            "QPushButton:hover { background-color: #E2E8F0; color: #003D95; border-color: #94A3B8; }"
        )
        configurar_boton(self.btn_copiar, "copy", color="#1E293B", tamano=11)
        self.btn_copiar.clicked.connect(self._copiar_respuesta_al_portapapeles)
        self.btn_copiar.setVisible(False)
        self.fila_acciones.addWidget(self.btn_copiar)

        self.btn_chat = QPushButton(self)
        self.btn_chat.setFixedSize(24, 24)
        self.btn_chat.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_chat.setToolTip("Hablar con Utilín IA")
        self.btn_chat.setStyleSheet(
            "QPushButton { background-color: #EFF6FF; border: 1px solid #BFDBFE; "
            "border-radius: 12px; padding: 0px; margin: 0px; min-width: 24px; max-width: 24px; "
            "min-height: 24px; max-height: 24px; } "
            "QPushButton:hover { background-color: #DBEAFE; border-color: #003D95; } "
            "QPushButton:pressed { background-color: #BFDBFE; }"
        )
        configurar_boton(self.btn_chat, "message-square", color="#003D95", tamano=13)
        self.btn_chat.clicked.connect(self.alternar_modo_chat)
        self.btn_chat.setVisible(False)
        self.fila_acciones.addWidget(self.btn_chat)

        self.layout_globo.addLayout(self.fila_acciones)

        # Cápsula de entrada de chat IA unificada moderna con icono vectorial send
        self.widget_chat = QFrame(self)
        self.widget_chat.setVisible(False)
        self.widget_chat.setStyleSheet(
            "QFrame { background-color: #FFFFFF; border: 1.2px solid #CBD5E1; border-radius: 15px; }"
        )
        self.widget_chat.setFixedHeight(30)
        layout_input_chat = QHBoxLayout(self.widget_chat)
        layout_input_chat.setAlignment(Qt.AlignmentFlag.AlignVCenter)
        layout_input_chat.setContentsMargins(12, 2, 4, 2)
        layout_input_chat.setSpacing(4)

        self.txt_pregunta = QLineEdit(self.widget_chat)
        self.txt_pregunta.setPlaceholderText("Escribe a Utilín... (Enter)")
        self.txt_pregunta.setStyleSheet(
            "QLineEdit { border: none; background: transparent; font-size: 10px; color: #0F172A; padding: 0px; margin: 0px; }"
        )
        self.txt_pregunta.returnPressed.connect(self._al_enviar_pregunta)
        layout_input_chat.addWidget(self.txt_pregunta, 1)

        self.btn_enviar_chat = QPushButton(self.widget_chat)
        self.btn_enviar_chat.setFixedSize(22, 22)
        self.btn_enviar_chat.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_enviar_chat.setToolTip("Enviar mensaje")
        self.btn_enviar_chat.setStyleSheet(
            "QPushButton { background-color: #003D95; border: none; border-radius: 11px; "
            "padding: 0px; margin: 0px; min-width: 22px; max-width: 22px; "
            "min-height: 22px; max-height: 22px; } "
            "QPushButton:hover { background-color: #0284C7; } "
            "QPushButton:pressed { background-color: #002255; }"
        )
        configurar_boton(self.btn_enviar_chat, "send", color="#FFFFFF", tamano=11)
        self.btn_enviar_chat.clicked.connect(self._al_enviar_pregunta)
        layout_input_chat.addWidget(self.btn_enviar_chat)

        self.layout_globo.addWidget(self.widget_chat)

    def _copiar_respuesta_al_portapapeles(self) -> None:
        """Copia el texto actual de Utilín al portapapeles del sistema."""
        texto = getattr(self, "_ultimo_mensaje_ia", "") or self.lbl_actividad.text()
        if texto:
            QApplication.clipboard().setText(texto)
            self.btn_copiar.setText(" ¡Copiado!")
            configurar_boton(self.btn_copiar, "check", color="#166534", tamano=11)
            self.btn_copiar.setStyleSheet(
                "QPushButton { background-color: #DCFCE7; color: #166534; border: 1px solid #86EFAC; "
                "border-radius: 11px; padding: 2px 10px; margin: 0px; min-height: 20px; max-height: 22px; font-size: 9.5px; font-weight: 700; }"
            )
            QTimer.singleShot(1800, self._restablecer_boton_copiar)

    def _restablecer_boton_copiar(self) -> None:
        self.btn_copiar.setText(" Copiar")
        configurar_boton(self.btn_copiar, "copy", color="#1E293B", tamano=11)
        self.btn_copiar.setStyleSheet(
            "QPushButton { background-color: #F8FAFC; color: #1E293B; border: 1px solid #CBD5E1; "
            "border-radius: 11px; padding: 2px 10px; margin: 0px; min-height: 20px; max-height: 22px; font-size: 9.5px; font-weight: 700; } "
            "QPushButton:hover { background-color: #E2E8F0; color: #003D95; border-color: #94A3B8; }"
        )

    def _notificar_cambio_tamano(self) -> None:
        """Notifica al widget padre para reajustar dimensiones con anclaje al suelo."""
        self.adjustSize()
        p = self.parent()
        if p and hasattr(p, "ajustar_tamano_dinamico"):
            p.ajustar_tamano_dinamico()
        elif p:
            p.adjustSize()

    def alternar_modo_chat(self) -> None:
        """Abre o cierra la barra de chat de Utilín."""
        self._modo_chat = not self._modo_chat
        self.widget_chat.setVisible(self._modo_chat)
        self.btn_chat.setVisible(not self._modo_chat and not self._modo_respuesta_ia)

        if self._modo_chat or self._modo_respuesta_ia:
            self.setFixedWidth(self._ancho_expandido)
            self.lbl_actividad.setFixedWidth(290)
        else:
            self.setFixedWidth(self._ancho_compacto)
            self.lbl_actividad.setFixedWidth(264)

        if self._modo_chat:
            self.txt_pregunta.setFocus()
            padre = self.parent()
            if padre and hasattr(padre, "lbl_mascota"):
                padre.lbl_mascota.activar_saltito()

        self._notificar_cambio_tamano()

    def _al_enviar_pregunta(self) -> None:
        texto = self.txt_pregunta.text().strip()
        if not texto:
            return
        self.mostrar_pensando()
        if self.al_enviar_chat:
            self.al_enviar_chat(texto)
        self.txt_pregunta.clear()

    def mostrar_pensando(self) -> None:
        self._modo_respuesta_ia = True
        self.setFixedWidth(self._ancho_expandido)
        self.lbl_actividad.setFixedWidth(290)
        self.espaciador_izq.setVisible(False)
        self.btn_volver_reloj.setVisible(True)
        self.btn_copiar.setVisible(False)
        self.btn_chat.setVisible(False)
        self.btn_abrir.setVisible(False)
        self.btn_pausar.setVisible(False)
        self.btn_finalizar.setVisible(False)
        self.lbl_reloj.setText("Utilín pensando...")
        self.lbl_reloj.setStyleSheet(
            "color: #0284C7; font-size: 11px; font-weight: 800; background: transparent; border: none;"
        )
        self.lbl_actividad.setText("Analizando tu solicitud...")
        self.lbl_actividad.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lbl_actividad.setStyleSheet(
            "color: #0284C7; font-size: 10.5px; font-weight: 600; font-style: italic; background: transparent; border: none;"
        )
        self.scroll_mensaje.setFixedHeight(34)
        self.widget_chat.setVisible(True)
        self._notificar_cambio_tamano()

    def mostrar_respuesta_ia(
        self,
        mensaje: str,
        accion_ejecutada: str | None = None,
        datos_accion: dict | None = None,
    ) -> None:
        self._modo_respuesta_ia = True
        self._ultimo_mensaje_ia = mensaje
        self.setFixedWidth(self._ancho_expandido)
        self.espaciador_izq.setVisible(False)
        self.btn_volver_reloj.setVisible(True)
        self.btn_chat.setVisible(False)

        titulos_accion = {
            "INICIAR_ACTIVIDAD": "Tarea en marcha",
            "PAUSAR_ACTIVIDAD": "Tarea en pausa",
            "FINALIZAR_ACTIVIDAD": "Tarea completada",
            "ABRIR_PANTALLA": "Navegación",
            "ABRIR_HERRAMIENTA": "Herramienta",
            "CALCULAR": "Cálculo",
            "CREAR_TAREA": "Tarea creada",
            "CREAR_RECORDATORIO": "Recordatorio",
            "CONSULTAR_HOY": "Tus tareas de hoy",
            "CONSULTAR_PRODUCTIVIDAD": "Productividad",
            "CONSULTAR_PLANEACION": "Planeación",
            "ABRIR_APP": "Aplicación",
            "MINI_VENTANA": "Mini ventana",
            "BLOQUEO_SEGURIDAD": "Seguridad Utilín",
        }
        titulo = titulos_accion.get(accion_ejecutada, "Utilín · Copiloto")
        self.lbl_reloj.setText(titulo)
        self.lbl_reloj.setStyleSheet(
            "color: #003D95; font-size: 11.5px; font-weight: 800; background: transparent; border: none;"
        )

        self.lbl_actividad.setFixedWidth(290)
        self.lbl_actividad.setText(mensaje)
        self.lbl_actividad.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        self.lbl_actividad.setStyleSheet(
            "color: #1E293B; font-size: 10.5px; font-weight: 500; background: transparent; border: none; padding: 2px 2px;"
        )

        # Ocultar botones de cronómetro para evitar saturación
        self.btn_abrir.setVisible(False)
        self.btn_pausar.setVisible(False)
        self.btn_finalizar.setVisible(False)

        # Mostrar botón copiar si el texto es copiable
        es_copiable = len(mensaje) >= 20 or accion_ejecutada in ("CALCULAR", "CREAR_RECORDATORIO")
        self.btn_copiar.setVisible(es_copiable)

        # Mantener barra de chat visible para conversación continua
        self.widget_chat.setVisible(True)
        self._modo_chat = True

        # Altura dinámica según contenido del mensaje
        self.lbl_actividad.adjustSize()
        h_req = self.lbl_actividad.heightForWidth(276)
        if h_req <= 0:
            h_req = self.lbl_actividad.sizeHint().height()
        alto_scroll = max(34, min(140, h_req + 8))
        self.scroll_mensaje.setFixedHeight(alto_scroll)

        self._notificar_cambio_tamano()

    def volver_a_cronometro(self) -> None:
        self._modo_respuesta_ia = False
        self.btn_volver_reloj.setVisible(False)
        self.btn_copiar.setVisible(False)
        self.espaciador_izq.setVisible(True)
        self.btn_chat.setVisible(False)

        if not self._modo_chat:
            self.setFixedWidth(self._ancho_compacto)
            self.lbl_actividad.setFixedWidth(264)
        else:
            self.setFixedWidth(self._ancho_expandido)
            self.lbl_actividad.setFixedWidth(290)

        self.lbl_actividad.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lbl_actividad.setStyleSheet(
            "color: #64748B; font-size: 10.5px; font-weight: 500; background: transparent; border: none; padding: 1px 2px;"
        )
        self.scroll_mensaje.setFixedHeight(28)

        p = self.parent()
        if p and hasattr(p, "actualizar_estado"):
            p.actualizar_estado(
                getattr(p, "_nombre_actividad", None),
                getattr(p, "_segundos_actividad", 0),
            )
        else:
            self.btn_abrir.setVisible(True)

        self._notificar_cambio_tamano()

    def paintEvent(self, event) -> None:
        """Dibuja el globo de diálogo vectorial continuo sin costuras, con sombra suave y degradado perla."""
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)

        w = float(self.width())
        h = float(self.height())
        alto_cola = 11.0
        ancho_cola = 16.0
        r = 14.0

        rect = QRectF(4.0, 4.0, w - 8.0, h - alto_cola - 6.0)

        # Contorno único continuo (evita costuras visibles o artefactos de unión)
        path = QPainterPath()
        path.moveTo(rect.left() + r, rect.top())
        path.lineTo(rect.right() - r, rect.top())
        path.arcTo(rect.right() - 2 * r, rect.top(), 2 * r, 2 * r, 90, -90)
        path.lineTo(rect.right(), rect.bottom() - r)
        path.arcTo(rect.right() - 2 * r, rect.bottom() - 2 * r, 2 * r, 2 * r, 0, -90)

        cx = rect.center().x()
        hw = ancho_cola / 2.0
        path.lineTo(cx + hw, rect.bottom())
        path.quadTo(cx + 2.5, rect.bottom() + alto_cola * 0.6, cx, rect.bottom() + alto_cola)
        path.quadTo(cx - 2.5, rect.bottom() + alto_cola * 0.6, cx - hw, rect.bottom())

        path.lineTo(rect.left() + r, rect.bottom())
        path.arcTo(rect.left(), rect.bottom() - 2 * r, 2 * r, 2 * r, 270, -90)
        path.lineTo(rect.left(), rect.top() + r)
        path.arcTo(rect.left(), rect.top(), 2 * r, 2 * r, 180, -90)
        path.closeSubpath()

        # Sombra suave multicapa moderna
        for offset, alpha in [(4, 6), (3, 10), (2, 16), (1, 24)]:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(15, 23, 42, alpha))
            p.save()
            p.translate(0, offset)
            p.drawPath(path)
            p.restore()

        # Fondo con sutil degradado blanco a perla y borde refinado
        grad = QLinearGradient(0, 0, 0, rect.bottom())
        grad.setColorAt(0.0, QColor(255, 255, 255))
        grad.setColorAt(1.0, QColor(248, 250, 252))
        p.setBrush(grad)
        p.setPen(QPen(QColor("#CBD5E1"), 1.2))
        p.drawPath(path)
        p.end()


def _dibujar_corazon(p: QPainter, cx: float, cy: float, tamano: float = 14.0, alpha: int = 255) -> None:
    """Dibuja un corazón vectorial brillante flotante."""
    path = QPainterPath()
    r = tamano
    path.moveTo(cx, cy + r * 0.75)
    path.cubicTo(cx - r * 1.3, cy - r * 0.3, cx - r * 1.3, cy - r * 1.25, cx, cy - r * 0.6)
    path.cubicTo(cx + r * 1.3, cy - r * 1.25, cx + r * 1.3, cy - r * 0.3, cx, cy + r * 0.75)

    grad = QLinearGradient(cx, cy - r, cx, cy + r)
    grad.setColorAt(0.0, QColor(244, 63, 94, alpha))
    grad.setColorAt(1.0, QColor(225, 29, 72, alpha))
    p.setPen(QPen(QColor(190, 18, 60, alpha), 1.0))
    p.setBrush(grad)
    p.drawPath(path)

    # Brillo reflejo superior
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(255, 255, 255, int(alpha * 0.7)))
    p.drawEllipse(QPointF(cx - r * 0.45, cy - r * 0.45), r * 0.25, r * 0.18)


def _dibujar_estrella(p: QPainter, cx: float, cy: float, radio: float = 10.0, alpha: int = 255) -> None:
    """Dibuja una estrellita dorada brillante de 4 puntas."""
    path = QPainterPath()
    path.moveTo(cx, cy - radio)
    path.quadTo(cx, cy, cx + radio, cy)
    path.quadTo(cx, cy, cx, cy + radio)
    path.quadTo(cx, cy, cx - radio, cy)
    path.quadTo(cx, cy, cx, cy - radio)
    p.setPen(QPen(QColor(217, 119, 6, alpha), 1.0))
    p.setBrush(QColor(251, 191, 36, alpha))
    p.drawPath(path)


def _dibujar_zzz(p: QPainter, cx: float, cy: float, sz: float = 12.0, alpha: int = 255) -> None:
    """Dibuja una letra Z estilizada de siesta."""
    path = QPainterPath()
    w, h = sz * 0.75, sz
    path.moveTo(cx - w / 2.0, cy - h / 2.0)
    path.lineTo(cx + w / 2.0, cy - h / 2.0)
    path.lineTo(cx - w / 2.0, cy + h / 2.0)
    path.lineTo(cx + w / 2.0, cy + h / 2.0)
    p.setPen(
        QPen(
            QColor(99, 102, 241, alpha),
            max(1.8, sz * 0.18),
            Qt.PenStyle.SolidLine,
            Qt.PenCapStyle.RoundCap,
            Qt.PenJoinStyle.RoundJoin,
        )
    )
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.drawPath(path)


def _dibujar_nota_musical(p: QPainter, cx: float, cy: float, sz: float = 12.0, alpha: int = 255) -> None:
    """Dibuja una pequeña nota musical flotante de alegría o silbido."""
    p.save()
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setPen(QPen(QColor(13, 148, 136, alpha), max(1.5, sz * 0.16)))
    p.setBrush(QColor(45, 212, 191, alpha))
    r_cabeza = sz * 0.28
    p.drawEllipse(QPointF(cx - sz * 0.22, cy + sz * 0.22), r_cabeza, r_cabeza * 0.75)
    p.drawLine(QPointF(cx + sz * 0.04, cy + sz * 0.20), QPointF(cx + sz * 0.04, cy - sz * 0.40))
    p.drawLine(QPointF(cx + sz * 0.04, cy - sz * 0.40), QPointF(cx + sz * 0.38, cy - sz * 0.22))
    p.restore()


def _dibujar_destello(p: QPainter, cx: float, cy: float, sz: float = 11.0, alpha: int = 255) -> None:
    """Dibuja un destello brillante tipo chispa mágica/motivación."""
    p.save()
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setPen(QPen(QColor(2, 132, 199, alpha), 1.6))
    p.setBrush(QColor(56, 189, 248, alpha))
    p.drawLine(QPointF(cx, cy - sz * 0.45), QPointF(cx, cy + sz * 0.45))
    p.drawLine(QPointF(cx - sz * 0.45, cy), QPointF(cx + sz * 0.45, cy))
    p.drawEllipse(QPointF(cx, cy), sz * 0.18, sz * 0.18)
    p.restore()


class UtilinRender3DWidget(QWidget):
    """Lienzo de mascota virtual 3D con ciclo de caminata, expresiones, siesta, parpadeo y físicas de rebote."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setFixedSize(216, 210)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

        self._t: float = 0.0
        self._tilt_deg: float = 0.0
        self._tilt_objetivo: float = 0.0
        self._jump_y: float = 0.0

        # Físicas elásticas Squash & Stretch (resorte tipo Disney/Pixar)
        self._squash_x: float = 1.0
        self._squash_y: float = 1.0
        self._squash_vel_x: float = 0.0
        self._squash_vel_y: float = 0.0

        # Conciencia espacial 3D y seguimiento del cursor en 2 ejes (Yaw y Pitch)
        self._gaze_tilt: float = 0.0
        self._gaze_objetivo: float = 0.0
        self._pitch_mirada: float = 0.0
        self._pitch_objetivo: float = 0.0

        # Motor de renderizado: False = Utilín Original HD (este bebé), True = Malla 3D Poligonal
        self._modo_3d_puro: bool = False
        self._yaw_3d: float = 0.0
        self._pitch_3d: float = 0.0
        self._wave_arm_t: float = 0.4
        self._walk_cycle_t: float = 0.0

        # Dinámica 3D de impacto contra el suelo (Shockwave ripple ring)
        self._ground_impact_t: float = 1.0

        # Ronroneo elástico 3D por caricias interactivas
        self._caricia_purr_t: float = 0.0

        # Físicas de caminata al arrastrar o paseo libre
        self._esta_caminando: bool = False
        self._direccion_caminar: int = 1  # 1 = derecha, -1 = izquierda
        self._distancia_caminar: float = 0.0
        self._tiempo_quieto: float = 0.0

        # Sistema biológico de parpadeo natural (con doble parpadeo aleatorio)
        self._temporizador_parpadeo: float = random.uniform(2.2, 4.6)
        self._parpadeando: bool = False
        self._tiempo_parpadeo: float = 0.0
        self._duracion_parpadeo: float = 0.13
        self._es_doble_parpadeo: bool = False
        self._pausa_doble: float = 0.0

        # Motor de comportamientos vivos de NPC (Idle Behaviors)
        self._comportamiento_idle: str = "RESPIRAR"  # RESPIRAR, MIRAR_LADOS, SALUDAR, ESTIRAR
        self._tiempo_comportamiento: float = 0.0
        self._temporizador_proximo_idle: float = random.uniform(6.0, 12.0)
        self._tilt_mirada: float = 0.0

        # Saludo forzado manual o de evento (animación realista con la mano)
        self._saludando: bool = False
        self._tiempo_saludo: float = 0.0
        self._duracion_saludo: float = 2.4
        self._temporizador_saludo: float = 0.0

        # Rascarse la cabeza (animación realista con la mano y giro curioso)
        self._rascando: bool = False
        self._tiempo_rascar: float = 0.0
        self._duracion_rascar: float = 2.2

        # Estados de mascota virtual
        self._durmiendo: bool = False
        self._tiempo_siesta: float = 0.0
        self._tiene_actividad: bool = False
        self._pensando: bool = False

        # Sistema de emotes flotantes estilo VS Code Pets
        self._emotes: list[dict] = []

        # Cargar poses 3D ultra-nítidas
        d = rutas.carpeta_assets()
        p_neutral = d / "mascota_codex.png"
        p_blink = d / "mascota_blink.png"
        p_wave = d / "mascota_wave.png"
        p_walk1 = d / "mascota_walk1.png"
        p_walk2 = d / "mascota_walk2.png"

        self._pix_neutral = QPixmap(str(p_neutral)) if p_neutral.is_file() else QPixmap()
        self._pix_blink = QPixmap(str(p_blink)) if p_blink.is_file() else self._pix_neutral
        self.__pix_wave: QPixmap | None = None
        self.__pix_walk1: QPixmap | None = None
        self.__pix_walk2: QPixmap | None = None
        self.__pix_walk1_l: QPixmap | None = None
        self.__pix_walk2_l: QPixmap | None = None
        self.__pix_walk1_l: QPixmap | None = None
        self.__pix_walk2_l: QPixmap | None = None

        # Cargar fotogramas de rotación 360° auténtica (Turntable 3D)
        self._turntable_frames: list[QPixmap] = []
        d_turntable = d / "turntable"
        if d_turntable.is_dir():
            for i in range(36):
                p_f = d_turntable / f"frame_{i:02d}.png"
                if p_f.is_file():
                    self._turntable_frames.append(QPixmap(str(p_f)))

        # Poses articuladas realistas del MODELO 3D (brazo abajo en reposo, saludo, rascarse)
        p_3d_reposo = d / "utilin_3d_reposo.png"
        p_3d_blink = d / "utilin_3d_blink.png"
        p_3d_wave = d / "utilin_3d_wave.png"
        p_3d_rascar = d / "utilin_3d_rascar.png"

        base_3d = self._turntable_frames[0] if self._turntable_frames else self._pix_neutral
        self._pix_3d_reposo = QPixmap(str(p_3d_reposo)) if p_3d_reposo.is_file() else base_3d
        self._pix_3d_blink = QPixmap(str(p_3d_blink)) if p_3d_blink.is_file() else self._pix_3d_reposo
        self._pix_3d_wave = QPixmap(str(p_3d_wave)) if p_3d_wave.is_file() else base_3d
        self._pix_3d_rascar = QPixmap(str(p_3d_rascar)) if p_3d_rascar.is_file() else self._pix_3d_reposo

        # Timer de física y animación fluido (30ms / ~33 FPS con mínimo consumo)
        self._timer_anim = QTimer(self)
        self._timer_anim.setInterval(30)
        self._timer_anim.timeout.connect(self._actualizar_fisicas)
        self._timer_anim.start()

    def pixmap(self) -> QPixmap:
        """Devuelve el pixmap neutral de Utilín para compatibilidad."""
        return self._pix_neutral

    @property
    def _pix_reposo(self) -> QPixmap:
        """Pose con ambos brazos abajo (exclusiva del modelo 3D)."""
        return self._pix_3d_reposo

    @property
    def _pix_rascar(self) -> QPixmap:
        """Pose rascándose la cabeza con la mano (exclusiva del modelo 3D)."""
        return self._pix_3d_rascar

    def forzar_rascar(self) -> None:
        """Dispara la animación realista de rascarse la cabeza con la mano."""
        self._rascando = True
        self._tiempo_rascar = 0.0
        self._saludando = False
        self._durmiendo = False
        self._comportamiento_idle = "RESPIRAR"
        self.agregar_emote("sparkle", offset_x=34.0)

    @property
    def _pix_wave(self) -> QPixmap:
        if self.__pix_wave is None:
            p = rutas.carpeta_assets() / "mascota_wave.png"
            self.__pix_wave = QPixmap(str(p)) if p.is_file() else self._pix_neutral
        return self.__pix_wave

    @_pix_wave.setter
    def _pix_wave(self, val: QPixmap) -> None:
        self.__pix_wave = val

    @property
    def _pix_walk1(self) -> QPixmap:
        if self.__pix_walk1 is None:
            p = rutas.carpeta_assets() / "mascota_walk1.png"
            self.__pix_walk1 = QPixmap(str(p)) if p.is_file() else self._pix_neutral
        return self.__pix_walk1

    @_pix_walk1.setter
    def _pix_walk1(self, val: QPixmap) -> None:
        self.__pix_walk1 = val

    @property
    def _pix_walk2(self) -> QPixmap:
        if self.__pix_walk2 is None:
            p = rutas.carpeta_assets() / "mascota_walk2.png"
            self.__pix_walk2 = QPixmap(str(p)) if p.is_file() else self._pix_neutral
        return self.__pix_walk2

    @_pix_walk2.setter
    def _pix_walk2(self, val: QPixmap) -> None:
        self.__pix_walk2 = val

    @property
    def _pix_walk1_l(self) -> QPixmap:
        if self.__pix_walk1_l is None:
            p = rutas.carpeta_assets() / "mascota_walk1_l.png"
            self.__pix_walk1_l = QPixmap(str(p)) if p.is_file() else self._pix_walk1
        return self.__pix_walk1_l

    @_pix_walk1_l.setter
    def _pix_walk1_l(self, val: QPixmap) -> None:
        self.__pix_walk1_l = val

    @property
    def _pix_walk2_l(self) -> QPixmap:
        if self.__pix_walk2_l is None:
            p = rutas.carpeta_assets() / "mascota_walk2_l.png"
            self.__pix_walk2_l = QPixmap(str(p)) if p.is_file() else self._pix_walk2
        return self.__pix_walk2_l

    @_pix_walk2_l.setter
    def _pix_walk2_l(self, val: QPixmap) -> None:
        self.__pix_walk2_l = val

    @property
    def _pix_walk1_l(self) -> QPixmap:
        if self.__pix_walk1_l is None:
            p = rutas.carpeta_assets() / "mascota_walk1_l.png"
            self.__pix_walk1_l = QPixmap(str(p)) if p.is_file() else self._pix_walk1
        return self.__pix_walk1_l

    @_pix_walk1_l.setter
    def _pix_walk1_l(self, val: QPixmap) -> None:
        self.__pix_walk1_l = val

    @property
    def _pix_walk2_l(self) -> QPixmap:
        if self.__pix_walk2_l is None:
            p = rutas.carpeta_assets() / "mascota_walk2_l.png"
            self.__pix_walk2_l = QPixmap(str(p)) if p.is_file() else self._pix_walk2
        return self.__pix_walk2_l

    @_pix_walk2_l.setter
    def _pix_walk2_l(self, val: QPixmap) -> None:
        self.__pix_walk2_l = val

    def set_inclinacion_arrastre(self, inclinacion_grados: float) -> None:
        """Aplica inclinación en el aire cuando se arrastra por la pantalla."""
        self._tilt_objetivo = max(-14.0, min(14.0, inclinacion_grados))

    def set_gaze_objetivo(self, lean: float) -> None:
        """Ajusta suavemente la inclinación horizontal de la mirada (yaw 3D) hacia el cursor."""
        self._gaze_objetivo = max(-3.5, min(3.5, lean))

    def set_pitch_objetivo(self, pitch: float) -> None:
        """Ajusta suavemente la inclinación vertical de la cabeza (pitch 3D) hacia el cursor."""
        self._pitch_objetivo = max(-3.2, min(3.2, pitch))

    def wheelEvent(self, event) -> None:
        """Permite al usuario rotar libremente a Utilín en 360° con la rueda del ratón."""
        if self._modo_3d_puro:
            delta = event.angleDelta().y()
            if delta != 0:
                self._yaw_3d -= (delta / 120.0) * 18.0
                self.update()
                event.accept()
                return
        super().wheelEvent(event)

    def registrar_movimiento(self, vx: float) -> None:
        """Registra el desplazamiento horizontal para cambiar a pose caminando (izq/der)."""
        self.set_inclinacion_arrastre(vx * 0.70)
        self._tiempo_quieto = 0.0

        if vx < -0.8:
            self._direccion_caminar = -1  # Caminando a la izquierda
            self._esta_caminando = True
            self._distancia_caminar += abs(vx)
            self._saludando = False
            if self._durmiendo:
                self.despertar()
        elif vx > 0.8:
            self._direccion_caminar = 1   # Caminando a la derecha
            self._esta_caminando = True
            self._distancia_caminar += abs(vx)
            self._saludando = False
            if self._durmiendo:
                self.despertar()

    def soltar_arrastre(self) -> None:
        """Restablece la pose de pie y la inclinación suavemente con rebote elástico."""
        self._esta_caminando = False
        self._tilt_objetivo = 0.0
        self._tiempo_quieto = 0.0

    def activar_saltito(self) -> None:
        """Efecto rebote táctil (hop) elástico con corazoncito amoroso."""
        self._jump_y = -10.0
        self._squash_y = 1.15
        self._squash_x = 0.88
        self._squash_vel_y = 1.2
        if self._durmiendo:
            self.despertar()
        else:
            self.agregar_emote("heart")

    def impacto_suelo(self) -> None:
        """Aplastamiento elástico 3D (squash) con onda expansiva al aterrizar."""
        self._jump_y = 2.5
        self._squash_y = 0.68
        self._squash_x = 1.34
        self._squash_vel_y = 8.5
        self._ground_impact_t = 0.0
        self.agregar_emote("sparkle", offset_x=-22.0)
        self.agregar_emote("sparkle", offset_x=22.0)

    def acariciar(self) -> None:
        """Reacciona a caricias con ronroneo elástico 3D, ojos felices y corazoncitos."""
        self._caricia_purr_t = 0.85
        self._squash_y = 0.90
        self._squash_x = 1.10
        self._squash_vel_y = 6.0
        if self._durmiendo:
            self.despertar()
        self.agregar_emote("heart")
        self.agregar_emote("heart", offset_x=random.choice([-16.0, 16.0]))

    def agregar_emote(self, tipo: str = "heart", offset_x: float = 0.0) -> None:
        """Genera un emote flotante estilo mascota virtual que asciende y se desvanece."""
        cx = self.width() / 2.0 + offset_x
        cy = self.height() - 14.0 - 154.0 * 0.55
        self._emotes.append({
            "tipo": tipo,
            "x": cx,
            "y": cy,
            "vx": random.uniform(-6.0, 6.0),
            "vy": random.uniform(-28.0, -36.0),
            "alpha": 255.0,
            "tamano": 13.0 if tipo == "heart" else (11.0 if tipo == "star" else 12.0),
            "vida": 0.0,
            "max_vida": 1.4,
        })

    def set_durmiendo(self, durmiendo: bool) -> None:
        """Activa o desactiva la siesta de Utilín."""
        self._durmiendo = durmiendo
        self._tiempo_siesta = 0.0
        if durmiendo:
            self._saludando = False
            self._esta_caminando = False
            self._comportamiento_idle = "RESPIRAR"

    def despertar(self) -> None:
        """Despierta a Utilín con sorpresa y un salto alegre."""
        if self._durmiendo:
            self._durmiendo = False
            self._jump_y = -10.0
            self._squash_y = 1.14
            self._squash_x = 0.88
            self.agregar_emote("star")
            self.forzar_saludo()

    def set_pensando(self, pensando: bool) -> None:
        """Activa o desactiva el modo de cálculo/pensamiento IA."""
        self._pensando = pensando
        if pensando:
            self._saludando = False
            self._durmiendo = False

    def set_tiene_actividad(self, tiene: bool) -> None:
        """Actualiza si hay una actividad/cronómetro en ejecución."""
        self._tiene_actividad = tiene
        if tiene and self._durmiendo:
            self.despertar()

    def activar_eureka(self) -> None:
        """Dispara reacción alegre de respuesta encontrada: salto, estrellitas y saludo."""
        self._pensando = False
        self._jump_y = -11.0
        self._squash_y = 1.16
        self._squash_x = 0.86
        self.agregar_emote("star", -16.0)
        self.agregar_emote("star", 16.0)
        self.forzar_saludo()

    def forzar_saludo(self) -> None:
        """Dispara de inmediato la animación de saludo amigable."""
        self._saludando = True
        self._tiempo_saludo = 0.0
        self._temporizador_saludo = 0.0

    def _actualizar_fisicas(self) -> None:
        dt = 0.030
        self._t += dt

        # 1. Actualizar emotes flotantes
        for em in self._emotes:
            em["x"] += em["vx"] * dt
            em["y"] += em["vy"] * dt
            em["vida"] += dt
            em["alpha"] = max(0.0, 255.0 * (1.0 - (em["vida"] / em["max_vida"])))
        self._emotes = [em for em in self._emotes if em["vida"] < em["max_vida"]]

        # 2. Sistema biológico de parpadeo natural
        if self._durmiendo:
            self._parpadeando = True  # Ojos cerrados plácidamente en la siesta
            self._tiempo_siesta += dt
            if self._tiempo_siesta >= 1.6:
                self._tiempo_siesta = 0.0
                self.agregar_emote("zzz", offset_x=random.uniform(8.0, 22.0))
        else:
            if not self._parpadeando:
                if self._pausa_doble > 0.0:
                    self._pausa_doble -= dt
                    if self._pausa_doble <= 0.0:
                        self._parpadeando = True
                        self._tiempo_parpadeo = 0.0
                        self._es_doble_parpadeo = False
                else:
                    self._temporizador_parpadeo -= dt
                    if self._temporizador_parpadeo <= 0.0:
                        self._parpadeando = True
                        self._tiempo_parpadeo = 0.0
                        self._es_doble_parpadeo = (random.random() < 0.28)
            else:
                self._tiempo_parpadeo += dt
                if self._tiempo_parpadeo >= self._duracion_parpadeo:
                    self._parpadeando = False
                    if self._es_doble_parpadeo:
                        self._pausa_doble = 0.08  # Micro pausa de 80ms antes del segundo guiño
                    else:
                        self._temporizador_parpadeo = random.uniform(2.5, 5.0)

        # 3. Físicas elásticas Squash & Stretch (resorte amortiguado hacia 1.0)
        k_resorte = 26.0
        d_amort = 5.2
        fy = (1.0 - self._squash_y) * k_resorte - self._squash_vel_y * d_amort
        self._squash_vel_y += fy * dt
        self._squash_y += self._squash_vel_y * dt

        fx = (1.0 - self._squash_x) * k_resorte - self._squash_vel_x * d_amort
        self._squash_vel_x += fx * dt
        self._squash_x += self._squash_vel_x * dt

        # Micro-vibración de ronroneo en caricia interactiva
        if self._caricia_purr_t > 0.0:
            self._caricia_purr_t -= dt
            self._squash_y += math.sin(self._t * 38.0) * 0.016 * (self._caricia_purr_t / 0.85)

        # 4. Amortiguación elástica de inclinación de arrastre y mirada 3D (Yaw y Pitch)
        self._tilt_deg += (self._tilt_objetivo - self._tilt_deg) * 0.25
        self._gaze_tilt += (self._gaze_objetivo - self._gaze_tilt) * 0.16
        self._pitch_mirada += (self._pitch_objetivo - self._pitch_mirada) * 0.16

        # Físicas y rotación del motor 3D
        if self._esta_caminando:
            self._walk_cycle_t += dt * 8.5
            waddle_yaw = math.sin(self._distancia_caminar * 0.15) * 8.0
            base_yaw = 28.0 if self._direccion_caminar == 1 else -28.0
            target_yaw = base_yaw + waddle_yaw
            self._yaw_3d += (target_yaw - self._yaw_3d) * 0.20
        elif self._saludando or self._comportamiento_idle == "SALUDAR":
            self._wave_arm_t += dt * 7.5
            self._yaw_3d += (-6.0 - self._yaw_3d) * 0.18
        elif self._rascando or self._comportamiento_idle == "RASCAR":
            self._yaw_3d += (8.0 - self._yaw_3d) * 0.18
        elif self._durmiendo:
            # En siesta 3D se acomoda descansando en ángulo relajado
            self._yaw_3d += (32.0 - self._yaw_3d) * 0.12
        else:
            self._wave_arm_t = 0.4
            target_yaw = max(-55.0, min(55.0, (self._gaze_objetivo + self._tilt_mirada) * 12.0))
            target_pitch = max(-25.0, min(25.0, self._pitch_objetivo * 7.0))
            self._yaw_3d += (target_yaw - self._yaw_3d) * 0.16
            self._pitch_3d += (target_pitch - self._pitch_3d) * 0.16

        # Avance de onda expansiva de impacto en el suelo
        if self._ground_impact_t < 1.0:
            self._ground_impact_t += dt * 3.4

        # 5. Amortiguación suave del salto vertical
        if abs(self._jump_y) > 0.1:
            self._jump_y *= 0.84
        else:
            self._jump_y = 0.0

        # 6. Motor de comportamientos vivos de NPC
        if not self._esta_caminando and not self._pensando and not self._durmiendo:
            self._tiempo_comportamiento += dt
            self._temporizador_saludo += dt
            if self._temporizador_saludo >= 10.0 and not self._saludando and not self._rascando:
                self.forzar_saludo()

            # Rascarse la cabeza forzado manual o de comportamiento
            if self._rascando:
                self._tiempo_rascar += dt
                if random.random() < 0.12:
                    self.agregar_emote("sparkle", offset_x=random.uniform(28.0, 42.0))
                if self._tiempo_rascar >= self._duracion_rascar:
                    self._rascando = False
                    self._tiempo_rascar = 0.0

            # Saludo forzado manual o temporizado
            elif self._saludando:
                self._tiempo_saludo += dt
                if random.random() < 0.14:
                    self.agregar_emote("sparkle" if random.random() < 0.65 else "star", offset_x=random.uniform(36.0, 48.0))
                if self._tiempo_saludo >= self._duracion_saludo:
                    self._saludando = False
                    self._tiempo_saludo = 0.0
            else:
                if self._comportamiento_idle == "RESPIRAR":
                    self._tilt_mirada = 0.0
                    self._temporizador_proximo_idle -= dt
                    if self._temporizador_proximo_idle <= 0.0:
                        self._tiempo_comportamiento = 0.0
                        azar = random.random()
                        if azar < 0.28:
                            self._comportamiento_idle = "MIRAR_LADOS"
                        elif azar < 0.52:
                            self._comportamiento_idle = "SALUDAR"
                        elif azar < 0.76:
                            self._comportamiento_idle = "RASCAR"
                            self.agregar_emote("sparkle", offset_x=34.0)
                        else:
                            self._comportamiento_idle = "ESTIRAR"
                            self._squash_y = 1.14
                            self._squash_x = 0.88
                            self._jump_y = -4.5
                            if random.random() < 0.40:
                                self.agregar_emote("note")

                elif self._comportamiento_idle == "MIRAR_LADOS":
                    t_m = self._tiempo_comportamiento
                    if t_m < 1.1:
                        self._tilt_mirada = -3.8
                    elif t_m < 1.6:
                        self._tilt_mirada = 0.0
                    elif t_m < 2.7:
                        self._tilt_mirada = 3.8
                    else:
                        self._tilt_mirada = 0.0
                        self._comportamiento_idle = "RESPIRAR"
                        self._temporizador_proximo_idle = random.uniform(8.0, 16.0)

                elif self._comportamiento_idle == "SALUDAR":
                    if random.random() < 0.14:
                        self.agregar_emote("sparkle" if random.random() < 0.65 else "star", offset_x=random.uniform(36.0, 48.0))
                    if self._tiempo_comportamiento >= 2.2:
                        self._comportamiento_idle = "RESPIRAR"
                        self._temporizador_proximo_idle = random.uniform(9.0, 18.0)

                elif self._comportamiento_idle == "RASCAR":
                    if random.random() < 0.10:
                        self.agregar_emote("sparkle", offset_x=random.uniform(28.0, 42.0))
                    if self._tiempo_comportamiento >= 2.0:
                        self._comportamiento_idle = "RESPIRAR"
                        self._temporizador_proximo_idle = random.uniform(8.0, 16.0)

                elif self._comportamiento_idle == "ESTIRAR":
                    if self._tiempo_comportamiento >= 1.2:
                        self._comportamiento_idle = "RESPIRAR"
                        self._temporizador_proximo_idle = random.uniform(8.0, 15.0)

        else:
            if self._esta_caminando:
                self._tiempo_quieto += dt
                if self._tiempo_quieto > 0.22:
                    self._esta_caminando = False

        self.update()

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)

        cx = self.width() / 2.0
        cy_sombra = self.height() - 14.0

        step_y = 0.0
        waddle_tilt = 0.0
        wave_tilt = 0.0

        if self._esta_caminando:
            # Física de paso al caminar: rebote de zancada y vaivén lateral
            step_y = -abs(math.sin(self._distancia_caminar * 0.11)) * 4.8
            waddle_tilt = math.sin(self._distancia_caminar * 0.11) * 3.8
            bob_y = step_y + self._jump_y
        elif self._durmiendo:
            # Respiración más lenta y relajada de siesta
            bob_y = math.sin(self._t * 1.4) * 1.8 + self._jump_y
        elif self._pensando:
            # Flotación analítica
            bob_y = math.sin(self._t * 3.6) * 3.0 + self._jump_y
        elif self._saludando or self._comportamiento_idle == "SALUDAR":
            # Saludo alegre y suave en fase armónica (frecuencia natural 7.2 rad/s)
            t_sal = self._tiempo_saludo if self._saludando else self._tiempo_comportamiento
            wave_hop = -abs(math.sin(t_sal * 7.2)) * 3.6
            wave_tilt = math.sin(t_sal * 7.2) * 5.2
            bob_y = math.sin(self._t * 2.4) * 2.5 + wave_hop + self._jump_y
        else:
            # Flotación / levitación idle suave
            bob_y = math.sin(self._t * 2.4) * 4.2 + self._jump_y

        # Sombra de contacto 3D multicapa natural en el suelo
        factor_sombra = max(0.55, min(1.18, 1.0 - (bob_y / 24.0))) * self._squash_x
        w_sombra = (90.0 if self._esta_caminando else 96.0) * factor_sombra
        h_sombra = 13.0 * factor_sombra

        # Capa 1: Penumbra difusa suave ambiental
        grad_sombra = QRadialGradient(cx, cy_sombra, w_sombra / 2.0)
        grad_sombra.setColorAt(0.0, QColor(15, 23, 42, int(46 * factor_sombra)))
        grad_sombra.setColorAt(0.50, QColor(30, 41, 59, int(20 * factor_sombra)))
        grad_sombra.setColorAt(1.0, QColor(0, 0, 0, 0))

        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(grad_sombra)
        p.drawEllipse(QRectF(cx - w_sombra / 2.0, cy_sombra - h_sombra / 2.0, w_sombra, h_sombra))

        # Capa 2: Núcleo de Oclusión Ambiental (AO) nítido bajo los pies
        factor_ao = max(0.0, min(1.25, 1.0 - (bob_y / 14.0))) * self._squash_x
        if factor_ao > 0.05:
            w_ao = 48.0 * factor_ao
            h_ao = 6.5 * factor_ao
            grad_ao = QRadialGradient(cx, cy_sombra, w_ao / 2.0)
            grad_ao.setColorAt(0.0, QColor(15, 23, 42, int(95 * factor_ao)))
            grad_ao.setColorAt(0.70, QColor(15, 23, 42, int(35 * factor_ao)))
            grad_ao.setColorAt(1.0, QColor(15, 23, 42, 0))
            p.setBrush(grad_ao)
            p.drawEllipse(QRectF(cx - w_ao / 2.0, cy_sombra - h_ao / 2.0, w_ao, h_ao))

        # Capa 3: Onda expansiva de impacto en el suelo (Ground shockwave ripple ring)
        if self._ground_impact_t < 1.0:
            onda_prog = self._ground_impact_t
            r_x = (36.0 + onda_prog * 68.0) * self._squash_x
            r_y = 6.0 + onda_prog * 12.0
            alpha_onda = int(160.0 * (1.0 - onda_prog))
            pen_onda = QPen(QColor(14, 165, 233, alpha_onda), max(1.0, 2.4 * (1.0 - onda_prog)))
            p.setPen(pen_onda)
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawEllipse(QRectF(cx - r_x, cy_sombra - r_y, r_x * 2.0, r_y * 2.0))
            p.setPen(Qt.PenStyle.NoPen)

        if self._modo_3d_puro:
            if self._turntable_frames:
                # 1. RENDERIZADO 3D REAL TURNTABLE ULTRA-FLUIDO (360° Real de Utilín auténtico)
                num_frames = len(self._turntable_frames)
                # Invertir yaw_deg para que el giro hacia la derecha coincida con el cursor hacia la derecha
                ang_norm = (-self._yaw_3d) % 360.0
                idx_frame = int(round(ang_norm / (360.0 / num_frames))) % num_frames

                # Poses 3D articuladas realistas cuando está de frente:
                wave_tilt_3d = 0.0
                if idx_frame in (0, 1, 35) or abs(self._yaw_3d) < 24.0:
                    if self._saludando or self._comportamiento_idle == "SALUDAR":
                        pix_3d = self._pix_3d_wave
                        t_sal = self._tiempo_saludo if self._saludando else self._tiempo_comportamiento
                        wave_tilt_3d = math.sin(t_sal * 8.0) * 4.0
                    elif self._rascando or self._comportamiento_idle == "RASCAR":
                        pix_3d = self._pix_3d_rascar
                        t_ras = self._tiempo_rascar if self._rascando else self._tiempo_comportamiento
                        wave_tilt_3d = math.sin(t_ras * 10.0) * 2.8
                    elif self._durmiendo or self._parpadeando or self._caricia_purr_t > 0.0:
                        pix_3d = self._pix_3d_blink
                    else:
                        # Reposo neutral en 3D con ambos brazos abajo
                        pix_3d = self._pix_3d_reposo
                else:
                    pix_3d = self._turntable_frames[idx_frame]

                p.save()
                cy_pj = cy_sombra - 12.0 + bob_y
                p.translate(cx, cy_pj)
                p.rotate(self._tilt_deg + waddle_tilt + wave_tilt_3d)
                
                # Deformación squash & stretch orgánica con compresión sutil de pitch vertical
                factor_pitch = max(0.88, min(1.12, 1.0 - self._pitch_mirada * 0.025))
                p.scale(self._squash_x, self._squash_y * factor_pitch)

                ancho_pj = 152.0
                alto_pj = ancho_pj * (pix_3d.height() / pix_3d.width())
                p.drawPixmap(QRectF(-ancho_pj / 2.0, -alto_pj, ancho_pj, alto_pj).toRect(), pix_3d)

                p.restore()
            else:
                # Fallback a renderizado geométrico sintético
                renderizar_utilin_3d(
                    p,
                    cx,
                    cy_sombra - 75.0 + bob_y,
                    yaw_deg=self._yaw_3d,
                    pitch_deg=self._pitch_3d,
                    roll_deg=self._tilt_deg + waddle_tilt,
                    wave_arm=self._wave_arm_t,
                    walk=self._walk_cycle_t,
                    eye_dx=self._yaw_3d * 0.035,
                    eye_dy=self._pitch_3d * 0.035,
                    blink=bool(self._parpadeando or self._caricia_purr_t > 0.0 or self._durmiendo),
                    escala_x=self._squash_x,
                    escala_y=self._squash_y,
                )
        else:
            # 2. Modo Ilustración 2.5D Fallback (Original de Utilín intacto)
            pix_a_dibujar = self._pix_neutral
            es_caminata = False
            ancho_base = 146.0
            alto_base = 154.0

            if self._esta_caminando:
                es_caminata = True
                paso_idx = int(self._distancia_caminar / 24.0) % 2
                if self._direccion_caminar == -1:
                    pix_a_dibujar = self._pix_walk1_l if paso_idx == 0 else self._pix_walk2_l
                else:
                    pix_a_dibujar = self._pix_walk1 if paso_idx == 0 else self._pix_walk2
                ancho_base = 122.0
                alto_base = 154.0
            elif self._saludando or self._comportamiento_idle == "SALUDAR":
                t_sal = self._tiempo_saludo if self._saludando else self._tiempo_comportamiento
                fase_wave = math.sin(t_sal * 11.0)
                if fase_wave > -0.15 and not self._pix_wave.isNull():
                    pix_a_dibujar = self._pix_wave
                    ancho_base = 145.0
                    alto_base = 154.0
                else:
                    pix_a_dibujar = self._pix_neutral
                    ancho_base = 146.0
                    alto_base = 154.0
            else:
                # Reposo neutral e interactivo con la ilustración original 100% intacta (ojos originales)
                pix_a_dibujar = self._pix_neutral

            # Respiración elástica según siesta o vigilia
            if self._durmiendo:
                escala_x_respiracion = 1.04 - math.sin(self._t * 1.4) * 0.015
                escala_y_respiracion = 0.96 + math.sin(self._t * 1.4) * 0.015
            else:
                escala_x_respiracion = 1.0 + math.cos(self._t * 2.4) * 0.012
                escala_y_respiracion = 1.0 - math.cos(self._t * 2.4) * 0.012

            if not pix_a_dibujar.isNull():
                ancho_pj = ancho_base * escala_x_respiracion * self._squash_x
                alto_pj = alto_base * escala_y_respiracion * self._squash_y
                cy_pj = cy_sombra - (alto_pj / 2.0) - 2.0 + bob_y

                rotacion_total = self._tilt_deg + waddle_tilt + wave_tilt + self._gaze_tilt + self._tilt_mirada
                yaw_factor = self._gaze_tilt + self._tilt_mirada + (waddle_tilt * 0.45)
                pitch_actual = self._pitch_mirada

                t = QTransform()
                pivot_x = cx
                pivot_y = cy_pj + alto_pj * 0.40
                t.translate(pivot_x, pivot_y)

                # El sprite ya está orientado correctamente sin reflejar el rostro (sin espejo)
                # Deformación 3.5D de perspectiva angular (Yaw depth shear)
                shear_x = math.tan(math.radians(max(-16.0, min(16.0, yaw_factor)))) * 0.040
                t.shear(shear_x, 0.0)

                # Acortamiento de perspectiva vertical (Pitch foreshortening)
                pitch_scale_y = 1.0 - abs(pitch_actual) * 0.024
                t.scale(1.0, max(0.85, pitch_scale_y))

                # Rotación/balanceo 3D
                t.rotate(rotacion_total)
                t.translate(-pivot_x, -pivot_y)

                p.setTransform(t)
                rect_pj = QRectF(cx - ancho_pj / 2.0, cy_pj - alto_pj / 2.0, ancho_pj, alto_pj)
                p.drawPixmap(rect_pj.toRect(), pix_a_dibujar)

                # Brillo especular volumétrico 3D sobre la curvatura de la cúpula/cabeza
                hl_x = cx + yaw_factor * 2.2 - (ancho_pj * 0.07)
                hl_y = cy_pj - (alto_pj * 0.41) + (pitch_actual * 1.5)
                hl_w = ancho_pj * 0.38
                hl_h = alto_pj * 0.13

                grad_hl = QRadialGradient(hl_x, hl_y, hl_w * 0.5)
                grad_hl.setColorAt(0.0, QColor(255, 255, 255, 75))
                grad_hl.setColorAt(0.55, QColor(255, 255, 255, 26))
                grad_hl.setColorAt(1.0, QColor(255, 255, 255, 0))

                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(grad_hl)
                p.drawEllipse(QRectF(hl_x - hl_w / 2.0, hl_y - hl_h / 2.0, hl_w, hl_h))

                # Luz ambiental de rebote inferior 3D (Ground bounce light)
                bounce_y = cy_pj + (alto_pj * 0.38)
                bounce_w = ancho_pj * 0.42
                bounce_h = alto_pj * 0.10
                grad_bounce = QRadialGradient(cx, bounce_y, bounce_w * 0.5)
                grad_bounce.setColorAt(0.0, QColor(255, 255, 255, 28))
                grad_bounce.setColorAt(1.0, QColor(255, 255, 255, 0))
                p.setBrush(grad_bounce)
                p.drawEllipse(QRectF(cx - bounce_w / 2.0, bounce_y - bounce_h / 2.0, bounce_w, bounce_h))

                p.resetTransform()
            else:
                p.setPen(QColor("#003D95"))
                p.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, "🤖 Utilín")

        # Dibujar emotes flotantes activos (Corazoncitos, Estrellitas, Zzz, Notas)
        for em in self._emotes:
            tipo = em["tipo"]
            alpha = int(em["alpha"])
            if tipo == "heart":
                _dibujar_corazon(p, em["x"], em["y"], em["tamano"], alpha)
            elif tipo == "star":
                _dibujar_estrella(p, em["x"], em["y"], em["tamano"], alpha)
            elif tipo == "zzz":
                _dibujar_zzz(p, em["x"], em["y"], em["tamano"], alpha)
            elif tipo == "note":
                _dibujar_nota_musical(p, em["x"], em["y"], em["tamano"], alpha)
            elif tipo in ("sparkle", "destello"):
                _dibujar_destello(p, em["x"], em["y"], em["tamano"], alpha)

        p.end()


class MascotaWidget(QWidget):
    """Mascota de escritorio «UTILÍN» con arrastre libre a cualquier monitor y Asistente IA."""

    def __init__(
        self,
        *,
        al_restaurar: Callable[[], None] | None = None,
        al_finalizar: Callable[[], None] | None = None,
        al_pausar: Callable[[], None] | None = None,
        al_cerrar_definitivo: Callable[[], None] | None = None,
        srv_ia: Any = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(
            parent,
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool,
        )
        self.al_restaurar = al_restaurar
        self.al_finalizar = al_finalizar
        self.al_pausar = al_pausar
        self.al_cerrar_definitivo = al_cerrar_definitivo
        self.srv_ia = srv_ia
        self._hilos_ia: list[QThread] = []

        self.setWindowTitle("Utilín · Mascota de Control de Tiempos")
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

        self._arrastrando: bool = False
        self._drag_start_pos: QPoint = QPoint()
        self._widget_start_pos: QPoint = QPoint()
        self._ultimo_pos_raton: QPoint = QPoint()
        self._posicion_personalizada: QPoint | None = None
        self._suelo_anclaje: int | None = None

        # Autonomía de mascota virtual (estilo VS Code Pets)
        self._permitir_paseo_libre: bool = True
        self._caminando_autonomo: bool = False
        self._destino_x: int = 0
        self._temporizador_decision: float = 0.0
        self._tiempo_inactivo: float = 0.0
        self._cayendo: bool = False
        self._velocidad_caida: float = 0.0
        self._y_suelo: int = 0
        self._jugando_pelota: bool = False
        self._paso_pelota: int = 0
        self._origen_pelota_x: int = 0

        self._nombre_actividad: str | None = None
        self._segundos_actividad: int = 0
        self._globo_visible: bool = True
        self._temporizador_barks: float = random.uniform(600.0, 1200.0)
        self._contador_caricias: int = 0
        self._ultimo_hover_x: float | None = None
        self._ultimo_signo_hover: int = 0

        layout_raiz = QVBoxLayout(self)
        layout_raiz.setContentsMargins(4, 4, 4, 4)
        layout_raiz.setSpacing(0)
        layout_raiz.setAlignment(Qt.AlignmentFlag.AlignCenter)

        # 1. Globo de texto tipo cómic con colita y asistente IA
        self.globo = GloboTextoWidget(
            parent=self,
            al_cerrar=self.alternar_globo,
            al_pausar=al_pausar,
            al_enviar_chat=self._procesar_mensaje_chat,
        )
        if al_restaurar:
            self.globo.btn_abrir.clicked.connect(al_restaurar)
        if al_finalizar:
            self.globo.btn_finalizar.clicked.connect(al_finalizar)

        # Alias de compatibilidad
        self.lbl_reloj = self.globo.lbl_reloj
        self.lbl_actividad = self.globo.lbl_actividad
        self.btn_abrir = self.globo.btn_abrir
        self.btn_finalizar = self.globo.btn_finalizar
        self.btn_pausar = self.globo.btn_pausar
        self.btn_chat = self.globo.btn_chat

        layout_raiz.addWidget(self.globo, 0, Qt.AlignmentFlag.AlignCenter)

        # 2. Utilín con render 3D original y físicas fluidas
        self.lbl_mascota = UtilinRender3DWidget(self)
        self.lbl_mascota.setToolTip(
            "Utilín — Mascota Virtual de Control de Tiempos\n"
            "• Arrastra para moverme a cualquier sitio (¡caigo con gravedad!)\n"
            "• Doble clic para abrir la aplicación\n"
            "• Clic derecho para jugar, acariciar, saludar o rascarse la cabeza"
        )
        layout_raiz.addWidget(self.lbl_mascota, 0, Qt.AlignmentFlag.AlignCenter)

        # Timer de comportamiento autónomo continuo
        self._timer_autonomia = QTimer(self)
        self._timer_autonomia.setInterval(30)
        self._timer_autonomia.timeout.connect(self._actualizar_autonomia)
        self._timer_autonomia.start()

        self.adjustSize()
        self._posicionar_defecto()
        self._instalar_filtro_arrastre()

    def _procesar_mensaje_chat(self, pregunta: str) -> None:
        """Envía la pregunta al servicio de IA en segundo plano sin congelar la interfaz."""
        self.globo.mostrar_pensando()
        self.lbl_mascota.set_pensando(True)

        if not self.srv_ia:
            self.lbl_mascota.set_pensando(False)
            self.globo.mostrar_respuesta_ia("Servicio de IA no inicializado.")
            return

        hilo = HiloConsultaIA(self.srv_ia, pregunta, self)
        hilo.respuesta_lista.connect(self._al_recibir_respuesta_ia)
        hilo.finished.connect(lambda: self._limpiar_hilo(hilo))
        self._hilos_ia.append(hilo)
        hilo.start()

    def _limpiar_hilo(self, hilo: Any) -> None:
        """Elimina de forma segura la referencia al hilo terminado."""
        if hilo in self._hilos_ia:
            self._hilos_ia.remove(hilo)

    def _al_recibir_respuesta_ia(self, respuesta: Any) -> None:
        """Muestra la respuesta en el globo y hace que Utilín celebre con eureka bot."""
        self.lbl_mascota.set_pensando(False)
        self.lbl_mascota.activar_eureka()
        mensaje = getattr(respuesta, "mensaje", str(respuesta))
        accion = getattr(respuesta, "accion_ejecutada", None)
        datos = getattr(respuesta, "datos_accion", None)

        if accion in ("INICIAR_ACTIVIDAD", "FINALIZAR_ACTIVIDAD", "ABRIR_HERRAMIENTA", "CALCULAR", "ABRIR_PANTALLA"):
            self.lbl_mascota.activar_saltito()
            self.lbl_mascota.agregar_emote("sparkle")
        elif accion == "PAUSAR_ACTIVIDAD":
            self.lbl_mascota.agregar_emote("alert")
        elif accion in ("CREAR_RECORDATORIO", "CREAR_TAREA"):
            self.lbl_mascota.agregar_emote("sparkle")

        self.globo.mostrar_respuesta_ia(mensaje, accion_ejecutada=accion, datos_accion=datos)

    def _posicionar_defecto(self) -> None:
        """Ubica a Utilín en la esquina inferior derecha o en su posición guardada."""
        if self._posicion_personalizada is not None:
            self.move(self._posicion_personalizada)
            self._suelo_anclaje = self.y() + self.height()
            return

        pantalla = QApplication.primaryScreen()
        if pantalla:
            geom = pantalla.availableGeometry()
            ancho = self.sizeHint().width() or 214
            alto = self.sizeHint().height() or 270
            x = max(10, geom.right() - ancho - 30)
            y = max(10, geom.bottom() - alto - 35)
            self.move(x, y)
            self._suelo_anclaje = y + alto

    def restablecer_posicion(self) -> None:
        """Vuelve a colocar a Utilín en la esquina inferior derecha habitual."""
        self._posicion_personalizada = None
        self._suelo_anclaje = None
        self._posicionar_defecto()

    def mostrar_mascota(self) -> None:
        """Muestra a Utilín en el escritorio con sus físicas activas."""
        if self._posicion_personalizada is not None:
            self.move(self._posicion_personalizada)
        self.show()
        self.raise_()
        self.activateWindow()

    def ocultar_mascota(self) -> None:
        """Oculta a Utilín."""
        self.hide()

    def ajustar_tamano_dinamico(self) -> None:
        """Ajusta el tamaño de la ventana manteniendo la posición del suelo de Utilín."""
        if self._suelo_anclaje is None:
            self._suelo_anclaje = self.y() + self.height()

        self.adjustSize()
        nuevo_alto = self.height()
        nuevo_y = self._suelo_anclaje - nuevo_alto

        pantalla = QApplication.primaryScreen()
        if pantalla:
            geom = pantalla.availableGeometry()
            if nuevo_y < geom.top() + 10:
                nuevo_y = geom.top() + 10
        self.move(self.x(), nuevo_y)
        self._posicion_personalizada = self.pos()

    def actualizar_estado(
        self,
        nombre_actividad: str | None,
        segundos: int = 0,
    ) -> None:
        """Actualiza el globo de texto con el cronómetro y tarea en curso."""
        self._nombre_actividad = nombre_actividad
        self._segundos_actividad = max(0, int(segundos))
        self.lbl_mascota.set_tiene_actividad(bool(nombre_actividad))

        # Si está respondiendo la IA, no sobrescribir el texto de la respuesta
        if not self.globo._modo_respuesta_ia:
            self.globo.btn_abrir.setVisible(True)
            self.globo.btn_copiar.setVisible(False)
            self.globo.btn_volver_reloj.setVisible(False)
            self.globo.espaciador_izq.setVisible(True)
            self.globo.btn_chat.setVisible(not self.globo._modo_chat)

            if not self.globo._modo_chat:
                self.globo.setFixedWidth(self.globo._ancho_compacto)
                self.globo.lbl_actividad.setFixedWidth(264)
            else:
                self.globo.setFixedWidth(self.globo._ancho_expandido)
                self.globo.lbl_actividad.setFixedWidth(290)

            self.globo.scroll_mensaje.setFixedHeight(28)
            self.lbl_actividad.setAlignment(Qt.AlignmentFlag.AlignCenter)
            self.lbl_actividad.setStyleSheet(
                "color: #64748B; font-size: 10.5px; font-weight: 500; background: transparent; border: none; padding: 1px 2px;"
            )

            if nombre_actividad:
                tiempo_str = formatear_reloj_hms(self._segundos_actividad)
                self.lbl_reloj.setText(tiempo_str)
                self.lbl_reloj.setStyleSheet(
                    "color: #003D95; font-size: 13px; font-weight: 800; background: transparent; border: none;"
                )

                texto_nom = nombre_actividad.strip()
                if len(texto_nom) > 28:
                    self.lbl_actividad.setText(f"{texto_nom[:25]}…")
                else:
                    self.lbl_actividad.setText(texto_nom)
                self.lbl_actividad.setToolTip(f"Actividad en curso: {nombre_actividad}")
                self.btn_finalizar.setVisible(True)
                self.btn_pausar.setVisible(True)
            else:
                self.lbl_reloj.setText("¡Hola, soy Utilín!")
                self.lbl_reloj.setStyleSheet(
                    "color: #003D95; font-size: 11.5px; font-weight: 800; background: transparent; border: none;"
                )
                self.lbl_actividad.setText("Doble clic para abrir app")
                self.lbl_actividad.setToolTip("Sin actividad en curso · Doble clic para abrir Control de Tiempos")
                self.btn_finalizar.setVisible(False)
                self.btn_pausar.setVisible(False)

        self.globo.setVisible(self._globo_visible)
        self.ajustar_tamano_dinamico()

    def alternar_globo(self) -> None:
        """Muestra u oculta el globo de texto cómic."""
        self._globo_visible = not self._globo_visible
        self.globo.setVisible(self._globo_visible)
        self.ajustar_tamano_dinamico()

    # ------------------------------------------------------------------
    # Autonomía de Mascota Virtual (estilo VS Code Pets)
    # ------------------------------------------------------------------

    def _actualizar_autonomia(self) -> None:
        """Ciclo de vida autónomo: gravedad, paseos, siestas y juego."""
        dt = 0.030

        # Si el usuario lo está arrastrando con el ratón
        if self._arrastrando:
            self._tiempo_inactivo = 0.0
            return

        # Seguimiento de mirada 3D inteligente en 2 ejes (Yaw horizontal y Pitch vertical)
        try:
            pos_cursor = QCursor.pos()
            cx_mascota = self.x() + (self.width() // 2)
            cy_mascota = self.y() + (self.height() // 2)
            dist_x = pos_cursor.x() - cx_mascota
            dist_y = pos_cursor.y() - cy_mascota
            dist_total = math.hypot(dist_x, dist_y)

            if dist_total < 650 and not self.lbl_mascota._esta_caminando and not self.lbl_mascota._durmiendo:
                self.lbl_mascota.set_gaze_objetivo(max(-3.5, min(3.5, dist_x * 0.0075)))
                self.lbl_mascota.set_pitch_objetivo(max(-3.0, min(3.0, dist_y * 0.006)))
            else:
                self.lbl_mascota.set_gaze_objetivo(0.0)
                self.lbl_mascota.set_pitch_objetivo(0.0)
        except Exception:
            pass

        # 1. Física de caída libre con gravedad al soltarlo en el aire
        if self._cayendo:
            self._velocidad_caida += 1400.0 * dt
            nueva_y = self.y() + int(self._velocidad_caida * dt)
            if nueva_y >= self._y_suelo:
                nueva_y = self._y_suelo
                self._cayendo = False
                self._velocidad_caida = 0.0
                self.lbl_mascota.impacto_suelo()
                self.lbl_mascota.agregar_emote("star")
                self._suelo_anclaje = nueva_y + self.height()
            self.move(self.x(), nueva_y)
            self._posicion_personalizada = self.pos()
            return

        # 2. Si está jugando a la pelota
        if self._jugando_pelota:
            dist = self._destino_x - self.x()
            if abs(dist) > 5:
                paso = 3 if dist > 0 else -3
                self.move(self.x() + paso, self.y())
                self.lbl_mascota.registrar_movimiento(float(paso * 1.5))
            else:
                if self._paso_pelota == 1:
                    # Atrapó la pelota: salto y corazoncito
                    self.lbl_mascota.activar_saltito()
                    self.lbl_mascota.agregar_emote("heart")
                    self._paso_pelota = 2
                    self._destino_x = self._origen_pelota_x
                else:
                    # Regresó con la pelota
                    self._jugando_pelota = False
                    self._paso_pelota = 0
                    self.lbl_mascota.soltar_arrastre()
                    self.lbl_mascota.forzar_saludo()
            return

        # 3. Si está en paseo autónomo por la pantalla
        if self._caminando_autonomo:
            dist = self._destino_x - self.x()
            if abs(dist) > 4:
                paso = 2 if dist > 0 else -2
                self.move(self.x() + paso, self.y())
                self.lbl_mascota.registrar_movimiento(float(paso * 1.2))
            else:
                self._caminando_autonomo = False
                self.lbl_mascota.soltar_arrastre()
                self.lbl_mascota.forzar_saludo()
            return

        # 4. Modo Inactividad / Siesta
        self._tiempo_inactivo += dt
        if not self._nombre_actividad and not self.globo._modo_chat and self._tiempo_inactivo > 40.0:
            if not self.lbl_mascota._durmiendo:
                self.lbl_mascota.set_durmiendo(True)

        # Diálogos ambientales periódicos de oficina ("Barks" estilo NPC)
        if not self._nombre_actividad and not self.globo._modo_chat and not self.lbl_mascota._durmiendo:
            self._temporizador_barks -= dt
            if self._temporizador_barks <= 0.0:
                self._temporizador_barks = random.uniform(900.0, 1500.0)
                self.dar_consejo_ambientales()

        # 5. Toma de decisiones de paseo autónomo (cada 12-16 segundos)
        if self._permitir_paseo_libre and not self.lbl_mascota._durmiendo and not self.globo._modo_chat:
            self._temporizador_decision += dt
            if self._temporizador_decision >= 14.0:
                self._temporizador_decision = 0.0
                if random.random() < 0.45:
                    self.iniciar_paseo_autonomo()

    def iniciar_paseo_autonomo(self) -> None:
        """Elige un destino cercano para caminar libremente por la pantalla."""
        pantalla = QApplication.primaryScreen()
        if not pantalla:
            return
        geom = pantalla.availableGeometry()
        ancho = self.width() or 220
        desplazamiento = random.choice([-110, -70, 70, 110])
        nuevo_x = max(geom.left() + 20, min(geom.right() - ancho - 20, self.x() + desplazamiento))
        if abs(nuevo_x - self.x()) > 25:
            self._destino_x = nuevo_x
            self._caminando_autonomo = True

    def jugar_pelota(self) -> None:
        """Lanza una pelota para que Utilín corra tras ella y la traiga feliz."""
        self.lbl_mascota.despertar()
        self._tiempo_inactivo = 0.0
        self._caminando_autonomo = False
        pantalla = QApplication.primaryScreen()
        geom = pantalla.availableGeometry() if pantalla else None

        self._origen_pelota_x = self.x()
        offset = 130 if (geom and self.x() - 130 < geom.left() + 40) else -130
        self._destino_x = self.x() + offset
        self._jugando_pelota = True
        self._paso_pelota = 1
        self.lbl_mascota.activar_saltito()

    def acariciar(self) -> None:
        """Le da caricias y afecto a Utilín con ronroneo elástico 3D y corazoncitos."""
        self._tiempo_inactivo = 0.0
        self.lbl_mascota.acariciar()

    def dar_consejo_ambientales(self) -> None:
        """Muestra un consejo amable y espontáneo de salud laboral o motivación en el globo."""
        barks = [
            ("¡Recuerda tomar un poco de agua fresca! 💧 Tu mente te lo agradecerá.", "heart"),
            ("Chequeo de postura: relaja los hombros y alinea la espalda. 🧘‍♂️", "star"),
            ("Regla 20-20-20: mira a lo lejos por 20 segundos para relajar la vista. 👀✨", "sparkle"),
            ("¡Excelente ritmo de trabajo! Cada paso cuenta hacia la meta. 🚀", "star"),
            ("Si una tarea se hace pesada, divídela en metas pequeñas. ¡Tú puedes! 📋⚡", "sparkle"),
            ("Respira profundo... un segundo de calma recarga tu energía al 100%. ☕", "heart"),
            ("¡Mucho éxito con tus labores de hoy! Aquí estoy acompañándote. ✨🙌", "note"),
        ]
        frase, emote = random.choice(barks)
        self.lbl_mascota.despertar()
        self.lbl_mascota.activar_saltito()
        self.lbl_mascota.agregar_emote(emote)
        if not self.globo._modo_chat:
            self.globo.mostrar_respuesta_ia(frase, accion_ejecutada=None)
            QTimer.singleShot(9000, self._auto_cerrar_bark)

    def _auto_cerrar_bark(self) -> None:
        """Restaura la vista del cronómetro tras un consejo ambiental si el usuario no abrió chat."""
        if self.globo._modo_respuesta_ia and not self.globo._modo_chat:
            self.globo.volver_a_cronometro()

    def alternar_paseo_libre(self, activo: bool) -> None:
        """Habilita o deshabilita los paseos autónomos de Utilín."""
        self._permitir_paseo_libre = activo
        if not activo and self._caminando_autonomo:
            self._caminando_autonomo = False
            self.lbl_mascota.soltar_arrastre()

    def alternar_siesta(self) -> None:
        """Envía a dormir o despierta manualmente a Utilín."""
        if self.lbl_mascota._durmiendo:
            self.lbl_mascota.despertar()
            self._tiempo_inactivo = 0.0
        else:
            self.lbl_mascota.set_durmiendo(True)

    def rascar_cabeza(self) -> None:
        """Acción interactiva para rascarse la cabeza con la mano."""
        self.lbl_mascota.forzar_rascar()

    def _alternar_modo_render_3d(self) -> None:
        """Alterna entre el renderizado 3D real 360° y la ilustración 2.5D."""
        self.lbl_mascota._modo_3d_puro = not self.lbl_mascota._modo_3d_puro
        if self.lbl_mascota._modo_3d_puro:
            self.lbl_mascota.agregar_emote("sparkle")
        else:
            self.lbl_mascota.agregar_emote("heart")
        self.lbl_mascota.update()

    # ------------------------------------------------------------------
    # Arrastre suave con física de inercia e inclinación
    # ------------------------------------------------------------------

    def _instalar_filtro_arrastre(self) -> None:
        self.installEventFilter(self)
        for hijo in self.findChildren(QWidget):
            if not isinstance(hijo, QPushButton):
                hijo.installEventFilter(self)

    def eventFilter(self, objeto: QObject, evento: QEvent) -> bool:
        t = evento.type()

        if t == QEvent.Type.MouseButtonPress:
            ev: QMouseEvent = evento
            if ev.button() == Qt.MouseButton.LeftButton:
                self._tiempo_inactivo = 0.0
                if self.lbl_mascota._durmiendo:
                    self.lbl_mascota.despertar()
                if self._caminando_autonomo or self._jugando_pelota:
                    self._caminando_autonomo = False
                    self._jugando_pelota = False
                    self.lbl_mascota.soltar_arrastre()

                self._arrastrando = True
                self._cayendo = False
                self._drag_start_pos = ev.globalPosition().toPoint()
                self._widget_start_pos = self.pos()
                self._ultimo_pos_raton = ev.globalPosition().toPoint()
                self.setCursor(Qt.CursorShape.ClosedHandCursor)
                self.lbl_mascota.activar_saltito()
                return False

        elif t == QEvent.Type.MouseMove:
            if self._arrastrando:
                ev_m: QMouseEvent = evento
                pos_actual = ev_m.globalPosition().toPoint()
                delta_global = pos_actual - self._drag_start_pos
                nueva_pos = self._widget_start_pos + delta_global
                self.move(nueva_pos)
                self._posicion_personalizada = nueva_pos

                # Calcular desplazamiento horizontal y notificar a Utilín (caminata izq/der)
                vx = float(pos_actual.x() - self._ultimo_pos_raton.x())
                self._ultimo_pos_raton = pos_actual
                self.lbl_mascota.registrar_movimiento(vx)
                return True
            else:
                # Detección táctil de caricias al pasar el mouse por encima repetidamente
                ev_m = evento
                if objeto in (self.lbl_mascota, self):
                    pos_loc = ev_m.position().x() if hasattr(ev_m, "position") else ev_m.x()
                    if self._ultimo_hover_x is not None:
                        dx_hover = pos_loc - self._ultimo_hover_x
                        if abs(dx_hover) > 5:
                            signo = 1 if dx_hover > 0 else -1
                            if self._ultimo_signo_hover != 0 and signo != self._ultimo_signo_hover:
                                self._contador_caricias += 1
                                if self._contador_caricias >= 3:
                                    self._contador_caricias = 0
                                    self.acariciar()
                            self._ultimo_signo_hover = signo
                    self._ultimo_hover_x = pos_loc

        elif t == QEvent.Type.MouseButtonRelease:
            if self._arrastrando:
                self._arrastrando = False
                self.setCursor(Qt.CursorShape.PointingHandCursor)
                self._posicion_personalizada = self.pos()
                self._suelo_anclaje = self.y() + self.height()
                self.lbl_mascota.soltar_arrastre()

                pantalla = QApplication.primaryScreen()
                if pantalla:
                    geom = pantalla.availableGeometry()
                    alto = self.height() or 270
                    suelo = geom.bottom() - alto - 35
                    # Si el usuario lo soltó en el aire, caer con gravedad hasta el suelo
                    if self.y() < suelo - 30:
                        self._cayendo = True
                        self._velocidad_caida = 0.0
                        self._y_suelo = suelo

        elif t == QEvent.Type.MouseButtonDblClick:
            ev_d: QMouseEvent = evento
            if ev_d.button() == Qt.MouseButton.LeftButton:
                if self.al_restaurar:
                    self.al_restaurar()
                return True

        elif t == QEvent.Type.Wheel:
            if self.lbl_mascota._modo_3d_puro:
                self.lbl_mascota.wheelEvent(evento)
                return True

        return super().eventFilter(objeto, evento)

    def wheelEvent(self, event) -> None:
        if self.lbl_mascota._modo_3d_puro:
            self.lbl_mascota.wheelEvent(event)
            return
        super().wheelEvent(event)

    def mouseDoubleClickEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            if self.al_restaurar:
                self.al_restaurar()
            event.accept()
        else:
            super().mouseDoubleClickEvent(event)

    def contextMenuEvent(self, event) -> None:
        """Menú contextual de Utilín."""
        menu = QMenu(self)
        menu.setStyleSheet(
            "QMenu { background-color: #FFFFFF; border: 1px solid #CBD5E1; border-radius: 8px; padding: 4px; } "
            "QMenu::item { padding: 6px 14px; border-radius: 4px; font-size: 11px; color: #0F172A; } "
            "QMenu::item:selected { background-color: #EFF6FF; color: #003D95; font-weight: 600; } "
            "QMenu::separator { height: 1px; background-color: #E2E8F0; margin: 4px 6px; }"
        )

        act_abrir = menu.addAction(obtener_icono("window", color="#003D95", tamano=14), "Abrir Control de Tiempos")
        if self.al_restaurar:
            act_abrir.triggered.connect(self.al_restaurar)

        act_saludar = menu.addAction(obtener_icono("sparkles", color="#0284C7", tamano=14), "Saludar")
        act_saludar.triggered.connect(self.lbl_mascota.forzar_saludo)

        act_rascar = menu.addAction(obtener_icono("smile", color="#7C3AED", tamano=14), "Rascarse la cabeza")
        act_rascar.triggered.connect(self.lbl_mascota.forzar_rascar)

        act_caricia = menu.addAction(obtener_icono("heart", color="#E11D48", tamano=14), "Acariciar a Utilín")
        act_caricia.triggered.connect(self.acariciar)

        act_consejo = menu.addAction(obtener_icono("help", color="#F59E0B", tamano=14), "Consejo de Utilín")
        act_consejo.triggered.connect(self.dar_consejo_ambientales)

        act_pelota = menu.addAction(obtener_icono("play", color="#F59E0B", tamano=14), "Jugar con la pelota")
        act_pelota.triggered.connect(self.jugar_pelota)

        act_paseo = menu.addAction(obtener_icono("zap", color="#64748B", tamano=14), "Paseo autónomo libre")
        act_paseo.setCheckable(True)
        act_paseo.setChecked(self._permitir_paseo_libre)
        act_paseo.toggled.connect(self.alternar_paseo_libre)

        act_render = menu.addAction(
            obtener_icono("eye", color="#003D95", tamano=14),
            "Cambiar a Ilustración 2.5D" if self.lbl_mascota._modo_3d_puro else "Activar Modo 3D Real (360°)",
        )
        act_render.triggered.connect(self._alternar_modo_render_3d)

        act_siesta = menu.addAction(
            obtener_icono("clock", color="#6366F1", tamano=14),
            "Despertar" if self.lbl_mascota._durmiendo else "Enviar a dormir",
        )
        act_siesta.triggered.connect(self.alternar_siesta)

        if self._nombre_actividad:
            menu.addSeparator()
            tiempo_str = formatear_reloj_hms(self._segundos_actividad)
            act_info = menu.addAction(obtener_icono("clock", color="#003D95", tamano=14), f"{self._nombre_actividad} ({tiempo_str})")
            act_info.setEnabled(False)

            if self.al_pausar:
                act_pausa = menu.addAction(obtener_icono("pause", color="#92400E", tamano=14), "Pausar actividad en curso")
                act_pausa.triggered.connect(self.al_pausar)

            if self.al_finalizar:
                act_fin = menu.addAction(obtener_icono("stop", color="#DC2626", tamano=14), "Finalizar tarea en curso")
                act_fin.triggered.connect(self.al_finalizar)

        menu.addSeparator()
        act_globo = menu.addAction(
            "Ocultar globo de texto" if self._globo_visible else "Mostrar globo de texto"
        )
        act_globo.triggered.connect(self.alternar_globo)

        act_pos = menu.addAction(obtener_icono("minimize", color="#64748B", tamano=14), "Reubicar en esquina inferior derecha")
        act_pos.triggered.connect(self.restablecer_posicion)

        menu.addSeparator()
        act_salir = menu.addAction(obtener_icono("x", color="#DC2626", tamano=14), "Salir por completo")
        if self.al_cerrar_definitivo:
            act_salir.triggered.connect(self.al_cerrar_definitivo)

        menu.exec(event.globalPos())

    def closeEvent(self, event) -> None:
        """Detiene timers y libera recursos al cerrar el widget."""
        if hasattr(self, "_timer_autonomia") and self._timer_autonomia:
            self._timer_autonomia.stop()
        if hasattr(self, "lbl_mascota") and hasattr(self.lbl_mascota, "_timer_anim") and self.lbl_mascota._timer_anim:
            self.lbl_mascota._timer_anim.stop()
        if hasattr(self, "globo") and hasattr(self.globo, "_timer_reloj") and self.globo._timer_reloj:
            self.globo._timer_reloj.stop()

        for h in list(self._hilos_ia):
            if h.isRunning():
                h.quit()
                h.wait(200)
        self._hilos_ia.clear()
        super().closeEvent(event)
