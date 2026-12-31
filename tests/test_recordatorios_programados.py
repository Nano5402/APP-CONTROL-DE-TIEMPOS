"""Pruebas integrales del módulo de Recordatorios Programados (servicio, importación y UI)."""

from __future__ import annotations

from datetime import datetime, timedelta
from pathlib import Path
import sqlite3

import pytest

from data.enums import PrioridadRecordatorio
from data.repositorios.configuracion import RepoConfiguracion
from data.tiempo import ahora
from services.recordatorios_programados import (
    ServicioRecordatoriosProgramados,
    construir_alerta_recordatorio,
)


def test_crud_rearme_notificacion_y_vencidos(s):
    srv = ServicioRecordatoriosProgramados(s)
    base = datetime(2026, 12, 17, 7, 40, 0)

    # 1. Crear recordatorio
    rec = srv.crear(
        titulo="DÍA DEL PILOTO",
        fecha_hora=base,
        prioridad="Alta",
        descripcion="Preparar entorno y pruebas",
    )
    assert rec.id is not None
    assert rec.prioridad == PrioridadRecordatorio.ALTA.value
    assert rec.completado is False
    assert rec.notificado is False

    # Validación de título vacío
    with pytest.raises(ValueError):
        srv.crear("   ", base, "Media")

    # 2. Antes de la hora no está vencido
    assert srv.obtener_pendientes_por_notificar(base - timedelta(minutes=1)) == []

    # 3. Justo a la hora dispara alerta a tiempo (no atrasado) y marca notificado=True
    alertas = srv.evaluar_y_marcar_vencidos(base + timedelta(minutes=2))
    assert len(alertas) == 1
    assert alertas[0].atrasado is False
    assert alertas[0].encabezado == "ALTA · DÍA DEL PILOTO"
    assert rec.notificado is True

    # No vuelve a disparar si ya fue notificado
    assert srv.evaluar_y_marcar_vencidos(base + timedelta(minutes=3)) == []

    # 4. Editar rearma notificado=False automáticamente (comportamiento app_recordatorios)
    nueva_hora = base + timedelta(hours=2)
    srv.actualizar(
        rec.id,
        titulo="DÍA DEL PILOTO (Tarde)",
        fecha_hora=nueva_hora,
        prioridad="Media",
        descripcion="Segunda sesión",
    )
    assert rec.notificado is False
    assert rec.prioridad == PrioridadRecordatorio.MEDIA.value

    # 5. Si pasan más de 5 minutos (> 300s) sin notificar, se marca como ATRASADO
    alertas_tarde = srv.evaluar_y_marcar_vencidos(nueva_hora + timedelta(minutes=10))
    assert len(alertas_tarde) == 1
    assert alertas_tarde[0].atrasado is True
    assert "MEDIA · ATRASADO: DÍA DEL PILOTO (Tarde)" == alertas_tarde[0].encabezado
    assert "Programado para las" in alertas_tarde[0].mensaje

    # 6. Posponer (snooze) mueve fecha adelante y rearma notificación
    srv.posponer(rec.id, minutos=15, momento_base=nueva_hora + timedelta(minutes=10))
    assert rec.notificado is False
    assert rec.fecha_hora >= nueva_hora + timedelta(minutes=25)

        # 7. Marcar completado evita notificaciones aunque venza
    srv.marcar_completado(rec.id, True)
    assert srv.obtener_pendientes_por_notificar(rec.fecha_hora + timedelta(hours=1)) == []

    # 7b. Reabrir un recordatorio con fecha futura rearma notificado=False automáticamente
    rec.fecha_hora = ahora() + timedelta(hours=3)
    rec.notificado = True
    srv.marcar_completado(rec.id, False)
    assert rec.completado is False
    assert rec.notificado is False

    # 8. Eliminar
    assert srv.eliminar(rec.id) is True
    assert srv.obtener(rec.id) is None


def test_importacion_desde_sqlite_app_recordatorios(s, tmp_path: Path):
    """Verifica la migración sin duplicados desde el esquema exacto de app_recordatorios."""
    ruta_legada = tmp_path / "recordatorios.db"
    conn = sqlite3.connect(str(ruta_legada))
    try:
        conn.execute(
            """
            CREATE TABLE recordatorios (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                titulo TEXT NOT NULL,
                descripcion TEXT,
                fecha_hora TEXT NOT NULL,
                prioridad TEXT NOT NULL,
                completado INTEGER NOT NULL DEFAULT 0,
                notificado INTEGER NOT NULL DEFAULT 0
            )
            """
        )
        conn.execute(
            "INSERT INTO recordatorios (titulo, descripcion, fecha_hora, prioridad, completado, notificado) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            ("DÍA DEL PILOTO", "", "2026-12-17 07:40:00", "Alta", 0, 0),
        )
        conn.execute(
            "INSERT INTO recordatorios (titulo, descripcion, fecha_hora, prioridad, completado, notificado) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            ("Enviar acta", "Reunión semanal", "2026-12-18 15:30:00", "Baja", 1, 1),
        )
        conn.commit()
    finally:
        conn.close()

    srv = ServicioRecordatoriosProgramados(s)
    n1 = srv.importar_desde_sqlite(ruta_legada)
    assert n1 == 2

    # Re-importar el mismo archivo no debe duplicar ningún registro
    n2 = srv.importar_desde_sqlite(ruta_legada)
    assert n2 == 0

    todos = srv.listar()
    assert len(todos) == 2
    assert todos[0].titulo == "DÍA DEL PILOTO"
    assert todos[0].prioridad == "alta"
    assert todos[0].completado is False
    assert todos[1].titulo == "Enviar acta"
    assert todos[1].prioridad == "baja"
    assert todos[1].completado is True


def test_pantalla_recordatorios_y_coordinador_ui(bd, monkeypatch):
    """Valida la pantalla Glassmorphism, filtros, edición y disparo en CoordinadorRecordatoriosUI."""
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication, QMessageBox

    from ui.bandeja import CoordinadorRecordatoriosUI
    from ui.notificador_recordatorios import asegurar_iconos_prioridad
    from ui.sonido import limpiar_registro_sonido, ultimo_sonido_emitido
    from ui.ventana_principal import VentanaPrincipal

    monkeypatch.setattr(
        QMessageBox,
        "question",
        lambda *args, **kwargs: QMessageBox.StandardButton.Yes,
    )

    app = QApplication.instance() or QApplication([])
    ventana = VentanaPrincipal(bd)
    try:
        # Navegar a la nueva pantalla de Recordatorios
        assert ventana.navegar_a_pantalla("recordatorios") is True
        pantalla = ventana.pantalla_recordatorios

        # Crear recordatorio desde el formulario de la UI
        pantalla.input_titulo.setText("Entrega campaña fin de año")
        pantalla.input_descripcion.setPlainText("Validar artes finales con diseño")
        idx_media = pantalla.input_prioridad.findData(PrioridadRecordatorio.MEDIA.value)
        pantalla.input_prioridad.setCurrentIndex(idx_media)
        pantalla.accion_agregar_o_guardar()
        app.processEvents()

        assert len(pantalla.tarjetas_visibles) == 1
        assert pantalla.kpi_pendientes.lbl_valor.text() == "1"
        rec_id = pantalla.tarjetas_visibles[0].rec.id

        # Cargar en edición y guardar cambios a Prioridad Alta
        pantalla.cargar_en_formulario(rec_id)
        assert pantalla.id_en_edicion == rec_id
        assert pantalla.boton_cancelar_edicion.isVisible() is True
        pantalla.input_titulo.setText("Entrega campaña urgente")
        pantalla.input_prioridad.setCurrentIndex(
            pantalla.input_prioridad.findData(PrioridadRecordatorio.ALTA.value)
        )
        pantalla.accion_agregar_o_guardar()
        app.processEvents()

        assert pantalla.id_en_edicion is None
        assert pantalla.kpi_alta.lbl_valor.text() == "1"
        assert pantalla.tarjetas_visibles[0].rec.titulo == "Entrega campaña urgente"

        # Generación de iconos circulares PNG por prioridad
        iconos = asegurar_iconos_prioridad()
        assert set(iconos.keys()) == {"alta", "media", "baja"}
        assert all(Path(p).is_file() for p in iconos.values())

        # Forzar vencimiento y verificar disparo con el tono configurado para esa prioridad
        with bd.sesion() as s:
            cfg = RepoConfiguracion(s)
            cfg.guardar("aviso.sonido", "true")
            cfg.guardar("aviso.volumen", "82")
            cfg.guardar("aviso.tono.recordatorio_alta", "brisa")
            cfg.guardar("aviso.estilo", "ventana")
            cfg.guardar("recordatorio.aviso_almuerzo", "false")
            cfg.guardar("recordatorio.aviso_salida", "false")
            srv = ServicioRecordatoriosProgramados(s)
            srv.actualizar(
                rec_id,
                titulo="Entrega campaña urgente",
                fecha_hora=ahora() - timedelta(minutes=1),
                prioridad="Alta",
                descripcion="Validar artes",
            )

        limpiar_registro_sonido()
        coord = CoordinadorRecordatoriosUI(bd, ventana)
        coord.verificar_ahora()
        app.processEvents()

        assert len(coord.ultimas_alertas_programadas) == 1
        assert len(coord._dialogos_programados) == 1
        sonido = ultimo_sonido_emitido()
        assert sonido is not None and sonido["tono"] == "brisa" and sonido["volumen"] == 82

        # Probar posposición personalizada (30 min) desde el diálogo emergente
        dlg = coord._dialogos_programados[0]
        idx_30 = dlg.combo_posponer.findData(30)
        dlg.combo_posponer.setCurrentIndex(idx_30)
        dlg.btn_posponer.click()
        app.processEvents()

        assert pantalla.kpi_pendientes.lbl_valor.text() == "1"
        assert "(1)" in ventana.btn_nav_recordatorios.text()

        # Completar desde la tarjeta y verificar limpieza del badge lateral
        pantalla.tarjetas_visibles[0].btn_completar.click()
        app.processEvents()

        assert pantalla.kpi_completados.lbl_valor.text() == "1"
        assert pantalla.kpi_pendientes.lbl_valor.text() == "0"
        assert ventana.btn_nav_recordatorios.text() == "  Recordatorios"

        # Salto directo en 1 clic a Configuración -> Notificaciones y Sonidos
        pantalla.btn_ir_sonidos.click()
        app.processEvents()
        assert ventana.paginas.currentIndex() == 7
        assert ventana.pantalla_config.tabs_config.currentIndex() == 2

        # Eliminar desde la UI
        ventana.navegar_a_pantalla("recordatorios")
        pantalla.accion_eliminar(rec_id)
        app.processEvents()
        assert len(pantalla.tarjetas_visibles) == 0
        coord.detener()
    finally:
        ventana.cerrar_definitivo()
        app.processEvents()
