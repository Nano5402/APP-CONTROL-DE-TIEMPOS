"""Pruebas unitarias del servicio de Macro-tareas y Proyectos de Largo Plazo."""

from datetime import date, timedelta
import pytest
from sqlalchemy.orm import Session

from data.db import BaseDatos
from data.enums import EstadoProyecto, Prioridad, UnidadTiempo
from services.macrotareas import (
    ServicioMacroTareas,
    convertir_a_minutos,
    formatear_duracion_legible,
)


@pytest.fixture
def bd_memoria():
    """Crea una base de datos en memoria con esquema actualizado."""
    bd = BaseDatos.abrir(":memory:", cargar_datos_iniciales=True)
    yield bd
    bd.cerrar()


def test_conversiones_y_formato():
    # Semanas (40h/sem = 2400 min)
    assert convertir_a_minutos(1.0, UnidadTiempo.SEMANAS) == 2400
    assert convertir_a_minutos(3.5, UnidadTiempo.SEMANAS) == 8400

    # Días (8h/día = 480 min)
    assert convertir_a_minutos(1.0, UnidadTiempo.DIAS) == 480
    assert convertir_a_minutos(2.5, UnidadTiempo.DIAS) == 1200

    # Horas (60 min)
    assert convertir_a_minutos(10.0, UnidadTiempo.HORAS) == 600

    # Formatos legibles
    assert formatear_duracion_legible(0) == "0h"
    assert formatear_duracion_legible(120) == "2h"
    assert "días" in formatear_duracion_legible(960)   # 16h = 2 días
    assert "sem" in formatear_duracion_legible(8400)   # 140h = 3.5 sem


def test_crud_macrotareas(bd_memoria: BaseDatos):
    with bd_memoria.sesion() as s:
        srv = ServicioMacroTareas(s)

        # 1. Crear proyecto de ejemplo (el caso del usuario: 24 de mayo a 26 de noviembre, 3.5 semanas)
        f_ini = date(2026, 5, 24)
        f_fin = date(2026, 11, 26)

        macro = srv.crear(
            "Mejorar portafolio de servicios",
            fecha_inicio=f_ini,
            fecha_fin=f_fin,
            valor_unidad=3.5,
            unidad_tiempo=UnidadTiempo.SEMANAS,
            responsable="Carlos",
            prioridad=Prioridad.NORMAL,
            estado=EstadoProyecto.COMPLETADO,
            motivo_espera="Esperando aprobación de gerencia y fotos en alta",
            descripcion="Reestructuración completa de los servicios ofrecidos",
        )
        assert macro.id is not None
        assert macro.tiempo_dedicado_manual_min == 8400  # 3.5 semanas = 140 horas

        # 2. Métricas
        m = srv.calcular_metricas(macro)
        assert m["dias_calendario"] == (f_fin - f_ini).days + 1
        assert m["horas_trabajadas"] == 140.0
        assert m["eficiencia_flujo_pct"] > 0.0
        assert m["dias_espera_est"] > 100.0  # La gran mayoría del tiempo fue espera

        # 3. Listar con filtros
        lista = srv.listar(estado="completado")
        assert len(lista) == 1
        assert lista[0].titulo == "Mejorar portafolio de servicios"

        # 4. Actualizar
        srv.actualizar(macro.id, titulo="Nuevo título portafolio")
        macro_act = srv.obtener(macro.id)
        assert macro_act.titulo == "Nuevo título portafolio"

        # 5. Vincular a Hoy
        act = srv.vincular_actividad_a_hoy(macro.id)
        assert act.macro_tarea_id == macro.id
        assert "[Proyecto]" in act.nombre

        # 6. Eliminar
        srv.eliminar(macro.id)
        assert srv.obtener(macro.id) is None
