"""Icono en la bandeja del sistema y coordinador periódico de recordatorios (RF-04, RF-12).

Incluye:
- ``IconoBandeja``: icono en el system tray de Windows con menú contextual para
  mostrar/ocultar la ventana principal, abrir recordatorios y salir.
- ``CoordinadorRecordatoriosUI``: evalúa cada 5 segundos (y al arrancar) tanto los
  recordatorios programados como los avisos operativos de jornada, respetando el
  sonido individual configurado por el usuario para cada tipo de notificación.
"""

from __future__ import annotations

import os

from PySide6.QtCore import QObject, Qt, QTimer
from PySide6.QtGui import QAction, QColor, QIcon, QLinearGradient, QPainter, QPen, QPixmap
from PySide6.QtWidgets import QApplication, QMainWindow, QMenu, QSystemTrayIcon

from config import rutas
from data.db import BaseDatos
from data.models import Actividad
from data.repositorios.configuracion import RepoConfiguracion
from services.recordatorios import AvisoRecordatorio, ServicioRecordatorios, TipoAviso
from services.recordatorios_programados import (
    AlertaRecordatorioProgramado,
    ServicioRecordatoriosProgramados,
    rutas_candidatas_db_legada,
)
from ui.dialogo_recordatorio import DialogoRecordatorio
from ui.notificador_recordatorios import (
    DialogoAlertaRecordatorio,
    asegurar_iconos_prioridad,
    enviar_notificacion_recordatorio,
)
from ui.sonido import (
    TONOS_DEFECTO_POR_CLAVE,
    clave_tono_para_aviso,
    clave_tono_para_prioridad_recordatorio,
    detener_sonidos,
    reproducir_tono_aviso,
)


def _dibujar_pixmap_icono(tamano: int) -> QPixmap:
    """Dibuja el logo corporativo de Control de Tiempos (cronómetro Gente Util) a cualquier resolución."""
    pix = QPixmap(tamano, tamano)
    pix.fill(QColor(0, 0, 0, 0))
    p = QPainter(pix)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)

    s = float(tamano)
    margen = max(2.0, s * 0.06)
    lado = s - 2.0 * margen
    radio = s * 0.24

    grad = QLinearGradient(0, margen, 0, s - margen)
    grad.setColorAt(0.0, QColor("#003D95"))
    grad.setColorAt(1.0, QColor("#00265E"))
    p.setBrush(grad)
    p.setPen(QPen(QColor("#3B82F6"), max(1.0, s * 0.03)))
    p.drawRoundedRect(int(margen), int(margen), int(lado), int(lado), radio, radio)

    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor("#F59E0B"))
    corona_w = max(4.0, s * 0.22)
    corona_h = max(2.0, s * 0.08)
    p.drawRoundedRect(
        int((s - corona_w) / 2.0),
        int(s * 0.13),
        int(corona_w),
        int(corona_h),
        2.0,
        2.0,
    )

    cx = s / 2.0
    cy = s * 0.54
    r_aro = s * 0.29
    pen_aro = QPen(QColor("#FFFFFF"), max(1.8, s * 0.07))
    pen_aro.setCapStyle(Qt.PenCapStyle.RoundCap)
    p.setPen(pen_aro)
    p.setBrush(QColor(15, 23, 42, 95))
    p.drawEllipse(int(cx - r_aro), int(cy - r_aro), int(r_aro * 2), int(r_aro * 2))

    pen_min = QPen(QColor("#FFFFFF"), max(1.6, s * 0.065))
    pen_min.setCapStyle(Qt.PenCapStyle.RoundCap)
    p.setPen(pen_min)
    p.drawLine(int(cx), int(cy), int(cx), int(cy - r_aro * 0.62))

    pen_seg = QPen(QColor("#34D399"), max(1.6, s * 0.065))
    pen_seg.setCapStyle(Qt.PenCapStyle.RoundCap)
    p.setPen(pen_seg)
    p.drawLine(int(cx), int(cy), int(cx + r_aro * 0.56), int(cy + r_aro * 0.22))

    r_centro = max(1.5, s * 0.05)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor("#F59E0B"))
    p.drawEllipse(
        int(cx - r_centro), int(cy - r_centro), int(r_centro * 2), int(r_centro * 2)
    )

    p.end()
    return pix


def crear_icono_app() -> QIcon:
    """Genera el icono multi-resolución de la aplicación (cronómetro) y guarda ``icono_app.ico``."""
    icono = QIcon()
    for tam in (16, 24, 32, 48, 64, 128, 256):
        icono.addPixmap(_dibujar_pixmap_icono(tam))
    ruta_ico = rutas.carpeta_assets() / "icono_app.ico"
    if not ruta_ico.exists():
        try:
            _dibujar_pixmap_icono(256).save(str(ruta_ico), "ICO")
        except Exception:
            pass
    return icono


class IconoBandeja(QSystemTrayIcon):
    """Icono en la bandeja del sistema con acceso rápido a la ventana y notificaciones clicables."""

    def __init__(self, ventana: QMainWindow) -> None:
        super().__init__(crear_icono_app(), ventana)
        self.ventana = ventana
        self.ultima_ruta_notificacion: str = "hoy"
        self.setToolTip(rutas.NOMBRE_VISIBLE)

        menu = QMenu()
        self.accion_mostrar = QAction("Abrir Control de Tiempos", menu)
        self.accion_mostrar.triggered.connect(self.mostrar_ventana)
        menu.addAction(self.accion_mostrar)

        self.accion_recordatorios = QAction("Recordatorios programados", menu)
        self.accion_recordatorios.triggered.connect(self._abrir_recordatorios)
        menu.addAction(self.accion_recordatorios)

        self.accion_mascota = QAction("Mascota de escritorio", menu)
        self.accion_mascota.triggered.connect(self._alternar_mascota)
        menu.addAction(self.accion_mascota)

        menu.addSeparator()
        self.accion_salir = QAction("Salir por completo", menu)
        self.accion_salir.triggered.connect(self._salir)
        menu.addAction(self.accion_salir)

        self.setContextMenu(menu)
        self.activated.connect(self._al_activar)
        self.messageClicked.connect(self._al_clic_notificacion)

    def mostrar_ventana(self) -> None:
        if hasattr(self.ventana, "restaurar_desde_mascota"):
            self.ventana.restaurar_desde_mascota()
        else:
            self.ventana.showNormal()
            self.ventana.raise_()
            self.ventana.activateWindow()

    def _abrir_recordatorios(self) -> None:
        if hasattr(self.ventana, "navegar_a_pantalla"):
            self.ventana.navegar_a_pantalla("recordatorios")
        else:
            self.mostrar_ventana()

    def _al_clic_notificacion(self) -> None:
        if self.ultima_ruta_notificacion and hasattr(self.ventana, "navegar_a_pantalla"):
            self.ventana.navegar_a_pantalla(self.ultima_ruta_notificacion)
        else:
            self.mostrar_ventana()

    def _alternar_mascota(self) -> None:
        if hasattr(self.ventana, "mascota_widget") and self.ventana.mascota_widget:
            if self.ventana.mascota_widget.isVisible():
                self.ventana.mascota_widget.ocultar_mascota()
            else:
                self.ventana._tick_reloj()
                self.ventana.mascota_widget.mostrar_mascota()

    def _al_activar(self, razon: QSystemTrayIcon.ActivationReason) -> None:
        if razon in (
            QSystemTrayIcon.ActivationReason.Trigger,
            QSystemTrayIcon.ActivationReason.DoubleClick,
        ):
            self.mostrar_ventana()

    def _salir(self) -> None:
        if hasattr(self.ventana, "cerrar_definitivo"):
            self.ventana.cerrar_definitivo()
            return
        if hasattr(self.ventana, "coordinador_recordatorios") and self.ventana.coordinador_recordatorios:
            self.ventana.coordinador_recordatorios.detener()
        if hasattr(self.ventana, "timer_reloj") and self.ventana.timer_reloj:
            self.ventana.timer_reloj.stop()
        detener_sonidos()
        if hasattr(self.ventana, "mascota_widget") and self.ventana.mascota_widget:
            self.ventana.mascota_widget.close()
        self.hide()
        QApplication.quit()


class CoordinadorRecordatoriosUI(QObject):
    """Evalúa periódicamente los recordatorios y lanza el aviso visual + sonoro configurado."""

    def __init__(
        self,
        bd: BaseDatos,
        ventana: QMainWindow,
        bandeja: IconoBandeja | None = None,
        *,
        intervalo_chequeo_ms: int = 5_000,
    ) -> None:
        super().__init__(ventana)
        self.bd = bd
        self.ventana = ventana
        self.bandeja = bandeja
        self._dialogo_abierto: DialogoRecordatorio | None = None
        self._dialogos_programados: list[DialogoAlertaRecordatorio] = []
        self.ultimas_alertas_programadas: list[AlertaRecordatorioProgramado] = []
        self._rutas_iconos_prio: dict[str, str] = {}
        self._estado_recordatorios = ServicioRecordatorios.__new__(ServicioRecordatorios)
        self._estado_recordatorios._momento_aviso_continuidad_abierto = None
        self._estado_recordatorios._actividad_aviso_continuidad_id = None
        self._estado_recordatorios._finalizacion_notificada_ids = set()
        self._estado_recordatorios._almuerzo_notificado_fecha = None
        self._estado_recordatorios._salida_notificada_fecha = None
        self._estado_recordatorios._ultimo_aviso_sin_actividad = None

        self._importar_recordatorios_legados_una_vez()

        self.timer = QTimer(self)
        self.timer.setInterval(intervalo_chequeo_ms)
        self.timer.timeout.connect(self.verificar_ahora)

    def _importar_recordatorios_legados_una_vez(self) -> None:
        """Importa automáticamente ``recordatorios.db`` de la app anterior si contiene registros."""
        if os.environ.get(rutas.ENV_DATA_DIR) or os.environ.get("PYTEST_CURRENT_TEST"):
            return
        try:
            with self.bd.sesion() as s:
                cfg = RepoConfiguracion(s)
                if cfg.obtener_bool("recordatorios.legados_importados", False):
                    return
                srv_prog = ServicioRecordatoriosProgramados(s)
                for candidata in rutas_candidatas_db_legada():
                    if candidata.is_file():
                        srv_prog.importar_desde_sqlite(candidata)
                        cfg.guardar("recordatorios.legados_importados", "true")
                        break
        except Exception:
            pass

    def _vincular_servicio(self, s) -> ServicioRecordatorios:
        srv = ServicioRecordatorios(s)
        srv._momento_aviso_continuidad_abierto = (
            self._estado_recordatorios._momento_aviso_continuidad_abierto
        )
        srv._actividad_aviso_continuidad_id = (
            self._estado_recordatorios._actividad_aviso_continuidad_id
        )
        srv._finalizacion_notificada_ids = self._estado_recordatorios._finalizacion_notificada_ids
        srv._almuerzo_notificado_fecha = self._estado_recordatorios._almuerzo_notificado_fecha
        srv._salida_notificada_fecha = self._estado_recordatorios._salida_notificada_fecha
        srv._ultimo_aviso_sin_actividad = self._estado_recordatorios._ultimo_aviso_sin_actividad
        return srv

    def _guardar_estado(self, srv: ServicioRecordatorios) -> None:
        self._estado_recordatorios._momento_aviso_continuidad_abierto = (
            srv._momento_aviso_continuidad_abierto
        )
        self._estado_recordatorios._actividad_aviso_continuidad_id = (
            srv._actividad_aviso_continuidad_id
        )
        self._estado_recordatorios._finalizacion_notificada_ids = srv._finalizacion_notificada_ids
        self._estado_recordatorios._almuerzo_notificado_fecha = srv._almuerzo_notificado_fecha
        self._estado_recordatorios._salida_notificada_fecha = srv._salida_notificada_fecha
        self._estado_recordatorios._ultimo_aviso_sin_actividad = srv._ultimo_aviso_sin_actividad

    def iniciar(self) -> None:
        self.timer.start()
        # Evaluación inicial suave al abrir la app para no esperar todo el intervalo
        QTimer.singleShot(900, self._verificacion_inicial_segura)

    def _verificacion_inicial_segura(self) -> None:
        if self.timer.isActive():
            self.verificar_ahora()

    def detener(self) -> None:
        self.timer.stop()
        for dlg in list(self._dialogos_programados):
            if dlg.isVisible():
                dlg.close()
        self._dialogos_programados.clear()

    def verificar_ahora(self) -> list[AvisoRecordatorio]:
        """Ejecuta una pasada de evaluación priorizando recordatorios programados."""
        with self.bd.sesion() as s:
            cfg = RepoConfiguracion(s)
            sonido_on = cfg.obtener_bool("aviso.sonido", True)
            volumen = cfg.obtener_int("aviso.volumen", 70)
            estilo = cfg.obtener("aviso.estilo", "ambos") or "ambos"
            tonos_config = {
                clave: (cfg.obtener(clave, defecto) or defecto)
                for clave, defecto in TONOS_DEFECTO_POR_CLAVE.items()
            }

            alertas_prog = ServicioRecordatoriosProgramados(s).evaluar_y_marcar_vencidos()

            srv = self._vincular_servicio(s)
            avisos = srv.evaluar()
            self._guardar_estado(srv)

        self.ultimas_alertas_programadas = alertas_prog
        tray_disponible = bool(self.bandeja and self.bandeja.isSystemTrayAvailable())
        sonido_prog_emitido = False

        # 1. Máxima prioridad: Recordatorios Programados por el usuario
        if alertas_prog:
            if not self._rutas_iconos_prio:
                self._rutas_iconos_prio = asegurar_iconos_prioridad()

            for alerta in alertas_prog:
                clave_rec = clave_tono_para_prioridad_recordatorio(alerta.prioridad)
                tono_rec = tonos_config.get(clave_rec, TONOS_DEFECTO_POR_CLAVE[clave_rec])

                if self.bandeja is not None:
                    self.bandeja.ultima_ruta_notificacion = "recordatorios"

                # Mostrar siempre en bandeja si estilo es 'notificacion' o 'ambos',
                # o si la ventana principal está oculta/minimizada para que nunca pase desapercibido
                ventana_oculta = (
                    self.ventana is None
                    or not self.ventana.isVisible()
                    or self.ventana.isMinimized()
                )
                usar_bandeja = tray_disponible and (
                    estilo in ("notificacion", "ambos") or ventana_oculta
                )

                enviar_notificacion_recordatorio(
                    alerta,
                    bandeja=self.bandeja if usar_bandeja else None,
                    sonido_habilitado=(sonido_on and not sonido_prog_emitido),
                    tono=tono_rec,
                    volumen=volumen,
                    rutas_iconos=self._rutas_iconos_prio,
                )
                sonido_prog_emitido = True

                mascota = getattr(self.ventana, "mascota_widget", None)
                if mascota is not None and mascota.isVisible() and hasattr(mascota, "lbl_mascota"):
                    mascota.lbl_mascota.activar_saltito()

                if estilo in ("ventana", "ambos"):
                    self._mostrar_dialogo_recordatorio_programado(alerta)

            pantalla_rec = getattr(self.ventana, "_pantalla_recordatorios", None)
            if pantalla_rec is not None and hasattr(pantalla_rec, "refrescar"):
                pantalla_rec.refrescar()
            if hasattr(self.ventana, "actualizar_badge_recordatorios"):
                self.ventana.actualizar_badge_recordatorios()

        # 2. Avisos operativos de jornada y cronómetro (sin pisar el audio de un recordatorio programado)
        sonido_emitido = sonido_prog_emitido
        for aviso in avisos:
            clave = clave_tono_para_aviso(aviso.tipo, aviso.es_repeticion_sin_respuesta)
            tono_aviso = tonos_config.get(clave, TONOS_DEFECTO_POR_CLAVE[clave])

            if not sonido_emitido:
                reproducir_tono_aviso(
                    habilitado=sonido_on,
                    es_repeticion=aviso.es_repeticion_sin_respuesta,
                    tono=tono_aviso,
                    volumen=volumen,
                )
                sonido_emitido = True

            if estilo in ("notificacion", "ambos") and tray_disponible:
                if self.bandeja is not None:
                    self.bandeja.ultima_ruta_notificacion = (
                        "cierre" if aviso.tipo == TipoAviso.SALIDA else "hoy"
                    )
                self.bandeja.showMessage(
                    aviso.titulo,
                    aviso.mensaje,
                    QSystemTrayIcon.MessageIcon.Information,
                    6000,
                )

            if estilo in ("ventana", "ambos") or aviso.tipo == TipoAviso.CONTINUIDAD:
                self._mostrar_dialogo_continuidad(aviso, mostrar_tray_si_ocupado=tray_disponible)

        return avisos

    def _mostrar_dialogo_recordatorio_programado(
        self, alerta: AlertaRecordatorioProgramado
    ) -> None:
        usar_padre = (
            self.ventana is not None
            and self.ventana.isVisible()
            and not self.ventana.isMinimized()
        )
        padre = self.ventana if usar_padre else None
        dlg = DialogoAlertaRecordatorio(
            alerta,
            al_accion=self._procesar_accion_recordatorio_programado,
            parent=padre,
        )
        if padre is None and self.ventana is not None:
            app = QApplication.instance()
            if app is None or not app.styleSheet():
                dlg.setStyleSheet(self.ventana.styleSheet())
        self._dialogos_programados.append(dlg)
        dlg.finished.connect(lambda _res, d=dlg: self._al_cerrar_dialogo_programado(d))
        dlg.show()
        dlg.raise_()
        dlg.activateWindow()
        QApplication.alert(dlg, 0)

    def _al_cerrar_dialogo_programado(self, dlg: DialogoAlertaRecordatorio) -> None:
        if dlg in self._dialogos_programados:
            self._dialogos_programados.remove(dlg)
        dlg.deleteLater()

    def _procesar_accion_recordatorio_programado(
        self, recordatorio_id: int, accion: str, minutos: int = 10
    ) -> None:
        if accion == DialogoAlertaRecordatorio.ACCION_ENTENDIDO:
            return
        iniciar_hoy = False
        with self.bd.sesion() as s:
            srv = ServicioRecordatoriosProgramados(s)
            if accion == DialogoAlertaRecordatorio.ACCION_COMPLETAR:
                srv.marcar_completado(recordatorio_id, True)
            elif accion == DialogoAlertaRecordatorio.ACCION_POSPONER:
                srv.posponer(recordatorio_id, minutos=max(1, int(minutos)))
            elif accion == DialogoAlertaRecordatorio.ACCION_CRONOMETRO:
                srv.convertir_en_actividad_en_curso(recordatorio_id)
                iniciar_hoy = True
        pantalla_rec = getattr(self.ventana, "_pantalla_recordatorios", None)
        if pantalla_rec is not None and hasattr(pantalla_rec, "refrescar"):
            pantalla_rec.refrescar()
        if hasattr(self.ventana, "actualizar_badge_recordatorios"):
            self.ventana.actualizar_badge_recordatorios()
        if iniciar_hoy and self.ventana is not None:
            if hasattr(self.ventana, "pantalla_hoy"):
                self.ventana.pantalla_hoy.refrescar()
            if hasattr(self.ventana, "navegar_a_pantalla"):
                self.ventana.navegar_a_pantalla("hoy")
            if hasattr(self.ventana, "_tick_reloj"):
                self.ventana._tick_reloj()

    def _mostrar_dialogo_continuidad(
        self, aviso: AvisoRecordatorio, *, mostrar_tray_si_ocupado: bool = True
    ) -> None:
        if self._dialogo_abierto is not None and self._dialogo_abierto.isVisible():
            if aviso.tipo == TipoAviso.CONTINUIDAD:
                if self._dialogo_abierto.aviso.tipo == TipoAviso.CONTINUIDAD:
                    self._dialogo_abierto.actualizar_aviso(aviso)
                    self._dialogo_abierto.raise_()
                    self._dialogo_abierto.activateWindow()
                    QApplication.alert(self._dialogo_abierto, 0)
                    return
                self._dialogo_abierto.close()
            else:
                if mostrar_tray_si_ocupado and self.bandeja:
                    self.bandeja.showMessage(
                        aviso.titulo,
                        aviso.mensaje,
                        QSystemTrayIcon.MessageIcon.Information,
                        6000,
                    )
                self._dialogo_abierto.raise_()
                self._dialogo_abierto.activateWindow()
                QApplication.alert(self._dialogo_abierto, 0)
                return

        usar_padre = (
            self.ventana is not None
            and self.ventana.isVisible()
            and not self.ventana.isMinimized()
        )
        padre = self.ventana if usar_padre else None
        dlg = DialogoRecordatorio(aviso, padre)
        if padre is None and self.ventana is not None:
            app = QApplication.instance()
            if app is None or not app.styleSheet():
                dlg.setStyleSheet(self.ventana.styleSheet())
        self._dialogo_abierto = dlg
        dlg.finished.connect(lambda _res, d=dlg, a=aviso: self._al_cerrar_dialogo(d, a))
        dlg.show()
        dlg.raise_()
        dlg.activateWindow()
        QApplication.alert(dlg, 0)

    def _al_cerrar_dialogo(self, dlg: DialogoRecordatorio, aviso: AvisoRecordatorio) -> None:
        detener_sonidos()
        if self._dialogo_abierto is dlg:
            self._dialogo_abierto = None
        dlg.deleteLater()
        if aviso.tipo != TipoAviso.CONTINUIDAD or aviso.actividad_id is None:
            return
        if dlg.respuesta_elegida is None:
            return

        with self.bd.sesion() as s:
            act = s.get(Actividad, aviso.actividad_id)
            if act is None:
                return
            srv = self._vincular_servicio(s)
            srv.responder_continuidad(
                act,
                dlg.respuesta_elegida,
                motivo_pausa=dlg.motivo_ingresado or None,
                tipo_pausa=dlg.tipo_pausa_seleccionado,
                ajuste_minutos_menos=dlg.ajuste_minutos,
                motivo_ajuste=dlg.motivo_ingresado or None,
            )
            self._guardar_estado(srv)

        if hasattr(self.ventana, "pantalla_hoy"):
            self.ventana.pantalla_hoy.refrescar()
        if hasattr(self.ventana, "_tick_reloj"):
            self.ventana._tick_reloj()
