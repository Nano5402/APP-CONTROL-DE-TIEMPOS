"""Pruebas integrales de las mejoras v1.4.0 en PC Windows:
- Recurrencia inteligente de recordatorios (diaria, lunes a viernes, semanal y mensual)
  y conversión directa en actividad con cronómetro activo.
- Comparación semántica, verificación SHA-256 y detección de nuevas versiones de GitHub Releases.
- Generación nativa de reportes ejecutivos Excel (.xlsx OpenXML con 4 hojas y fórmulas SUM).
- Puente de intercambio JSON Universal (exportación e importación sin duplicar registros).
- Detector de inactividad de Windows + recorte automático como Pausa + temporizador Pomodoro.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta
from pathlib import Path
import zipfile

from sqlalchemy import select

from data.enums import (
    EstadoActividad,
    PrioridadRecordatorio,
    RecurrenciaRecordatorio,
    TipoPausa,
)
from data.models import Actividad, Pausa, RecordatorioProgramado
from data.repositorios.jornadas import RepoJornadas
from reports.generador_xlsx import ServicioReportesExcel
from services.actividades import ServicioActividades
from services.actualizador import (
    extraer_sha256_esperado,
    hay_version_mas_reciente,
    parsear_version_semantica,
)
from services.cronometro import ServicioCronometro
from services.detector_inactividad import (
    GestorPomodoro,
    MonitorRegresoInactividad,
    descontar_ausencia_como_pausa,
)
from services.intercambio_json import ServicioIntercambioJSON
from services.recordatorios_programados import (
    ServicioRecordatoriosProgramados,
    calcular_siguiente_ocurrencia,
)


def test_recurrencia_recordatorios_y_conversion_a_cronometro(bd):
    base = datetime(2026, 1, 30, 9, 15, 0)  # Viernes 30 de enero

    # 1. Lunes a viernes: de viernes salta directo al lunes siguiente
    sig_lab = calcular_siguiente_ocurrencia(
        base, RecurrenciaRecordatorio.LABORALES.value, referencia=base
    )
    assert sig_lab == datetime(2026, 2, 2, 9, 15, 0)

    # 2. Mensual con ajuste de fin de mes (31 enero -> 28 febrero)
    fin_enero = datetime(2026, 1, 31, 16, 0, 0)
    sig_mes = calcular_siguiente_ocurrencia(
        fin_enero, RecurrenciaRecordatorio.MENSUAL.value, referencia=fin_enero
    )
    assert sig_mes == datetime(2026, 2, 28, 16, 0, 0)

    # 3. Semanal con días específicos (lunes=0 y miércoles=2)
    with bd.sesion() as s:
        srv = ServicioRecordatoriosProgramados(s)
        rec = srv.crear(
            titulo="Comité operativo",
            fecha_hora=datetime(2026, 2, 2, 8, 30, 0),  # Lunes
            prioridad=PrioridadRecordatorio.ALTA.value,
            descripcion="Revisar indicadores semanales",
            recurrencia=RecurrenciaRecordatorio.SEMANAL.value,
            dias_semana=[0, 2],
        )
        rec_id = rec.id

        # Al completarlo el lunes a las 8:35, no queda cerrado sino programado para el miércoles 8:30
        actualizado = srv.marcar_completado(
            rec_id, True, referencia=datetime(2026, 2, 2, 8, 35, 0)
        )
        assert actualizado is not None
        assert actualizado.completado is False
        assert actualizado.notificado is False
        assert actualizado.fecha_hora == datetime(2026, 2, 4, 8, 30, 0)

        # Convertir en actividad en curso: crea la actividad, arranca el cronómetro y avanza el recurrente
        instante_inicio = datetime(2026, 2, 4, 8, 31, 0)
        act = srv.convertir_en_actividad_en_curso(rec_id, momento=instante_inicio)
        assert act.nombre == "Comité operativo"
        assert act.estado == EstadoActividad.EN_CURSO.value
        assert ServicioCronometro(s).actividad_en_curso().id == act.id
        # Y el recordatorio recurrente avanzó al próximo lunes 9 de febrero
        assert actualizado.fecha_hora == datetime(2026, 2, 9, 8, 30, 0)


def test_versionado_semantico_y_extraccion_sha256():
    assert parsear_version_semantica("v1.4.0") == (1, 4, 0)
    assert hay_version_mas_reciente("1.3.0", "v1.4.0") is True
    assert hay_version_mas_reciente("1.4.0", "v1.4.0") is False
    assert hay_version_mas_reciente("1.4.1", "v1.4.0") is False

    hash_demo = "a" * 64
    sha_txt = f"{hash_demo}  Control_de_Tiempos_Gente_Util_PC_x64_Setup.exe\n"
    assert (
        extraer_sha256_esperado(sha_txt, "Control_de_Tiempos_Gente_Util_PC_x64_Setup.exe")
        == hash_demo
    )
    assert extraer_sha256_esperado(sha_txt, "otro.exe") is None


def test_exportacion_excel_xlsx_4_hojas(bd, tmp_path: Path):
    hoy = date(2026, 3, 10)
    t_ini = datetime(2026, 3, 10, 8, 0, 0)
    t_fin = datetime(2026, 3, 10, 9, 30, 0)

    with bd.sesion() as s:
        jornada = RepoJornadas(s).obtener_o_crear(hoy, t_ini)
        act = ServicioActividades(s).crear_planeada(
            "Informe trimestral Gente Útil",
            jornada=jornada,
            tiempo_estimado_min=90,
            momento=t_ini,
        )
        cron = ServicioCronometro(s)
        cron.iniciar(act, momento=t_ini)
        cron.finalizar(act, momento=t_fin)

        ServicioRecordatoriosProgramados(s).crear(
            titulo="Enviar Excel a gerencia",
            fecha_hora=datetime(2026, 3, 11, 10, 0, 0),
            recurrencia=RecurrenciaRecordatorio.DIARIA.value,
        )

        destino = tmp_path / "Reporte_Prueba.xlsx"
        ruta = ServicioReportesExcel(s).generar_excel_rango(
            hoy, hoy, ruta_destino=destino
        )

    assert ruta.is_file()
    assert ruta.stat().st_size > 2500
    with zipfile.ZipFile(ruta, "r") as zf:
        archivos = set(zf.namelist())
        assert "xl/workbook.xml" in archivos
        assert "xl/worksheets/sheet1.xml" in archivos
        assert "xl/worksheets/sheet2.xml" in archivos
        assert "xl/worksheets/sheet3.xml" in archivos
        assert "xl/worksheets/sheet4.xml" in archivos
        wb_xml = zf.read("xl/workbook.xml").decode("utf-8")
        assert "Resumen Ejecutivo" in wb_xml
        assert "Actividades" in wb_xml
        assert "Pausas" in wb_xml
        sheet2_xml = zf.read("xl/worksheets/sheet2.xml").decode("utf-8")
        assert "Informe trimestral Gente Útil" in sheet2_xml
        assert "SUM(" in sheet2_xml


def test_puente_intercambio_json_universal_sin_duplicados(bd, tmp_path: Path):
    paquete_movil = {
        "formato": "control-tiempos-universal-v1",
        "origen": "android",
        "categorias": [{"id": 99, "nombre": "Campo Móvil", "color": "#0284C7", "activo": True}],
        "jornadas": [{"id": 7, "fecha": "2026-04-15", "es_laboral": True, "estado": "cerrada"}],
        "actividades": [
            {
                "id": 501,
                "jornada_id": 7,
                "categoria_id": 99,
                "nombre": "Visita cliente externo",
                "tipo": "extra",
                "prioridad": "maxima",
                "estado": "completada",
                "tiempo_estimado_min": 60,
            }
        ],
        "sesiones_tiempo": [
            {
                "id": 1,
                "actividad_id": 501,
                "inicio": "2026-04-15T10:00:00",
                "fin": "2026-04-15T10:45:00",
                "duracion_seg": 2700,
                "fuera_horario": False,
            }
        ],
        "recordatorios_programados": [
            {
                "id": 12,
                "titulo": "Llamar proveedor",
                "descripcion": "Confirmar entrega",
                "fecha_hora": "2026-04-16T09:00:00",
                "prioridad": "alta",
                "recurrencia": "laborales",
                "completado": False,
                "notificado": False,
            }
        ],
    }

    with bd.sesion() as s:
        srv = ServicioIntercambioJSON(s)
        res1 = srv.importar_desde_diccionario(paquete_movil)
        assert res1.categorias_nuevas == 1
        assert res1.actividades_nuevas == 1
        assert res1.recordatorios_nuevos == 1

        # Reimportar el mismo JSON no debe duplicar nada
        res2 = srv.importar_desde_diccionario(paquete_movil)
        assert res2.total_nuevos == 0

        ruta_out = tmp_path / "export_pc.json"
        srv.exportar_a_archivo(ruta_out)
        assert ruta_out.is_file()
        act_imp = s.scalar(
            select(Actividad).where(Actividad.nombre == "Visita cliente externo")
        )
        assert act_imp is not None
        assert len(act_imp.sesiones) == 1
        assert act_imp.sesiones[0].duracion_seg == 2700

        rec_imp = s.scalar(
            select(RecordatorioProgramado).where(
                RecordatorioProgramado.titulo == "Llamar proveedor"
            )
        )
        assert rec_imp is not None
        assert rec_imp.recurrencia == "laborales"


def test_detector_inactividad_descuento_pausa_y_pomodoro(bd):
    mon = MonitorRegresoInactividad()
    t0 = datetime(2026, 5, 4, 10, 0, 0)

    # Todavía bajo el umbral de 15 min -> sin evento
    assert (
        mon.evaluar_tick(
            hay_actividad_activa=True,
            habilitado=True,
            umbral_minutos=15,
            segundos_idle=300,
            momento=t0,
        )
        is None
    )
    # Supera umbral (20 min ausente) -> entra en ausencia pero espera a que el usuario regrese
    assert (
        mon.evaluar_tick(
            hay_actividad_activa=True,
            habilitado=True,
            umbral_minutos=15,
            segundos_idle=1200,
            momento=t0 + timedelta(minutes=15),
        )
        is None
    )
    # El usuario mueve el mouse (idle=2s) -> dispara EventoRegresoInactividad con 20 min
    ev = mon.evaluar_tick(
        hay_actividad_activa=True,
        habilitado=True,
        umbral_minutos=15,
        segundos_idle=2,
        momento=t0 + timedelta(minutes=16),
    )
    assert ev is not None
    assert ev.minutos_ausente == 20

    # Verificar descuento real en sesión activa registrando Pausa y reanudando
    with bd.sesion() as s:
        ini = datetime(2026, 5, 4, 9, 0, 0)
        regreso = datetime(2026, 5, 4, 9, 50, 0)
        act = ServicioActividades(s).crear_planeada("Diseño catálogo", momento=ini)
        cron = ServicioCronometro(s)
        cron.iniciar(act, momento=ini)

        pausa = descontar_ausencia_como_pausa(
            s,
            act,
            minutos_ausente=20,
            tipo_pausa=TipoPausa.PERSONAL,
            reanudar_actividad=True,
            momento_actual=regreso,
        )
        assert pausa is not None
        pausas_bd = list(s.scalars(select(Pausa).where(Pausa.actividad_id == act.id)))
        assert len(pausas_bd) == 1
        assert int((pausas_bd[0].fin - pausas_bd[0].inicio).total_seconds()) == 20 * 60
        # Tiempo trabajado efectivo hasta las 9:50 descontando 20m = 30m (1800 s)
        assert cron.segundos_trabajados(act, momento_actual=regreso) == 30 * 60

    # Pomodoro ciclo corto
    pomo = GestorPomodoro()
    pomo.iniciar(minutos_enfoque=1, minutos_descanso=1)
    pomo.estado.segundos_restantes = 1
    assert pomo.tick_un_segundo() == "fin_enfoque"
    assert pomo.estado.fase == "descanso"
    assert pomo.estado.ciclos_completados == 1
    pomo.estado.segundos_restantes = 1
    assert pomo.tick_un_segundo() == "fin_descanso"
    assert pomo.estado.fase == "enfoque"
