"""Puente de intercambio JSON Universal entre PC Windows y Android (100 % sin red local).

Permite exportar desde el PC un archivo ``.json`` compatible con la edición móvil
(Android) e importar en el PC cualquier respaldo ``.json`` generado en el teléfono
(o en otro PC), fusionando sin duplicar:
- Categorías y Solicitantes.
- Recordatorios programados (incluyendo prioridad, recurrencia y días semanales).
- Tablero de Planeación semanal y Macro-tareas / Proyectos.
- Jornadas, Actividades y Sesiones de tiempo trabajadas.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
import json
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from config import rutas
from data.enums import (
    EstadoActividad,
    EstadoAprobacion,
    EstadoJornada,
    EstadoProyecto,
    Lugar,
    Prioridad,
    TipoActividad,
    TipoSolicitante,
    UnidadTiempo,
)
from data.models import (
    Actividad,
    Categoria,
    ItemPlaneacion,
    Jornada,
    MacroTarea,
    RecordatorioProgramado,
    SesionTiempo,
    Solicitante,
    Usuario,
)
from data.tiempo import ahora
from services.recordatorios_programados import (
    normalizar_dias_semana,
    normalizar_prioridad,
    normalizar_recurrencia,
    parsear_fecha_hora_sqlite,
)


def _parse_iso_dt(valor: str | None) -> datetime | None:
    if not valor or not str(valor).strip():
        return None
    txt = str(valor).strip().replace("Z", "")
    if "+" in txt[10:]:
        txt = txt[:10] + txt[10:].split("+", 1)[0]
    try:
        return datetime.fromisoformat(txt).replace(microsecond=0)
    except ValueError:
        try:
            return parsear_fecha_hora_sqlite(txt).replace(microsecond=0)
        except ValueError:
            return None


def _parse_iso_date(valor: str | None) -> date | None:
    if not valor or not str(valor).strip():
        return None
    txt = str(valor).strip()[:10]
    try:
        return date.fromisoformat(txt)
    except ValueError:
        return None


@dataclass(frozen=True)
class ResumenImportacionJSON:
    categorias_nuevas: int
    recordatorios_nuevos: int
    actividades_nuevas: int
    planeacion_nueva: int
    macrotareas_nuevas: int

    @property
    def total_nuevos(self) -> int:
        return (
            self.categorias_nuevas
            + self.recordatorios_nuevos
            + self.actividades_nuevas
            + self.planeacion_nueva
            + self.macrotareas_nuevas
        )


class ServicioIntercambioJSON:
    """Exporta e importa paquetes JSON universales compatibles con la app móvil y PC."""

    def __init__(self, sesion: Session) -> None:
        self.s = sesion

    def construir_diccionario_universal(self) -> dict:
        """Serializa los datos del PC en el formato JSON universal compatible con Android."""
        usr = self.s.scalars(select(Usuario).limit(1)).first()
        categorias = list(self.s.scalars(select(Categoria).order_by(Categoria.id.asc())))
        solicitantes = list(self.s.scalars(select(Solicitante).order_by(Solicitante.id.asc())))
        jornadas = list(self.s.scalars(select(Jornada).order_by(Jornada.fecha.asc())))
        actividades = list(
            self.s.scalars(
                select(Actividad)
                .where(Actividad.estado != EstadoActividad.ELIMINADA.value)
                .order_by(Actividad.id.asc())
            )
        )
        sesiones = list(self.s.scalars(select(SesionTiempo).order_by(SesionTiempo.id.asc())))
        planeacion = list(self.s.scalars(select(ItemPlaneacion).order_by(ItemPlaneacion.id.asc())))
        macros = list(self.s.scalars(select(MacroTarea).order_by(MacroTarea.id.asc())))
        recordatorios = list(
            self.s.scalars(select(RecordatorioProgramado).order_by(RecordatorioProgramado.id.asc()))
        )

        return {
            "formato": "control-tiempos-universal-v1",
            "origen": "pc-windows",
            "version_app": rutas.VERSION,
            "exportado_en": ahora().strftime("%Y-%m-%dT%H:%M:%S"),
            "usuario": {
                "nombre": (usr.nombre if usr else "") or "",
                "tema": (usr.tema if usr else "gente_util") or "gente_util",
            },
            "categorias": [
                {"id": c.id, "nombre": c.nombre, "color": c.color, "activo": bool(c.activo)}
                for c in categorias
            ],
            "solicitantes": [
                {
                    "id": sol.id,
                    "nombre": sol.nombre,
                    "tipo": sol.tipo,
                    "prioridad_defecto": sol.prioridad_defecto,
                    "requiere_aprobacion": bool(sol.requiere_aprobacion),
                    "activo": bool(sol.activo),
                }
                for sol in solicitantes
            ],
            "jornadas": [
                {
                    "id": j.id,
                    "fecha": j.fecha.isoformat(),
                    "es_laboral": bool(j.es_laboral),
                    "duracion_jornada_seg": int(j.duracion_jornada_seg or 0),
                    "estado": j.estado,
                    "productividad": j.productividad,
                    "tiempo_efectivo_seg": int(j.tiempo_efectivo_seg or 0),
                }
                for j in jornadas
            ],
            "actividades": [
                {
                    "id": a.id,
                    "jornada_id": a.jornada_id,
                    "fecha": a.jornada.fecha.isoformat() if a.jornada else None,
                    "categoria_id": a.categoria_id,
                    "categoria_nombre": a.categoria.nombre if a.categoria else None,
                    "solicitante_id": a.solicitante_id,
                    "solicitante_nombre": a.solicitante.nombre if a.solicitante else None,
                    "nombre": a.nombre,
                    "tipo": a.tipo,
                    "prioridad": a.prioridad,
                    "estado": (
                        EstadoActividad.PAUSADA.value
                        if a.estado == EstadoActividad.EN_CURSO.value
                        else a.estado
                    ),
                    "tiempo_estimado_min": a.tiempo_estimado_min,
                    "notas": a.notas or "",
                    "descripcion": a.descripcion or "",
                    "creada_en": a.creada_en.strftime("%Y-%m-%dT%H:%M:%S") if a.creada_en else None,
                    "finalizada_en": (
                        a.finalizada_en.strftime("%Y-%m-%dT%H:%M:%S") if a.finalizada_en else None
                    ),
                }
                for a in actividades
            ],
            "sesiones_tiempo": [
                {
                    "id": st.id,
                    "actividad_id": st.actividad_id,
                    "inicio": st.inicio.strftime("%Y-%m-%dT%H:%M:%S"),
                    "fin": (st.fin or st.inicio).strftime("%Y-%m-%dT%H:%M:%S"),
                    "duracion_seg": int(st.duracion_seg or 0),
                    "fuera_horario": bool(st.fuera_horario),
                }
                for st in sesiones
            ],
            "items_planeacion": [
                {
                    "id": it.id,
                    "titulo": it.titulo,
                    "responsable": it.responsable or "",
                    "descripcion": it.descripcion or "",
                    "categoria_nombre": it.categoria.nombre if it.categoria else None,
                    "dia_semana": it.dia_semana,
                    "fecha_semana": it.fecha_semana.isoformat(),
                    "prioridad": it.prioridad,
                    "tiempo_estimado_min": it.tiempo_estimado_min,
                    "completado": bool(it.completado),
                }
                for it in planeacion
            ],
            "macro_tareas": [
                {
                    "id": m.id,
                    "titulo": m.titulo,
                    "descripcion": m.descripcion or "",
                    "responsable": m.responsable or "",
                    "prioridad": m.prioridad,
                    "estado": m.estado,
                    "fecha_inicio": m.fecha_inicio.isoformat(),
                    "fecha_fin": m.fecha_fin.isoformat() if m.fecha_fin else None,
                    "tiempo_dedicado_manual_min": int(m.tiempo_dedicado_manual_min or 0),
                }
                for m in macros
            ],
            "recordatorios_programados": [
                {
                    "id": r.id,
                    "titulo": r.titulo,
                    "descripcion": r.descripcion or "",
                    "fecha_hora": r.fecha_hora.strftime("%Y-%m-%dT%H:%M:%S"),
                    "prioridad": r.prioridad,
                    "recurrencia": r.recurrencia,
                    "dias_semana": r.dias_semana,
                    "completado": bool(r.completado),
                    "notificado": bool(r.notificado),
                }
                for r in recordatorios
            ],
        }

    def exportar_a_archivo(self, ruta_destino: Path | str) -> Path:
        ruta = Path(ruta_destino)
        ruta.parent.mkdir(parents=True, exist_ok=True)
        datos = self.construir_diccionario_universal()
        ruta.write_text(json.dumps(datos, ensure_ascii=False, indent=2), encoding="utf-8")
        return ruta

    def importar_desde_diccionario(self, raw: dict) -> ResumenImportacionJSON:
        """Fusiona un respaldo JSON (de Android o de otro PC) sin duplicar registros existentes."""
        if not isinstance(raw, dict):
            raise ValueError("El archivo JSON no tiene una estructura de objeto válida.")

        # Soporta tanto formato universal plano como el estado directo exportado por Android (store.state)
        data = raw.get("state") if isinstance(raw.get("state"), dict) else raw

        # 1. Categorías (mapeo de id_remoto -> id_local)
        cats_existentes = {
            c.nombre.strip().lower(): c
            for c in self.s.scalars(select(Categoria))
        }
        mapa_cat_id: dict[int, int] = {}
        cats_nuevas = 0
        for c_in in data.get("categorias") or []:
            nom = str(c_in.get("nombre") or "").strip()
            if not nom:
                continue
            clave = nom.lower()
            if clave not in cats_existentes:
                nueva_c = Categoria(
                    nombre=nom,
                    color=str(c_in.get("color") or "#003D95")[:9],
                    activo=bool(c_in.get("activo", True)),
                )
                self.s.add(nueva_c)
                self.s.flush()
                cats_existentes[clave] = nueva_c
                cats_nuevas += 1
            if c_in.get("id") is not None:
                try:
                    mapa_cat_id[int(c_in["id"])] = cats_existentes[clave].id
                except (TypeError, ValueError):
                    pass

        # 2. Solicitantes
        sols_existentes = {
            sol.nombre.strip().lower(): sol
            for sol in self.s.scalars(select(Solicitante))
        }
        mapa_sol_id: dict[int, int] = {}
        valores_tipo_sol = set(TipoSolicitante.valores())
        valores_prio = set(Prioridad.valores())
        for s_in in data.get("solicitantes") or []:
            nom = str(s_in.get("nombre") or "").strip()
            if not nom:
                continue
            clave = nom.lower()
            if clave not in sols_existentes:
                t_sol = str(s_in.get("tipo") or TipoSolicitante.COMPANERO.value)
                if t_sol not in valores_tipo_sol:
                    t_sol = TipoSolicitante.COMPANERO.value
                p_def = str(s_in.get("prioridad_defecto") or Prioridad.NORMAL.value)
                if p_def not in valores_prio:
                    p_def = Prioridad.NORMAL.value
                nuevo_s = Solicitante(
                    nombre=nom,
                    tipo=t_sol,
                    prioridad_defecto=p_def,
                    requiere_aprobacion=bool(s_in.get("requiere_aprobacion", False)),
                    activo=bool(s_in.get("activo", True)),
                )
                self.s.add(nuevo_s)
                self.s.flush()
                sols_existentes[clave] = nuevo_s
            if s_in.get("id") is not None:
                try:
                    mapa_sol_id[int(s_in["id"])] = sols_existentes[clave].id
                except (TypeError, ValueError):
                    pass

        # 3. Recordatorios programados (sin duplicar por título + fecha_hora)
        recs_existentes = {
            (r.titulo.strip().lower(), r.fecha_hora.replace(microsecond=0))
            for r in self.s.scalars(select(RecordatorioProgramado))
        }
        recs_nuevos = 0
        for r_in in data.get("recordatorios_programados") or []:
            tit = str(r_in.get("titulo") or "").strip()
            fh = _parse_iso_dt(r_in.get("fecha_hora"))
            if not tit or fh is None:
                continue
            clave_r = (tit.lower(), fh)
            if clave_r in recs_existentes:
                continue
            rec_canon = normalizar_recurrencia(r_in.get("recurrencia"))
            dias_norm = (
                normalizar_dias_semana(r_in.get("dias_semana"), fh)
                if rec_canon == "semanal"
                else None
            )
            nuevo_r = RecordatorioProgramado(
                titulo=tit,
                descripcion=(str(r_in.get("descripcion") or "").strip() or None),
                fecha_hora=fh,
                prioridad=normalizar_prioridad(r_in.get("prioridad")),
                recurrencia=rec_canon,
                dias_semana=dias_norm,
                completado=bool(r_in.get("completado", False)),
                notificado=bool(r_in.get("notificado", False)),
            )
            self.s.add(nuevo_r)
            recs_existentes.add(clave_r)
            recs_nuevos += 1

        # 4. Macro-tareas / Proyectos
        macros_existentes = {
            (m.titulo.strip().lower(), m.fecha_inicio)
            for m in self.s.scalars(select(MacroTarea))
        }
        macros_nuevas = 0
        valores_est_proy = set(EstadoProyecto.valores())
        for m_in in data.get("macro_tareas") or []:
            tit = str(m_in.get("titulo") or "").strip()
            f_ini = _parse_iso_date(m_in.get("fecha_inicio")) or ahora().date()
            if not tit:
                continue
            clave_m = (tit.lower(), f_ini)
            if clave_m in macros_existentes:
                continue
            prio_m = str(m_in.get("prioridad") or Prioridad.NORMAL.value)
            if prio_m not in valores_prio:
                prio_m = Prioridad.NORMAL.value
            est_m = str(m_in.get("estado") or EstadoProyecto.EN_CURSO.value)
            if est_m not in valores_est_proy:
                est_m = EstadoProyecto.EN_CURSO.value
            nueva_m = MacroTarea(
                titulo=tit,
                descripcion=(str(m_in.get("descripcion") or "").strip() or None),
                responsable=str(m_in.get("responsable") or "").strip(),
                prioridad=prio_m,
                estado=est_m,
                fecha_inicio=f_ini,
                fecha_fin=_parse_iso_date(m_in.get("fecha_fin")),
                tiempo_dedicado_manual_min=int(m_in.get("tiempo_dedicado_manual_min") or 0),
                unidad_tiempo=UnidadTiempo.SEMANAS.value,
            )
            self.s.add(nueva_m)
            macros_existentes.add(clave_m)
            macros_nuevas += 1

        # 5. Tablero de Planeación semanal
        plan_existente = {
            (p.titulo.strip().lower(), p.fecha_semana, p.dia_semana)
            for p in self.s.scalars(select(ItemPlaneacion))
        }
        plan_nueva = 0
        for p_in in data.get("items_planeacion") or []:
            tit = str(p_in.get("titulo") or "").strip()
            f_sem = _parse_iso_date(p_in.get("fecha_semana"))
            if not tit or f_sem is None:
                continue
            dia_s = p_in.get("dia_semana")
            dia_int = int(dia_s) if dia_s is not None and str(dia_s).lstrip("-").isdigit() else None
            if dia_int is not None and not (0 <= dia_int <= 6):
                dia_int = None
            clave_p = (tit.lower(), f_sem, dia_int)
            if clave_p in plan_existente:
                continue
            prio_p = str(p_in.get("prioridad") or Prioridad.NORMAL.value)
            if prio_p not in valores_prio:
                prio_p = Prioridad.NORMAL.value
            cat_nom_p = str(p_in.get("categoria_nombre") or "").strip().lower()
            cat_id_p = cats_existentes[cat_nom_p].id if cat_nom_p in cats_existentes else None
            nuevo_p = ItemPlaneacion(
                titulo=tit,
                responsable=str(p_in.get("responsable") or "").strip(),
                descripcion=(str(p_in.get("descripcion") or "").strip() or None),
                categoria_id=cat_id_p,
                dia_semana=dia_int,
                fecha_semana=f_sem,
                prioridad=prio_p,
                tiempo_estimado_min=(
                    int(p_in["tiempo_estimado_min"])
                    if p_in.get("tiempo_estimado_min")
                    else None
                ),
                completado=bool(p_in.get("completado", False)),
            )
            self.s.add(nuevo_p)
            plan_existente.add(clave_p)
            plan_nueva += 1

        # 6. Jornadas, Actividades y Sesiones de tiempo
        jornadas_por_fecha = {
            j.fecha: j for j in self.s.scalars(select(Jornada))
        }
        mapa_jornada_fecha_remota: dict[int, date] = {}
        for j_in in data.get("jornadas") or []:
            f_j = _parse_iso_date(j_in.get("fecha"))
            if f_j is None:
                continue
            if j_in.get("id") is not None:
                try:
                    mapa_jornada_fecha_remota[int(j_in["id"])] = f_j
                except (TypeError, ValueError):
                    pass
            if f_j not in jornadas_por_fecha:
                est_j = str(j_in.get("estado") or EstadoJornada.ABIERTA.value)
                if est_j not in set(EstadoJornada.valores()):
                    est_j = EstadoJornada.ABIERTA.value
                nueva_j = Jornada(
                    fecha=f_j,
                    es_laboral=bool(j_in.get("es_laboral", True)),
                    duracion_jornada_seg=int(j_in.get("duracion_jornada_seg") or 0),
                    estado=est_j,
                )
                self.s.add(nueva_j)
                self.s.flush()
                jornadas_por_fecha[f_j] = nueva_j

        acts_existentes = {
            (a.jornada.fecha, a.nombre.strip().lower())
            for a in self.s.scalars(select(Actividad))
            if a.jornada is not None
        }
        sesiones_por_act_remota: dict[int, list[dict]] = {}
        for st_in in data.get("sesiones_tiempo") or []:
            try:
                aid_rem = int(st_in["actividad_id"])
                sesiones_por_act_remota.setdefault(aid_rem, []).append(st_in)
            except (KeyError, TypeError, ValueError):
                continue

        valores_tipo_act = set(TipoActividad.valores())
        valores_est_act = set(EstadoActividad.valores()) - {EstadoActividad.EN_CURSO.value}
        acts_nuevas = 0

        for a_in in data.get("actividades") or []:
            nom_a = str(a_in.get("nombre") or "").strip()
            if not nom_a:
                continue
            f_a = _parse_iso_date(a_in.get("fecha"))
            if f_a is None and a_in.get("jornada_id") is not None:
                try:
                    f_a = mapa_jornada_fecha_remota.get(int(a_in["jornada_id"]))
                except (TypeError, ValueError):
                    f_a = None
            if f_a is None:
                dt_c = _parse_iso_dt(a_in.get("creada_en"))
                f_a = dt_c.date() if dt_c else ahora().date()

            if f_a not in jornadas_por_fecha:
                nueva_j = Jornada(fecha=f_a, es_laboral=(f_a.weekday() < 6))
                self.s.add(nueva_j)
                self.s.flush()
                jornadas_por_fecha[f_a] = nueva_j

            clave_a = (f_a, nom_a.lower())
            if clave_a in acts_existentes:
                continue

            cat_local_id: int | None = None
            if a_in.get("categoria_nombre"):
                cn = str(a_in["categoria_nombre"]).strip().lower()
                if cn in cats_existentes:
                    cat_local_id = cats_existentes[cn].id
            elif a_in.get("categoria_id") is not None:
                try:
                    cat_local_id = mapa_cat_id.get(int(a_in["categoria_id"]))
                except (TypeError, ValueError):
                    pass

            sol_local_id: int | None = None
            if a_in.get("solicitante_nombre"):
                sn = str(a_in["solicitante_nombre"]).strip().lower()
                if sn in sols_existentes:
                    sol_local_id = sols_existentes[sn].id
            elif a_in.get("solicitante_id") is not None:
                try:
                    sol_local_id = mapa_sol_id.get(int(a_in["solicitante_id"]))
                except (TypeError, ValueError):
                    pass

            tipo_a = str(a_in.get("tipo") or TipoActividad.PLANEADA.value)
            if tipo_a not in valores_tipo_act:
                tipo_a = TipoActividad.PLANEADA.value
            prio_a = str(a_in.get("prioridad") or Prioridad.NORMAL.value)
            if prio_a not in valores_prio:
                prio_a = Prioridad.NORMAL.value
            est_a = str(a_in.get("estado") or EstadoActividad.PENDIENTE.value)
            if est_a == EstadoActividad.EN_CURSO.value:
                est_a = EstadoActividad.PAUSADA.value
            elif est_a not in valores_est_act:
                est_a = EstadoActividad.PENDIENTE.value

            nueva_act = Actividad(
                jornada_id=jornadas_por_fecha[f_a].id,
                categoria_id=cat_local_id,
                solicitante_id=sol_local_id,
                nombre=nom_a,
                tipo=tipo_a,
                prioridad=prio_a,
                estado=est_a,
                aprobacion_estado=EstadoAprobacion.NO_REQUERIDA.value,
                tiempo_estimado_min=(
                    int(a_in["tiempo_estimado_min"])
                    if a_in.get("tiempo_estimado_min")
                    else None
                ),
                notas=(str(a_in.get("notas") or "").strip() or None),
                descripcion=(str(a_in.get("descripcion") or "").strip() or None),
                creada_en=_parse_iso_dt(a_in.get("creada_en")) or ahora(),
                finalizada_en=_parse_iso_dt(a_in.get("finalizada_en")),
            )
            self.s.add(nueva_act)
            self.s.flush()
            acts_existentes.add(clave_a)
            acts_nuevas += 1

            try:
                rem_id = int(a_in.get("id")) if a_in.get("id") is not None else -1
            except (TypeError, ValueError):
                rem_id = -1
            for st_in in sesiones_por_act_remota.get(rem_id, []):
                dt_i = _parse_iso_dt(st_in.get("inicio"))
                dt_f = _parse_iso_dt(st_in.get("fin")) or dt_i
                if dt_i is None or dt_f is None:
                    continue
                if dt_f < dt_i:
                    dt_f = dt_i
                dur = int(st_in.get("duracion_seg") or max(0, int((dt_f - dt_i).total_seconds())))
                self.s.add(
                    SesionTiempo(
                        actividad_id=nueva_act.id,
                        inicio=dt_i,
                        fin=dt_f,
                        duracion_seg=max(0, dur),
                        fuera_horario=bool(st_in.get("fuera_horario", False)),
                        lugar=Lugar.OFICINA.value,
                    )
                )

        self.s.flush()
        return ResumenImportacionJSON(
            categorias_nuevas=cats_nuevas,
            recordatorios_nuevos=recs_nuevos,
            actividades_nuevas=acts_nuevas,
            planeacion_nueva=plan_nueva,
            macrotareas_nuevas=macros_nuevas,
        )

    def importar_desde_archivo(self, ruta_json: Path | str) -> ResumenImportacionJSON:
        ruta = Path(ruta_json)
        contenido = json.loads(ruta.read_text(encoding="utf-8"))
        return self.importar_desde_diccionario(contenido)
