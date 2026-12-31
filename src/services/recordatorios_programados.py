"""Servicio de Recordatorios Programados por fecha, hora, prioridad y recurrencia inteligente.

Integra de forma nativa todas las funcionalidades de ``app_recordatorios`` y las amplía en v1.4.0:
- Alta, edición (con rearme automático de ``notificado=False``), completado y eliminación.
- Recurrencia automática: ``ninguna`` (una sola vez), ``diaria``, ``laborales`` (Lun–Vie),
  ``semanal`` (uno o varios días de la semana) y ``mensual`` (mismo día del mes con ajuste de fin de mes).
- Al completar un recordatorio recurrente, avanza automáticamente a la siguiente fecha/hora futura
  y rearma la alarma sin perderlo.
- Conversión directa en 1 clic de cualquier recordatorio en una **Actividad con cronómetro en curso**.
- Detección de recordatorios vencidos y cálculo de estado atrasado (> 5 minutos).
- Posposición rápida (snooze), métricas ejecutivas (KPIs) e importación desde ``recordatorios.db``.
"""

from __future__ import annotations

import calendar
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from pathlib import Path
import sqlite3

from sqlalchemy import select
from sqlalchemy.orm import Session

from data.enums import Prioridad, PrioridadRecordatorio, RecurrenciaRecordatorio
from data.models import Actividad, RecordatorioProgramado
from data.tiempo import ahora

SEGUNDOS_UMBRAL_ATRASO = 300  # > 5 minutos tarde se marca como ATRASADO

_MAPA_PRIORIDAD: dict[str, str] = {
    "alta": PrioridadRecordatorio.ALTA.value,
    "media": PrioridadRecordatorio.MEDIA.value,
    "baja": PrioridadRecordatorio.BAJA.value,
}

_ETIQUETA_PRIORIDAD: dict[str, str] = {
    PrioridadRecordatorio.ALTA.value: "Alta",
    PrioridadRecordatorio.MEDIA.value: "Media",
    PrioridadRecordatorio.BAJA.value: "Baja",
}

_MAPA_RECURRENCIA: dict[str, str] = {
    "ninguna": RecurrenciaRecordatorio.NINGUNA.value,
    "una_vez": RecurrenciaRecordatorio.NINGUNA.value,
    "diaria": RecurrenciaRecordatorio.DIARIA.value,
    "laborales": RecurrenciaRecordatorio.LABORALES.value,
    "semanal": RecurrenciaRecordatorio.SEMANAL.value,
    "mensual": RecurrenciaRecordatorio.MENSUAL.value,
}

_NOMBRES_DIAS_CORTOS = ["Lun", "Mar", "Mié", "Jue", "Vie", "Sáb", "Dom"]


def normalizar_prioridad(valor: str | None) -> str:
    """Convierte 'Alta'/'Media'/'Baja' (o minúsculas) al valor canónico del enum."""
    if not valor:
        return PrioridadRecordatorio.ALTA.value
    limpio = valor.strip().lower()
    return _MAPA_PRIORIDAD.get(limpio, PrioridadRecordatorio.ALTA.value)


def etiqueta_prioridad(valor: str | None) -> str:
    """Devuelve la etiqueta legible ('Alta', 'Media', 'Baja')."""
    canon = normalizar_prioridad(valor)
    return _ETIQUETA_PRIORIDAD.get(canon, "Alta")


def normalizar_recurrencia(valor: str | None) -> str:
    """Convierte cualquier código de recurrencia al valor canónico del enum."""
    if not valor:
        return RecurrenciaRecordatorio.NINGUNA.value
    limpio = valor.strip().lower()
    return _MAPA_RECURRENCIA.get(limpio, RecurrenciaRecordatorio.NINGUNA.value)


def normalizar_dias_semana(dias: str | list[int] | None, fecha_base: datetime | None = None) -> str | None:
    """Normaliza una cadena o lista de días ``0..6`` (0=Lunes..6=Domingo) a formato ``'0,2,4'``."""
    nums: set[int] = set()
    if isinstance(dias, str):
        for parte in dias.split(","):
            p = parte.strip()
            if p.isdigit():
                n = int(p)
                if 0 <= n <= 6:
                    nums.add(n)
    elif isinstance(dias, (list, tuple, set)):
        for item in dias:
            try:
                n = int(item)
                if 0 <= n <= 6:
                    nums.add(n)
            except (TypeError, ValueError):
                continue
    if not nums and fecha_base is not None:
        nums.add(fecha_base.weekday())
    return ",".join(str(x) for x in sorted(nums)) if nums else None


def etiqueta_recurrencia(recurrencia: str | None, dias_semana: str | None = None) -> str:
    """Devuelve una descripción amigable de la frecuencia del recordatorio."""
    rec = normalizar_recurrencia(recurrencia)
    if rec == RecurrenciaRecordatorio.DIARIA.value:
        return "Repite todos los días"
    if rec == RecurrenciaRecordatorio.LABORALES.value:
        return "Repite Lun a Vie"
    if rec == RecurrenciaRecordatorio.SEMANAL.value:
        norm = normalizar_dias_semana(dias_semana)
        if norm:
            nombres = [_NOMBRES_DIAS_CORTOS[int(x)] for x in norm.split(",")]
            return f"Semanal ({', '.join(nombres)})"
        return "Repite cada semana"
    if rec == RecurrenciaRecordatorio.MENSUAL.value:
        return "Repite cada mes"
    return "Una sola vez"


def calcular_siguiente_ocurrencia(
    fecha_programada: datetime,
    recurrencia: str | None,
    dias_semana: str | None = None,
    *,
    referencia: datetime | None = None,
) -> datetime | None:
    """Calcula la próxima ocurrencia estrictamente posterior a ``max(fecha_programada, referencia)``."""
    rec = normalizar_recurrencia(recurrencia)
    if rec == RecurrenciaRecordatorio.NINGUNA.value:
        return None

    ref = (referencia or ahora()).replace(microsecond=0)
    hora_obj = fecha_programada.time().replace(second=0, microsecond=0)
    piso = max(fecha_programada.replace(microsecond=0), ref)

    if rec == RecurrenciaRecordatorio.DIARIA.value:
        cand = datetime.combine(fecha_programada.date() + timedelta(days=1), hora_obj)
        if cand <= piso:
            cand = datetime.combine(piso.date(), hora_obj)
            if cand <= piso:
                cand += timedelta(days=1)
        return cand

    if rec == RecurrenciaRecordatorio.LABORALES.value:
        dia = max(fecha_programada.date() + timedelta(days=1), piso.date())
        for _ in range(14):
            cand = datetime.combine(dia, hora_obj)
            if dia.weekday() < 5 and cand > piso:
                return cand
            dia += timedelta(days=1)
        return datetime.combine(dia, hora_obj)

    if rec == RecurrenciaRecordatorio.SEMANAL.value:
        norm = normalizar_dias_semana(dias_semana, fecha_programada)
        permitidos = {int(x) for x in norm.split(",")} if norm else {fecha_programada.weekday()}
        dia = max(fecha_programada.date() + timedelta(days=1), piso.date())
        for _ in range(15):
            cand = datetime.combine(dia, hora_obj)
            if dia.weekday() in permitidos and cand > piso:
                return cand
            dia += timedelta(days=1)
        return datetime.combine(fecha_programada.date() + timedelta(days=7), hora_obj)

    if rec == RecurrenciaRecordatorio.MENSUAL.value:
        dia_deseado = fecha_programada.day
        y, m = fecha_programada.year, fecha_programada.month
        for _ in range(240):
            m += 1
            if m > 12:
                m = 1
                y += 1
            ultimo_dia = calendar.monthrange(y, m)[1]
            cand = datetime.combine(date(y, m, min(dia_deseado, ultimo_dia)), hora_obj)
            if cand > piso:
                return cand

    return None


def formatear_hora_12h(momento: datetime) -> str:
    """Formatea la hora en formato amigable de 12 horas (ej. '3:45 p. m.')."""
    h24 = momento.hour
    suf = "p. m." if h24 >= 12 else "a. m."
    h12 = h24 % 12 or 12
    return f"{h12}:{momento.minute:02d} {suf}"


def formatear_fecha_hora_amigable(momento: datetime, referencia: datetime | None = None) -> str:
    """Formatea fecha y hora con contexto relativo ('Hoy · 3:45 p. m.', 'Mañana · 8:00 a. m.')."""
    ref = referencia or ahora()
    hora_txt = formatear_hora_12h(momento)
    f_obj = momento.date()
    f_hoy = ref.date()
    if f_obj == f_hoy:
        return f"Hoy · {hora_txt}"
    if f_obj == f_hoy + timedelta(days=1):
        return f"Mañana · {hora_txt}"
    if f_obj == f_hoy - timedelta(days=1):
        return f"Ayer · {hora_txt}"
    return f"{momento.strftime('%d/%m/%Y')} · {hora_txt}"


def describir_tiempo_relativo(momento: datetime, referencia: datetime | None = None) -> tuple[str, str]:
    """Devuelve ``(texto, categoria)`` donde categoría es ``'pronto'``, ``'futuro'`` o ``'vencido'``."""
    ref = referencia or ahora()
    diff_seg = (momento - ref).total_seconds()
    diff_min = round(diff_seg / 60.0)

    if diff_seg >= 0:
        if diff_min <= 1:
            return "En menos de 1 min", "pronto"
        if diff_min < 60:
            return f"En {diff_min} min", ("pronto" if diff_min <= 15 else "futuro")
        horas, mins = divmod(diff_min, 60)
        if horas < 24:
            return (f"En {horas} h {mins} m" if mins else f"En {horas} h"), "futuro"
        dias = horas // 24
        return ("En 1 día" if dias == 1 else f"En {dias} días"), "futuro"

    atraso_min = abs(diff_min)
    if atraso_min < 1:
        return "Ahora mismo", "pronto"
    if atraso_min < 60:
        return f"Hace {atraso_min} min", "vencido"
    horas = atraso_min // 60
    if horas < 24:
        return f"Hace {horas} h", "vencido"
    dias = horas // 24
    return ("Hace 1 día" if dias == 1 else f"Hace {dias} días"), "vencido"


def parsear_fecha_hora_sqlite(texto: str) -> datetime:
    """Interpreta fechas ISO guardadas en SQLite ('YYYY-MM-DD HH:MM:SS' o similares)."""
    limpio = (texto or "").strip()
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%dT%H:%M:%S", "%d/%m/%Y %H:%M"):
        try:
            return datetime.strptime(limpio, fmt)
        except ValueError:
            continue
    return datetime.fromisoformat(limpio)


def rutas_candidatas_db_legada() -> list[Path]:
    """Posibles ubicaciones del archivo ``recordatorios.db`` de la app anterior."""
    raiz_proyecto = Path(__file__).resolve().parents[2]
    candidatas = [
        raiz_proyecto.parent / "app_recordatorios" / "recordatorios.db",
        Path.home() / "Desktop" / "app_recordatorios" / "recordatorios.db",
        Path.home() / "Escritorio" / "app_recordatorios" / "recordatorios.db",
    ]
    unicas: list[Path] = []
    vistas: set[str] = set()
    for ruta in candidatas:
        clave = str(ruta).lower()
        if clave not in vistas:
            vistas.add(clave)
            unicas.append(ruta)
    return unicas


@dataclass(frozen=True)
class AlertaRecordatorioProgramado:
    """Datos listos para presentar la notificación nativa y alerta visual."""

    recordatorio_id: int
    titulo: str
    descripcion: str
    prioridad: str  # 'alta' | 'media' | 'baja'
    etiqueta_prioridad: str  # 'Alta' | 'Media' | 'Baja'
    fecha_hora: datetime
    atrasado: bool
    encabezado: str
    mensaje: str
    recurrencia: str = "ninguna"
    etiqueta_recurrencia: str = "Una sola vez"


def construir_alerta_recordatorio(
    rec: RecordatorioProgramado,
    *,
    momento_actual: datetime | None = None,
) -> AlertaRecordatorioProgramado:
    """Construye el encabezado y mensaje exactos (incluyendo detección de ATRASADO > 5 min)."""
    ref = momento_actual or ahora()
    etiq = etiqueta_prioridad(rec.prioridad)
    rec_canon = normalizar_recurrencia(getattr(rec, "recurrencia", None))
    rec_etiq = etiqueta_recurrencia(rec_canon, getattr(rec, "dias_semana", None))
    base_msg = (rec.descripcion or "").strip() or "Tienes un recordatorio pendiente."

    segundos_atraso = (ref - rec.fecha_hora).total_seconds()
    es_atrasado = segundos_atraso > SEGUNDOS_UMBRAL_ATRASO

    if es_atrasado:
        encabezado = f"{etiq.upper()} · ATRASADO: {rec.titulo}"
        mensaje = f"Programado para las {rec.fecha_hora.strftime('%d/%m %H:%M')}. {base_msg}"
    else:
        encabezado = f"{etiq.upper()} · {rec.titulo}"
        mensaje = base_msg

    return AlertaRecordatorioProgramado(
        recordatorio_id=rec.id,
        titulo=rec.titulo,
        descripcion=(rec.descripcion or "").strip(),
        prioridad=normalizar_prioridad(rec.prioridad),
        etiqueta_prioridad=etiq,
        fecha_hora=rec.fecha_hora,
        atrasado=es_atrasado,
        encabezado=encabezado,
        mensaje=mensaje,
        recurrencia=rec_canon,
        etiqueta_recurrencia=rec_etiq,
    )


class ServicioRecordatoriosProgramados:
    """Gestión CRUD, recurrencias, conversión a actividad e importación de recordatorios."""

    def __init__(self, sesion: Session) -> None:
        self.s = sesion

    def crear(
        self,
        titulo: str,
        fecha_hora: datetime,
        prioridad: str = PrioridadRecordatorio.ALTA.value,
        descripcion: str | None = None,
        *,
        recurrencia: str = RecurrenciaRecordatorio.NINGUNA.value,
        dias_semana: str | list[int] | None = None,
    ) -> RecordatorioProgramado:
        titulo_limpio = (titulo or "").strip()
        if not titulo_limpio:
            raise ValueError("El título es obligatorio.")

        desc_limpia = (descripcion or "").strip() or None
        fh_normalizada = fecha_hora.replace(microsecond=0)
        rec_canon = normalizar_recurrencia(recurrencia)
        dias_norm = (
            normalizar_dias_semana(dias_semana, fh_normalizada)
            if rec_canon == RecurrenciaRecordatorio.SEMANAL.value
            else None
        )

        rec = RecordatorioProgramado(
            titulo=titulo_limpio,
            descripcion=desc_limpia,
            fecha_hora=fh_normalizada,
            prioridad=normalizar_prioridad(prioridad),
            recurrencia=rec_canon,
            dias_semana=dias_norm,
            completado=False,
            notificado=False,
        )
        self.s.add(rec)
        self.s.flush()
        return rec

    def actualizar(
        self,
        recordatorio_id: int,
        *,
        titulo: str,
        fecha_hora: datetime,
        prioridad: str,
        descripcion: str | None = None,
        recurrencia: str | None = None,
        dias_semana: str | list[int] | None = None,
    ) -> RecordatorioProgramado:
        rec = self.s.get(RecordatorioProgramado, recordatorio_id)
        if rec is None:
            raise LookupError(f"No existe el recordatorio con id={recordatorio_id}.")

        titulo_limpio = (titulo or "").strip()
        if not titulo_limpio:
            raise ValueError("El título es obligatorio.")

        fh_norm = fecha_hora.replace(microsecond=0)
        rec.titulo = titulo_limpio
        rec.descripcion = (descripcion or "").strip() or None
        rec.fecha_hora = fh_norm
        rec.prioridad = normalizar_prioridad(prioridad)
        if recurrencia is not None:
            rec_canon = normalizar_recurrencia(recurrencia)
            rec.recurrencia = rec_canon
            rec.dias_semana = (
                normalizar_dias_semana(dias_semana, fh_norm)
                if rec_canon == RecurrenciaRecordatorio.SEMANAL.value
                else None
            )
        # Al editar se rearma la notificación para que vuelva a avisar en la nueva fecha/hora
        rec.notificado = False
        self.s.flush()
        return rec

    def eliminar(self, recordatorio_id: int) -> bool:
        rec = self.s.get(RecordatorioProgramado, recordatorio_id)
        if rec is None:
            return False
        self.s.delete(rec)
        self.s.flush()
        return True

    def marcar_completado(
        self,
        recordatorio_id: int,
        completado: bool = True,
        *,
        referencia: datetime | None = None,
    ) -> RecordatorioProgramado | None:
        """Marca un recordatorio como completado; si es recurrente, lo avanza a su próxima ocurrencia."""
        rec = self.s.get(RecordatorioProgramado, recordatorio_id)
        if rec is None:
            return None
        ref = referencia or ahora()

        if completado:
            rec_canon = normalizar_recurrencia(rec.recurrencia)
            if rec_canon != RecurrenciaRecordatorio.NINGUNA.value:
                siguiente = calcular_siguiente_ocurrencia(
                    rec.fecha_hora,
                    rec_canon,
                    rec.dias_semana,
                    referencia=ref,
                )
                if siguiente is not None:
                    rec.fecha_hora = siguiente
                    rec.completado = False
                    rec.notificado = False
                    self.s.flush()
                    return rec
            rec.completado = True
        else:
            rec.completado = False
            if rec.fecha_hora > ref:
                rec.notificado = False

        self.s.flush()
        return rec

    def convertir_en_actividad_en_curso(
        self,
        recordatorio_id: int,
        *,
        momento: datetime | None = None,
    ) -> Actividad:
        """Convierte el recordatorio en una actividad de hoy, inicia el cronómetro y lo marca atendido."""
        from services.actividades import ServicioActividades
        from services.cronometro import AccionSobreActiva, ServicioCronometro

        rec = self.s.get(RecordatorioProgramado, recordatorio_id)
        if rec is None:
            raise LookupError(f"No existe el recordatorio con id={recordatorio_id}.")

        instante = momento or ahora()
        mapa_prio = {
            PrioridadRecordatorio.ALTA.value: Prioridad.MAXIMA,
            PrioridadRecordatorio.MEDIA.value: Prioridad.NORMAL,
            PrioridadRecordatorio.BAJA.value: Prioridad.MINIMA,
        }
        prio_act = mapa_prio.get(normalizar_prioridad(rec.prioridad), Prioridad.NORMAL)

        srv_act = ServicioActividades(self.s)
        cron = ServicioCronometro(self.s)

        act = srv_act.crear_no_planeada(
            rec.titulo,
            descripcion=(rec.descripcion or "").strip() or None,
            momento=instante,
        )
        act.prioridad = prio_act.value
        if rec.descripcion and rec.descripcion.strip():
            act.notas = rec.descripcion.strip()
        self.s.flush()

        cron.iniciar(
            act,
            accion_sobre_activa=AccionSobreActiva.DETENER,
            momento=instante,
        )
        self.marcar_completado(rec.id, True, referencia=instante)
        return act

    def marcar_notificado(
        self, recordatorio_id: int, notificado: bool = True
    ) -> RecordatorioProgramado | None:
        rec = self.s.get(RecordatorioProgramado, recordatorio_id)
        if rec is None:
            return None
        rec.notificado = bool(notificado)
        self.s.flush()
        return rec

    def posponer(
        self,
        recordatorio_id: int,
        minutos: int = 10,
        *,
        momento_base: datetime | None = None,
    ) -> RecordatorioProgramado | None:
        rec = self.s.get(RecordatorioProgramado, recordatorio_id)
        if rec is None:
            return None
        base = max(momento_base or ahora(), rec.fecha_hora)
        rec.fecha_hora = (base + timedelta(minutes=max(1, minutos))).replace(
            second=0, microsecond=0
        )
        rec.notificado = False
        rec.completado = False
        self.s.flush()
        return rec

    def obtener(self, recordatorio_id: int) -> RecordatorioProgramado | None:
        return self.s.get(RecordatorioProgramado, recordatorio_id)

    def listar(
        self,
        *,
        filtro_estado: str = "todos",
        filtro_prioridad: str = "todas",
        busqueda: str = "",
    ) -> list[RecordatorioProgramado]:
        stmt = select(RecordatorioProgramado).order_by(
            RecordatorioProgramado.completado.asc(),
            RecordatorioProgramado.fecha_hora.asc(),
            RecordatorioProgramado.id.asc(),
        )

        est = (filtro_estado or "todos").strip().lower()
        if est == "pendientes":
            stmt = stmt.where(RecordatorioProgramado.completado.is_(False))
        elif est == "hoy":
            hoy_d = ahora().date()
            ini_hoy = datetime.combine(hoy_d, datetime.min.time())
            fin_hoy = datetime.combine(hoy_d, datetime.max.time())
            stmt = stmt.where(
                RecordatorioProgramado.completado.is_(False),
                RecordatorioProgramado.fecha_hora >= ini_hoy,
                RecordatorioProgramado.fecha_hora <= fin_hoy,
            )
        elif est == "recurrentes":
            stmt = stmt.where(
                RecordatorioProgramado.recurrencia != RecurrenciaRecordatorio.NINGUNA.value
            )
        elif est == "completados":
            stmt = stmt.where(RecordatorioProgramado.completado.is_(True))

        prio = (filtro_prioridad or "todas").strip().lower()
        if prio in _MAPA_PRIORIDAD:
            stmt = stmt.where(RecordatorioProgramado.prioridad == _MAPA_PRIORIDAD[prio])

        items = list(self.s.scalars(stmt))

        q = (busqueda or "").strip().lower()
        if q:
            items = [
                r
                for r in items
                if q in r.titulo.lower() or q in (r.descripcion or "").lower()
            ]
        return items

    def obtener_pendientes_por_notificar(
        self, momento: datetime | None = None
    ) -> list[RecordatorioProgramado]:
        """Devuelve recordatorios cuya fecha/hora ya llegó, no completados y aún no notificados."""
        corte = momento or ahora()
        stmt = (
            select(RecordatorioProgramado)
            .where(
                RecordatorioProgramado.fecha_hora <= corte,
                RecordatorioProgramado.completado.is_(False),
                RecordatorioProgramado.notificado.is_(False),
            )
            .order_by(RecordatorioProgramado.fecha_hora.asc(), RecordatorioProgramado.id.asc())
        )
        return list(self.s.scalars(stmt))

    def evaluar_y_marcar_vencidos(
        self, momento: datetime | None = None
    ) -> list[AlertaRecordatorioProgramado]:
        """Detecta vencidos pendientes, los marca como notificados y devuelve sus alertas."""
        ref = momento or ahora()
        vencidos = self.obtener_pendientes_por_notificar(ref)
        alertas: list[AlertaRecordatorioProgramado] = []
        for rec in vencidos:
            alertas.append(construir_alerta_recordatorio(rec, momento_actual=ref))
            rec.notificado = True
        if vencidos:
            self.s.flush()
        return alertas

    def resumen_kpis(self, momento: datetime | None = None) -> dict[str, int]:
        """Calcula indicadores clave para las tarjetas de resumen de la vista."""
        ref = momento or ahora()
        hoy: date = ref.date()
        todos = list(self.s.scalars(select(RecordatorioProgramado)))
        pendientes = [r for r in todos if not r.completado]
        completados = [r for r in todos if r.completado]
        para_hoy = [r for r in pendientes if r.fecha_hora.date() == hoy]
        alta_pend = [
            r
            for r in pendientes
            if normalizar_prioridad(r.prioridad) == PrioridadRecordatorio.ALTA.value
        ]
        recurrentes = [
            r
            for r in todos
            if normalizar_recurrencia(r.recurrencia) != RecurrenciaRecordatorio.NINGUNA.value
        ]
        vencidos = [r for r in pendientes if r.fecha_hora < ref]
        return {
            "total": len(todos),
            "pendientes": len(pendientes),
            "para_hoy": len(para_hoy),
            "alta_pendientes": len(alta_pend),
            "recurrentes": len(recurrentes),
            "completados": len(completados),
            "vencidos": len(vencidos),
        }

    def importar_desde_sqlite(self, ruta_db: Path | str) -> int:
        """Importa sin duplicar registros desde ``recordatorios.db`` de la app independiente."""
        ruta = Path(ruta_db)
        if not ruta.is_file():
            return 0

        existentes = {
            (r.titulo.strip().lower(), r.fecha_hora.replace(microsecond=0))
            for r in self.s.scalars(select(RecordatorioProgramado))
        }

        importados = 0
        conn = sqlite3.connect(str(ruta))
        try:
            conn.row_factory = sqlite3.Row
            tablas = {
                fila[0]
                for fila in conn.execute(
                    "SELECT name FROM sqlite_master WHERE type='table'"
                ).fetchall()
            }
            if "recordatorios" not in tablas:
                return 0

            filas = conn.execute(
                "SELECT titulo, descripcion, fecha_hora, prioridad, completado, notificado "
                "FROM recordatorios ORDER BY id ASC"
            ).fetchall()

            for fila in filas:
                titulo = (fila["titulo"] or "").strip()
                if not titulo:
                    continue
                try:
                    fh = parsear_fecha_hora_sqlite(str(fila["fecha_hora"])).replace(microsecond=0)
                except ValueError:
                    continue

                clave = (titulo.lower(), fh)
                if clave in existentes:
                    continue

                rec = RecordatorioProgramado(
                    titulo=titulo,
                    descripcion=(fila["descripcion"] or "").strip() or None,
                    fecha_hora=fh,
                    prioridad=normalizar_prioridad(fila["prioridad"]),
                    recurrencia=RecurrenciaRecordatorio.NINGUNA.value,
                    completado=bool(fila["completado"]),
                    notificado=bool(fila["notificado"]),
                )
                self.s.add(rec)
                existentes.add(clave)
                importados += 1

            if importados > 0:
                self.s.flush()
        finally:
            conn.close()

        return importados
