"""Servicio de gestión y métricas de Macro-tareas y Proyectos de Largo Plazo.

Permite registrar iniciativas de largo alcance, medir el Lead Time (tiempo
calendario transcurrido desde la solicitud) frente al Effort Time (horas de
dedicación efectiva real), y calcular la Eficiencia de Flujo del equipo.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta
import math

from sqlalchemy import delete, select
from sqlalchemy.orm import Session, selectinload

from data.enums import EstadoActividad, EstadoProyecto, Prioridad, TipoActividad, UnidadTiempo
from data.models import Actividad, Categoria, Jornada, MacroTarea, Solicitante
from data.repositorios.jornadas import RepoJornadas
from data.tiempo import ahora


# Equivalencias de jornada laboral estándar (8h/día, 5 días = 40h/semana)
MINUTOS_POR_HORA = 60
MINUTOS_POR_DIA = 8 * MINUTOS_POR_HORA       # 480 min (8 horas)
MINUTOS_POR_SEMANA = 5 * MINUTOS_POR_DIA    # 2400 min (40 horas)


def convertir_a_minutos(valor: float, unidad: UnidadTiempo | str) -> int:
    """Convierte semanas, días u horas a minutos laborales."""
    u_str = UnidadTiempo(unidad).value if isinstance(unidad, UnidadTiempo) else str(unidad).lower()
    if valor <= 0:
        return 0
    if u_str == UnidadTiempo.SEMANAS.value:
        return int(round(valor * MINUTOS_POR_SEMANA))
    elif u_str == UnidadTiempo.DIAS.value:
        return int(round(valor * MINUTOS_POR_DIA))
    elif u_str == UnidadTiempo.HORAS.value:
        return int(round(valor * MINUTOS_POR_HORA))
    return int(round(valor))


def formatear_duracion_legible(minutos: int) -> str:
    """Formatea una cantidad de minutos a una expresión concisa (ej. '140h (3.5 sem)')."""
    if minutos <= 0:
        return "0h"
    horas = minutos / 60.0
    if horas < 8:
        return f"{horas:.1f}h" if horas % 1 != 0 else f"{int(horas)}h"
    dias = horas / 8.0
    if dias < 5:
        return f"{horas:.0f}h ({dias:.1f} días)"
    semanas = dias / 5.0
    return f"{horas:.0f}h ({semanas:.1f} sem)"


class ServicioMacroTareas:
    """Operaciones de consulta, métricas y gestión de macro-tareas."""

    def __init__(self, s: Session) -> None:
        self.s = s

    def listar(
        self,
        *,
        estado: str | None = None,
        responsable: str | None = None,
        categoria_id: int | None = None,
        texto_busqueda: str | None = None,
    ) -> list[MacroTarea]:
        """Obtiene la lista de macro-tareas ordenadas por fecha de inicio descendente."""
        consulta = (
            select(MacroTarea)
            .options(
                selectinload(MacroTarea.categoria),
                selectinload(MacroTarea.solicitante),
                selectinload(MacroTarea.actividades).selectinload(Actividad.sesiones),
            )
            .order_by(MacroTarea.fecha_inicio.desc(), MacroTarea.id.desc())
        )
        if estado and estado.strip() and estado.strip() != "todas":
            consulta = consulta.where(MacroTarea.estado == estado.strip())
        if responsable and responsable.strip():
            consulta = consulta.where(MacroTarea.responsable == responsable.strip())
        if categoria_id:
            consulta = consulta.where(MacroTarea.categoria_id == categoria_id)
        if texto_busqueda and texto_busqueda.strip():
            patron = f"%{texto_busqueda.strip()}%"
            consulta = consulta.where(
                MacroTarea.titulo.ilike(patron) | MacroTarea.descripcion.ilike(patron)
            )

        return list(self.s.scalars(consulta).all())

    def obtener(self, macro_id: int) -> MacroTarea | None:
        """Obtiene una macro-tarea por su identificador primario."""
        consulta = (
            select(MacroTarea)
            .options(
                selectinload(MacroTarea.categoria),
                selectinload(MacroTarea.solicitante),
                selectinload(MacroTarea.actividades).selectinload(Actividad.sesiones),
            )
            .where(MacroTarea.id == macro_id)
        )
        return self.s.scalar(consulta)

    def crear(
        self,
        titulo: str,
        fecha_inicio: date,
        *,
        fecha_fin: date | None = None,
        valor_unidad: float = 0.0,
        unidad_tiempo: UnidadTiempo | str = UnidadTiempo.SEMANAS,
        responsable: str = "",
        categoria_id: int | None = None,
        solicitante_id: int | None = None,
        prioridad: Prioridad | str = Prioridad.NORMAL,
        estado: EstadoProyecto | str = EstadoProyecto.EN_CURSO,
        motivo_espera: str | None = None,
        descripcion: str | None = None,
    ) -> MacroTarea:
        """Crea una nueva macro-tarea en la base de datos."""
        t_limpio = titulo.strip()
        if not t_limpio:
            raise ValueError("El título de la macro-tarea es obligatorio")

        if fecha_fin and fecha_fin < fecha_inicio:
            raise ValueError("La fecha de finalización no puede ser anterior a la fecha de inicio.")

        unidad_str = UnidadTiempo(unidad_tiempo).value if isinstance(unidad_tiempo, UnidadTiempo) else str(unidad_tiempo)
        prio_str = Prioridad(prioridad).value if isinstance(prioridad, Prioridad) else str(prioridad)
        estado_str = EstadoProyecto(estado).value if isinstance(estado, EstadoProyecto) else str(estado)

        tiempo_manual_min = convertir_a_minutos(valor_unidad, unidad_str)

        instante = ahora()
        macro = MacroTarea(
            titulo=t_limpio,
            descripcion=descripcion.strip() if descripcion else None,
            responsable=responsable.strip(),
            categoria_id=categoria_id,
            solicitante_id=solicitante_id,
            prioridad=prio_str,
            estado=estado_str,
            fecha_inicio=fecha_inicio,
            fecha_fin=fecha_fin,
            tiempo_dedicado_manual_min=tiempo_manual_min,
            unidad_tiempo=unidad_str,
            valor_unidad=max(0.0, float(valor_unidad)),
            motivo_espera=motivo_espera.strip() if motivo_espera else None,
            creado_en=instante,
            actualizado_en=instante,
        )
        self.s.add(macro)
        self.s.flush()
        return macro

    def actualizar(
        self,
        macro_id: int,
        *,
        titulo: str | None = None,
        fecha_inicio: date | None = None,
        fecha_fin: date | None = -999,  # Centinela para None explícito
        valor_unidad: float | None = None,
        unidad_tiempo: UnidadTiempo | str | None = None,
        responsable: str | None = None,
        categoria_id: int | None = -999,
        solicitante_id: int | None = -999,
        prioridad: Prioridad | str | None = None,
        estado: EstadoProyecto | str | None = None,
        motivo_espera: str | None = None,
        descripcion: str | None = None,
    ) -> MacroTarea:
        """Actualiza una macro-tarea existente."""
        macro = self.s.get(MacroTarea, macro_id)
        if macro is None:
            raise ValueError(f"No existe la macro-tarea con ID {macro_id}")

        if titulo is not None:
            t = titulo.strip()
            if not t:
                raise ValueError("El título no puede estar vacío")
            macro.titulo = t

        if fecha_inicio is not None:
            macro.fecha_inicio = fecha_inicio

        if fecha_fin != -999:
            macro.fecha_fin = fecha_fin

        if macro.fecha_fin and macro.fecha_fin < macro.fecha_inicio:
            raise ValueError("La fecha de finalización no puede ser anterior a la fecha de inicio.")

        if unidad_tiempo is not None:
            macro.unidad_tiempo = (
                UnidadTiempo(unidad_tiempo).value
                if isinstance(unidad_tiempo, UnidadTiempo)
                else str(unidad_tiempo)
            )

        if valor_unidad is not None:
            macro.valor_unidad = max(0.0, float(valor_unidad))
            macro.tiempo_dedicado_manual_min = convertir_a_minutos(
                macro.valor_unidad, macro.unidad_tiempo
            )

        if responsable is not None:
            macro.responsable = responsable.strip()

        if categoria_id != -999:
            macro.categoria_id = categoria_id

        if solicitante_id != -999:
            macro.solicitante_id = solicitante_id

        if prioridad is not None:
            macro.prioridad = (
                Prioridad(prioridad).value
                if isinstance(prioridad, Prioridad)
                else str(prioridad)
            )

        if estado is not None:
            macro.estado = (
                EstadoProyecto(estado).value
                if isinstance(estado, EstadoProyecto)
                else str(estado)
            )

        if motivo_espera is not None:
            macro.motivo_espera = motivo_espera.strip() if motivo_espera.strip() else None

        if descripcion is not None:
            macro.descripcion = descripcion.strip() if descripcion.strip() else None

        macro.actualizado_en = ahora()
        self.s.flush()
        return macro

    def cambiar_estado(self, macro_id: int, nuevo_estado: EstadoProyecto | str) -> MacroTarea:
        """Cambia el estado de una macro-tarea y ajusta fecha_fin si pasa a completada."""
        estado_str = (
            EstadoProyecto(nuevo_estado).value
            if isinstance(nuevo_estado, EstadoProyecto)
            else str(nuevo_estado)
        )
        macro = self.s.get(MacroTarea, macro_id)
        if macro is None:
            raise ValueError(f"No existe la macro-tarea {macro_id}")

        macro.estado = estado_str
        if estado_str == EstadoProyecto.COMPLETADO.value and not macro.fecha_fin:
            macro.fecha_fin = date.today()
        elif estado_str == EstadoProyecto.EN_CURSO.value and macro.fecha_fin == date.today():
            macro.fecha_fin = None

        macro.actualizado_en = ahora()
        self.s.flush()
        return macro

    def eliminar(self, macro_id: int) -> None:
        """Elimina una macro-tarea y desvincula sus actividades."""
        macro = self.s.get(MacroTarea, macro_id)
        if macro is not None:
            self.s.delete(macro)
            self.s.flush()

    def calcular_metricas(self, macro: MacroTarea) -> dict:
        """Calcula Lead Time, Effort Time y Eficiencia de Flujo para una macro-tarea."""
        f_fin = macro.fecha_fin or date.today()
        dias_calendario = max(1, (f_fin - macro.fecha_inicio).days + 1)

        # Minutos acumulados por actividades diarias del cronómetro
        minutos_cronometro = 0
        if macro.actividades:
            for act in macro.actividades:
                if act.sesiones:
                    for ses in act.sesiones:
                        minutos_cronometro += (ses.duracion_seg or 0) // 60

        total_minutos_trabajados = macro.tiempo_dedicado_manual_min + minutos_cronometro
        horas_trabajadas = round(total_minutos_trabajados / 60.0, 1)

        # Horas laborables disponibles en el lapso (estimando 5 días por semana = ~71.4% de días calendario)
        dias_laborables_est = max(1.0, dias_calendario * (5.0 / 7.0))
        horas_disponibles_est = dias_laborables_est * 8.0

        # Eficiencia de flujo (% del tiempo laboral realmente invertido en la tarea)
        if horas_disponibles_est > 0:
            eficiencia_flujo_pct = min(100.0, (horas_trabajadas / horas_disponibles_est) * 100.0)
        else:
            eficiencia_flujo_pct = 100.0

        dias_trabajados_est = horas_trabajadas / 8.0
        dias_espera_est = max(0.0, dias_calendario - dias_trabajados_est)

        return {
            "dias_calendario": dias_calendario,
            "horas_trabajadas": horas_trabajadas,
            "total_minutos_trabajados": total_minutos_trabajados,
            "eficiencia_flujo_pct": round(eficiencia_flujo_pct, 1),
            "dias_espera_est": round(dias_espera_est, 1),
            "horas_cronometro": round(minutos_cronometro / 60.0, 1),
            "horas_manuales": round(macro.tiempo_dedicado_manual_min / 60.0, 1),
            "texto_tiempo_dedicado": formatear_duracion_legible(total_minutos_trabajados),
        }

    def vincular_actividad_a_hoy(self, macro_id: int, jornada_id: int | None = None) -> Actividad:
        """Crea un bloque de actividad en el día de hoy para trabajar en la macro-tarea."""
        macro = self.s.get(MacroTarea, macro_id)
        if macro is None:
            raise ValueError(f"No existe la macro-tarea {macro_id}")

        instante = ahora()
        repo_j = RepoJornadas(self.s)
        jornada = (
            self.s.get(Jornada, jornada_id)
            if jornada_id
            else repo_j.obtener_o_crear(instante.date(), instante)
        )

        act = Actividad(
            jornada_id=jornada.id,
            categoria_id=macro.categoria_id,
            solicitante_id=macro.solicitante_id,
            macro_tarea_id=macro.id,
            nombre=f"[Proyecto] {macro.titulo}",
            tipo=TipoActividad.PLANEADA.value,
            prioridad=macro.prioridad,
            estado=EstadoActividad.PENDIENTE.value,
            tiempo_estimado_min=120,  # 2 horas sugeridas de bloque
            descripcion=f"Avance en macro-tarea: {macro.titulo}\n{macro.descripcion or ''}".strip(),
            notas=f"Macro-tarea ID: {macro.id} · Responsable: {macro.responsable}",
            creada_en=instante,
        )
        self.s.add(act)
        self.s.flush()
        return act
