"""Generador nativo de libros ejecutivos Excel (.xlsx OpenXML) sin dependencias externas.

Construye archivos ``.xlsx`` 100 % compatibles con Microsoft Excel, LibreOffice Calc y
Google Sheets usando únicamente la biblioteca estándar de Python (``zipfile`` + ``xml``):
- Encabezados corporativos con paleta Gente Útil, bordes suaves, autofiltros y paneles inmovilizados.
- Anchos de columna autoajustados según el contenido real.
- Tipos numéricos nativos y fórmulas ``SUM(...)`` reales en las filas de totales.
- 4 hojas ejecutivas:
  1. ``Resumen Ejecutivo``
  2. ``Actividades``
  3. ``Pausas``
  4. ``Proyectos y Recordatorios``
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from xml.sax.saxutils import escape
import zipfile

from sqlalchemy import select
from sqlalchemy.orm import Session

from config import rutas
from data.enums import EstadoActividad, Prioridad, TipoActividad, TipoPausa
from data.models import (
    Actividad,
    Jornada,
    MacroTarea,
    Pausa,
    RecordatorioProgramado,
    Usuario,
)
from data.repositorios.configuracion import RepoConfiguracion
from data.tiempo import ahora
from services.actividades import ServicioActividades
from services.historial import FiltrosHistorial, ServicioHistorial
from services.macrotareas import ServicioMacroTareas
from services.productividad import ServicioProductividad
from services.recordatorios_programados import (
    etiqueta_prioridad,
    etiqueta_recurrencia,
)
from services.whatsapp import formatear_duracion_corta


def _letra_col(idx_1_based: int) -> str:
    resultado = ""
    n = idx_1_based
    while n > 0:
        n, rem = divmod(n - 1, 26)
        resultado = chr(65 + rem) + resultado
    return resultado


def _limpiar_xml(texto: str) -> str:
    # Elimina caracteres de control inválidos en XML 1.0 excepto \t, \n, \r
    limpio = "".join(
        ch for ch in str(texto) if ch in ("\t", "\n", "\r") or ord(ch) >= 0x20
    )
    return escape(limpio)


@dataclass(frozen=True)
class CeldaXLSX:
    valor: str | int | float | None
    estilo: int = 0  # 0=normal, 1=titulo_hero, 2=subtitulo, 3=header_tabla, 4=numero, 5=total_texto, 6=total_num, 7=destacado
    es_formula: bool = False


@dataclass
class HojaXLSX:
    nombre: str
    filas: list[list[CeldaXLSX]]
    anchos: list[float] | None = None
    fila_autofiltro: int | None = None  # 1-based row index of table header
    inmovilizar_fila: int | None = None  # Freeze rows up to this 1-based row


def _construir_styles_xml(hex_primario: str = "#003D95") -> str:
    hex_clean = (hex_primario or "#003D95").lstrip("#").upper()
    if len(hex_clean) != 6:
        hex_clean = "003D95"
    argb_prim = f"FF{hex_clean}"

    return f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">
  <numFmts count="1">
    <numFmt numFmtId="164" formatCode="#,##0.0"/>
  </numFmts>
  <fonts count="5">
    <font><sz val="10"/><color rgb="FF0F172A"/><name val="Segoe UI"/></font>
    <font><b/><sz val="14"/><color rgb="FFFFFFFF"/><name val="Segoe UI"/></font>
    <font><sz val="9.5"/><color rgb="FF475569"/><name val="Segoe UI"/></font>
    <font><b/><sz val="10"/><color rgb="FFFFFFFF"/><name val="Segoe UI"/></font>
    <font><b/><sz val="10"/><color rgb="FF{hex_clean}"/><name val="Segoe UI"/></font>
  </fonts>
  <fills count="5">
    <fill><patternFill patternType="none"/></fill>
    <fill><patternFill patternType="gray125"/></fill>
    <fill><patternFill patternType="solid"><fgColor rgb="{argb_prim}"/></patternFill></fill>
    <fill><patternFill patternType="solid"><fgColor rgb="FF1E3A8A"/></patternFill></fill>
    <fill><patternFill patternType="solid"><fgColor rgb="FFEFF6FF"/></patternFill></fill>
  </fills>
  <borders count="2">
    <border><left/><right/><top/><bottom/><diagonal/></border>
    <border>
      <left style="thin"><color rgb="FFE2E8F0"/></left>
      <right style="thin"><color rgb="FFE2E8F0"/></right>
      <top style="thin"><color rgb="FFE2E8F0"/></top>
      <bottom style="thin"><color rgb="FFCBD5E1"/></bottom>
      <diagonal/>
    </border>
  </borders>
  <cellStyleXfs count="1">
    <xf numFmtId="0" fontId="0" fillId="0" borderId="0"/>
  </cellStyleXfs>
  <cellXfs count="8">
    <!-- 0: Texto normal con borde suave -->
    <xf numFmtId="0" fontId="0" fillId="0" borderId="1" applyFont="1" applyBorder="1" applyAlignment="1">
      <alignment vertical="center" wrapText="1"/>
    </xf>
    <!-- 1: Banner título principal -->
    <xf numFmtId="0" fontId="1" fillId="2" borderId="0" applyFont="1" applyFill="1" applyAlignment="1">
      <alignment vertical="center"/>
    </xf>
    <!-- 2: Subtítulo gris -->
    <xf numFmtId="0" fontId="2" fillId="0" borderId="0" applyFont="1" applyAlignment="1">
      <alignment vertical="center"/>
    </xf>
    <!-- 3: Encabezado de tabla azul corporativo -->
    <xf numFmtId="0" fontId="3" fillId="3" borderId="1" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1">
      <alignment horizontal="center" vertical="center" wrapText="1"/>
    </xf>
    <!-- 4: Número decimal / entero alineado a la derecha -->
    <xf numFmtId="164" fontId="0" fillId="0" borderId="1" applyNumberFormat="1" applyFont="1" applyBorder="1" applyAlignment="1">
      <alignment horizontal="right" vertical="center"/>
    </xf>
    <!-- 5: Fila totales (texto) -->
    <xf numFmtId="0" fontId="4" fillId="4" borderId="1" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1">
      <alignment vertical="center"/>
    </xf>
    <!-- 6: Fila totales (número) -->
    <xf numFmtId="164" fontId="4" fillId="4" borderId="1" applyNumberFormat="1" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1">
      <alignment horizontal="right" vertical="center"/>
    </xf>
    <!-- 7: Etiqueta destacada KPI -->
    <xf numFmtId="0" fontId="4" fillId="4" borderId="1" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1">
      <alignment vertical="center"/>
    </xf>
  </cellXfs>
  <cellStyles count="1">
    <cellStyle name="Normal" xfId="0" builtinId="0"/>
  </cellStyles>
</styleSheet>
"""


def _serializar_hoja_xml(hoja: HojaXLSX) -> str:
    max_cols = max((len(f) for f in hoja.filas), default=1)
    anchos = list(hoja.anchos or [])
    if len(anchos) < max_cols:
        for col_idx in range(len(anchos), max_cols):
            max_len = 12
            for fila in hoja.filas:
                if col_idx < len(fila) and fila[col_idx].valor is not None and not fila[col_idx].es_formula:
                    txt = str(fila[col_idx].valor)
                    linea_mas_larga = max((len(ln) for ln in txt.splitlines()), default=0)
                    max_len = max(max_len, min(52, linea_mas_larga + 4))
            anchos.append(float(max_len))

    partes: list[str] = [
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>',
        '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">',
    ]

    if hoja.inmovilizar_fila and hoja.inmovilizar_fila > 0:
        top_left = f"A{hoja.inmovilizar_fila + 1}"
        partes.append(
            f'<sheetViews><sheetView workbookViewId="0">'
            f'<pane ySplit="{hoja.inmovilizar_fila}" topLeftCell="{top_left}" activePane="bottomLeft" state="frozen"/>'
            f"</sheetView></sheetViews>"
        )

    partes.append("<cols>")
    for i, w in enumerate(anchos, start=1):
        partes.append(f'<col min="{i}" max="{i}" width="{w:.1f}" customWidth="1"/>')
    partes.append("</cols>")

    partes.append("<sheetData>")
    for r_idx, fila in enumerate(hoja.filas, start=1):
        alto_attr = ' ht="26" customHeight="1"' if r_idx == 1 else (
            ' ht="22" customHeight="1"' if hoja.fila_autofiltro == r_idx else ""
        )
        partes.append(f'<row r="{r_idx}"{alto_attr}>')
        for c_idx, celda in enumerate(fila, start=1):
            ref = f"{_letra_col(c_idx)}{r_idx}"
            s = celda.estilo
            val = celda.valor
            if val is None or val == "":
                partes.append(f'<c r="{ref}" s="{s}"/>')
            elif celda.es_formula:
                partes.append(f'<c r="{ref}" s="{s}"><f>{_limpiar_xml(str(val))}</f></c>')
            elif isinstance(val, (int, float)) and not isinstance(val, bool):
                partes.append(f'<c r="{ref}" s="{s}"><v>{val}</v></c>')
            else:
                partes.append(
                    f'<c r="{ref}" s="{s}" t="inlineStr"><is><t xml:space="preserve">{_limpiar_xml(str(val))}</t></is></c>'
                )
        partes.append("</row>")
    partes.append("</sheetData>")

    if hoja.fila_autofiltro and len(hoja.filas) >= hoja.fila_autofiltro:
        ultima_col = _letra_col(max_cols)
        ultima_fila = max(hoja.fila_autofiltro, len(hoja.filas) - 1)
        partes.append(
            f'<autoFilter ref="A{hoja.fila_autofiltro}:{ultima_col}{ultima_fila}"/>'
        )

    partes.append("</worksheet>")
    return "".join(partes)


def escribir_libro_xlsx(
    ruta_destino: Path | str,
    hojas: list[HojaXLSX],
    *,
    color_primario: str = "#003D95",
) -> Path:
    """Empaqueta una lista de ``HojaXLSX`` en un archivo ``.xlsx`` válido."""
    ruta = Path(ruta_destino)
    ruta.parent.mkdir(parents=True, exist_ok=True)
    if ruta.exists():
        try:
            with ruta.open("r+b"):
                pass
        except PermissionError:
            sello = datetime.now().strftime("%Y%m%d_%H%M%S")
            ruta = ruta.with_name(f"{ruta.stem}_{sello}.xlsx")

    content_types = [
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>',
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">',
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>',
        '<Default Extension="xml" ContentType="application/xml"/>',
        '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>',
        '<Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>',
    ]
    for i in range(1, len(hojas) + 1):
        content_types.append(
            f'<Override PartName="/xl/worksheets/sheet{i}.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
        )
    content_types.append("</Types>")

    rels_raiz = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/>
</Relationships>"""

    wb_sheets: list[str] = []
    wb_rels: list[str] = [
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>',
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">',
    ]
    for i, h in enumerate(hojas, start=1):
        nom_seguro = _limpiar_xml(h.nombre[:31] or f"Hoja{i}")
        wb_sheets.append(f'<sheet name="{nom_seguro}" sheetId="{i}" r:id="rId{i}"/>')
        wb_rels.append(
            f'<Relationship Id="rId{i}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet{i}.xml"/>'
        )
    wb_rels.append(
        f'<Relationship Id="rId{len(hojas) + 1}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>'
    )
    wb_rels.append("</Relationships>")

    workbook_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
        f"<sheets>{''.join(wb_sheets)}</sheets>"
        "</workbook>"
    )

    with zipfile.ZipFile(ruta, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", "".join(content_types))
        zf.writestr("_rels/.rels", rels_raiz)
        zf.writestr("xl/workbook.xml", workbook_xml)
        zf.writestr("xl/_rels/workbook.xml.rels", "".join(wb_rels))
        zf.writestr("xl/styles.xml", _construir_styles_xml(color_primario))
        for i, h in enumerate(hojas, start=1):
            zf.writestr(f"xl/worksheets/sheet{i}.xml", _serializar_hoja_xml(h))

    return ruta


class ServicioReportesExcel:
    """Genera reportes ejecutivos ``.xlsx`` con KPIs, actividades, pausas, proyectos y recordatorios."""

    def __init__(self, sesion: Session) -> None:
        self.s = sesion
        self.srv_act = ServicioActividades(sesion)
        self.srv_hist = ServicioHistorial(sesion)
        self.srv_prod = ServicioProductividad(sesion)
        self.srv_macro = ServicioMacroTareas(sesion)

    def generar_excel_rango(
        self,
        fecha_desde: date,
        fecha_hasta: date,
        *,
        filtros: FiltrosHistorial | None = None,
        etiqueta_reporte: str = "Ejecutivo",
        ruta_destino: Path | str | None = None,
    ) -> Path:
        if fecha_hasta < fecha_desde:
            fecha_desde, fecha_hasta = fecha_hasta, fecha_desde

        cfg = RepoConfiguracion(self.s)
        usr = self.s.scalars(select(Usuario).limit(1)).first()
        nombre_usr = ((usr.nombre or "").strip() if usr else "") or "Colaborador"
        empresa = cfg.obtener("empresa.nombre", "Gente Util") or "Gente Util"
        cargo = (cfg.obtener("usuario.cargo", "") or "").strip() or "Sin especificar"
        area = (cfg.obtener("usuario.area", "") or "").strip() or "Sin especificar"
        color_primario = cfg.obtener("empresa.color_primario", "#003D95") or "#003D95"
        emitido = ahora().strftime("%d/%m/%Y %H:%M")

        filtros_ef = filtros or FiltrosHistorial(
            fecha_desde=fecha_desde,
            fecha_hasta=fecha_hasta,
        )

        jornadas = list(
            self.s.scalars(
                select(Jornada)
                .where(Jornada.fecha >= fecha_desde, Jornada.fecha <= fecha_hasta)
                .order_by(Jornada.fecha.asc())
            )
        )
        actividades = list(reversed(self.srv_hist.buscar_actividades(filtros_ef)))

        # ------------------------------------------------------------------
        # Hoja 1: Resumen Ejecutivo
        # ------------------------------------------------------------------
        filas_res: list[list[CeldaXLSX]] = [
            [
                CeldaXLSX(f"{empresa} — Reporte {etiqueta_reporte} de Control de Tiempos", 1),
                CeldaXLSX("", 1),
                CeldaXLSX("", 1),
                CeldaXLSX("", 1),
                CeldaXLSX("", 1),
                CeldaXLSX("", 1),
            ],
            [
                CeldaXLSX(
                    f"Colaborador: {nombre_usr}  |  Cargo: {cargo}  |  Área: {area}  |  Período: {fecha_desde:%d/%m/%Y} al {fecha_hasta:%d/%m/%Y}  |  Emitido: {emitido}",
                    2,
                )
            ],
            [],
            [
                CeldaXLSX("Fecha", 3),
                CeldaXLSX("Estado Jornada", 3),
                CeldaXLSX("Horario Programado (min)", 3),
                CeldaXLSX("Tiempo Efectivo (min)", 3),
                CeldaXLSX("Fuera de Horario (min)", 3),
                CeldaXLSX("Productividad (%)", 3),
            ],
        ]

        fila_ini_jor = 5
        for j in jornadas:
            rp = self.srv_prod.calcular_jornada(j)
            prod_val: float | str = (
                round(rp.productividad_pct, 1)
                if rp.productividad_pct is not None
                else "Día no laboral"
            )
            est_prod = 4 if isinstance(prod_val, (int, float)) else 0
            filas_res.append(
                [
                    CeldaXLSX(j.fecha.strftime("%d/%m/%Y"), 0),
                    CeldaXLSX(j.estado.capitalize(), 0),
                    CeldaXLSX(round(rp.duracion_jornada_seg / 60.0, 1), 4),
                    CeldaXLSX(round(rp.tiempo_efectivo_seg / 60.0, 1), 4),
                    CeldaXLSX(round(rp.tiempo_fuera_horario_seg / 60.0, 1), 4),
                    CeldaXLSX(prod_val, est_prod),
                ]
            )

        if jornadas:
            fila_fin_jor = fila_ini_jor + len(jornadas) - 1
            filas_res.append(
                [
                    CeldaXLSX(f"Totales / Promedio ({len(jornadas)} jornadas)", 5),
                    CeldaXLSX("", 5),
                    CeldaXLSX(f"SUM(C{fila_ini_jor}:C{fila_fin_jor})", 6, es_formula=True),
                    CeldaXLSX(f"SUM(D{fila_ini_jor}:D{fila_fin_jor})", 6, es_formula=True),
                    CeldaXLSX(f"SUM(E{fila_ini_jor}:E{fila_fin_jor})", 6, es_formula=True),
                    CeldaXLSX(f"IFERROR(AVERAGE(F{fila_ini_jor}:F{fila_fin_jor}),0)", 6, es_formula=True),
                ]
            )
        else:
            filas_res.append([CeldaXLSX("Sin jornadas registradas en el período seleccionado.", 0)])

        hoja_resumen = HojaXLSX(
            nombre="Resumen Ejecutivo",
            filas=filas_res,
            anchos=[18.0, 18.0, 24.0, 22.0, 22.0, 20.0],
            fila_autofiltro=4 if jornadas else None,
            inmovilizar_fila=4,
        )

        # ------------------------------------------------------------------
        # Hoja 2: Actividades y Sesiones
        # ------------------------------------------------------------------
        filas_act: list[list[CeldaXLSX]] = [
            [
                CeldaXLSX(f"Detalle de Actividades ({fecha_desde:%d/%m/%Y} al {fecha_hasta:%d/%m/%Y})", 1),
                CeldaXLSX("", 1),
                CeldaXLSX("", 1),
                CeldaXLSX("", 1),
                CeldaXLSX("", 1),
                CeldaXLSX("", 1),
                CeldaXLSX("", 1),
                CeldaXLSX("", 1),
                CeldaXLSX("", 1),
                CeldaXLSX("", 1),
            ],
            [CeldaXLSX(f"Total registros encontrados: {len(actividades)}", 2)],
            [],
            [
                CeldaXLSX("Fecha", 3),
                CeldaXLSX("Actividad", 3),
                CeldaXLSX("Categoría", 3),
                CeldaXLSX("Tipo", 3),
                CeldaXLSX("Solicitante", 3),
                CeldaXLSX("Prioridad", 3),
                CeldaXLSX("Estado", 3),
                CeldaXLSX("Estimado (min)", 3),
                CeldaXLSX("Trabajado (min)", 3),
                CeldaXLSX("Duración Legible", 3),
            ],
        ]

        mapa_tipo = {e.value: e.etiqueta() for e in TipoActividad}
        mapa_prio = {e.value: e.etiqueta() for e in Prioridad}
        mapa_est = {e.value: e.etiqueta() for e in EstadoActividad}

        fila_ini_act = 5
        for act in actividades:
            desg = self.srv_act.desglose_tiempos(act)
            seg_propios = desg.segundos_original if not act.es_revision else desg.segundos_total
            min_trab = round(seg_propios / 60.0, 1)
            est_min = float(act.tiempo_estimado_min) if act.tiempo_estimado_min is not None else 0.0
            filas_act.append(
                [
                    CeldaXLSX(act.jornada.fecha.strftime("%d/%m/%Y") if act.jornada else "", 0),
                    CeldaXLSX(act.nombre, 0),
                    CeldaXLSX(act.categoria.nombre if act.categoria else "Sin categoría", 0),
                    CeldaXLSX(mapa_tipo.get(act.tipo, act.tipo), 0),
                    CeldaXLSX(act.solicitante.nombre if act.solicitante else "Iniciativa propia", 0),
                    CeldaXLSX(mapa_prio.get(act.prioridad, act.prioridad), 0),
                    CeldaXLSX(mapa_est.get(act.estado, act.estado), 0),
                    CeldaXLSX(est_min, 4),
                    CeldaXLSX(min_trab, 4),
                    CeldaXLSX(formatear_duracion_corta(seg_propios), 0),
                ]
            )

        if actividades:
            fila_fin_act = fila_ini_act + len(actividades) - 1
            filas_act.append(
                [
                    CeldaXLSX("TOTALES", 5),
                    CeldaXLSX(f"{len(actividades)} actividades", 5),
                    CeldaXLSX("", 5),
                    CeldaXLSX("", 5),
                    CeldaXLSX("", 5),
                    CeldaXLSX("", 5),
                    CeldaXLSX("", 5),
                    CeldaXLSX(f"SUM(H{fila_ini_act}:H{fila_fin_act})", 6, es_formula=True),
                    CeldaXLSX(f"SUM(I{fila_ini_act}:I{fila_fin_act})", 6, es_formula=True),
                    CeldaXLSX("", 5),
                ]
            )
        else:
            filas_act.append([CeldaXLSX("Sin actividades registradas en el rango seleccionado.", 0)])

        hoja_actividades = HojaXLSX(
            nombre="Actividades",
            filas=filas_act,
            anchos=[13.0, 36.0, 18.0, 15.0, 20.0, 13.0, 15.0, 16.0, 16.0, 16.0],
            fila_autofiltro=4 if actividades else None,
            inmovilizar_fila=4,
        )

        # ------------------------------------------------------------------
        # Hoja 3: Pausas e Interrupciones
        # ------------------------------------------------------------------
        pausas = list(
            self.s.scalars(
                select(Pausa)
                .join(Jornada, Pausa.jornada_id == Jornada.id)
                .where(Jornada.fecha >= fecha_desde, Jornada.fecha <= fecha_hasta)
                .order_by(Pausa.inicio.asc())
            )
        )
        mapa_pausa = {e.value: e.etiqueta() for e in TipoPausa}
        filas_pau: list[list[CeldaXLSX]] = [
            [
                CeldaXLSX(f"Pausas e Interrupciones ({fecha_desde:%d/%m/%Y} al {fecha_hasta:%d/%m/%Y})", 1),
                CeldaXLSX("", 1),
                CeldaXLSX("", 1),
                CeldaXLSX("", 1),
                CeldaXLSX("", 1),
                CeldaXLSX("", 1),
            ],
            [CeldaXLSX(f"Total pausas registradas: {len(pausas)}", 2)],
            [],
            [
                CeldaXLSX("Fecha", 3),
                CeldaXLSX("Inicio", 3),
                CeldaXLSX("Fin", 3),
                CeldaXLSX("Tipo de Pausa", 3),
                CeldaXLSX("Duración (min)", 3),
                CeldaXLSX("Actividad / Motivo", 3),
            ],
        ]
        fila_ini_pau = 5
        for p in pausas:
            fin_ef = p.fin or p.inicio
            dur_min = round(max(0.0, (fin_ef - p.inicio).total_seconds()) / 60.0, 1)
            act_nom = p.actividad.nombre if p.actividad else "Jornada general"
            motivo_txt = f"{act_nom} — {p.motivo}" if p.motivo else act_nom
            filas_pau.append(
                [
                    CeldaXLSX(p.inicio.strftime("%d/%m/%Y"), 0),
                    CeldaXLSX(p.inicio.strftime("%H:%M"), 0),
                    CeldaXLSX(p.fin.strftime("%H:%M") if p.fin else "En curso", 0),
                    CeldaXLSX(mapa_pausa.get(p.tipo, p.tipo), 0),
                    CeldaXLSX(dur_min, 4),
                    CeldaXLSX(motivo_txt, 0),
                ]
            )
        if pausas:
            fila_fin_pau = fila_ini_pau + len(pausas) - 1
            filas_pau.append(
                [
                    CeldaXLSX("TOTAL PAUSAS", 5),
                    CeldaXLSX("", 5),
                    CeldaXLSX("", 5),
                    CeldaXLSX(f"{len(pausas)} registros", 5),
                    CeldaXLSX(f"SUM(E{fila_ini_pau}:E{fila_fin_pau})", 6, es_formula=True),
                    CeldaXLSX("", 5),
                ]
            )
        else:
            filas_pau.append([CeldaXLSX("No se registraron pausas en este período.", 0)])

        hoja_pausas = HojaXLSX(
            nombre="Pausas",
            filas=filas_pau,
            anchos=[13.0, 10.0, 10.0, 20.0, 16.0, 42.0],
            fila_autofiltro=4 if pausas else None,
            inmovilizar_fila=4,
        )

        # ------------------------------------------------------------------
        # Hoja 4: Proyectos (Macro-tareas) y Recordatorios Programados
        # ------------------------------------------------------------------
        macros = list(self.s.scalars(select(MacroTarea).order_by(MacroTarea.fecha_inicio.desc())))
        recordatorios = list(
            self.s.scalars(
                select(RecordatorioProgramado).order_by(
                    RecordatorioProgramado.completado.asc(),
                    RecordatorioProgramado.fecha_hora.asc(),
                )
            )
        )
        filas_pr: list[list[CeldaXLSX]] = [
            [
                CeldaXLSX("Proyectos (Macro-tareas) y Recordatorios Programados", 1),
                CeldaXLSX("", 1),
                CeldaXLSX("", 1),
                CeldaXLSX("", 1),
                CeldaXLSX("", 1),
                CeldaXLSX("", 1),
            ],
            [CeldaXLSX(f"Macro-tareas: {len(macros)}  |  Recordatorios: {len(recordatorios)}", 2)],
            [],
            [
                CeldaXLSX("Módulo", 3),
                CeldaXLSX("Título", 3),
                CeldaXLSX("Prioridad / Frecuencia", 3),
                CeldaXLSX("Estado", 3),
                CeldaXLSX("Fecha Clave", 3),
                CeldaXLSX("Tiempo Invertido (min) / Detalle", 3),
            ],
        ]
        for m in macros:
            metrica = self.srv_macro.calcular_metricas(m)
            filas_pr.append(
                [
                    CeldaXLSX("Proyecto / Macro-tarea", 7),
                    CeldaXLSX(m.titulo, 0),
                    CeldaXLSX(mapa_prio.get(m.prioridad, m.prioridad), 0),
                    CeldaXLSX(m.estado.replace("_", " ").capitalize(), 0),
                    CeldaXLSX(
                        f"{m.fecha_inicio:%d/%m/%Y}"
                        + (f" → {m.fecha_fin:%d/%m/%Y}" if m.fecha_fin else ""),
                        0,
                    ),
                    CeldaXLSX(round(metrica.esfuerzo_total_min, 1), 4),
                ]
            )
        for r in recordatorios:
            freq = etiqueta_recurrencia(r.recurrencia, r.dias_semana)
            filas_pr.append(
                [
                    CeldaXLSX("Recordatorio", 0),
                    CeldaXLSX(r.titulo, 0),
                    CeldaXLSX(f"Prioridad {etiqueta_prioridad(r.prioridad)} · {freq}", 0),
                    CeldaXLSX("Completado" if r.completado else "Pendiente", 0),
                    CeldaXLSX(r.fecha_hora.strftime("%d/%m/%Y %H:%M"), 0),
                    CeldaXLSX(r.descripcion or "—", 0),
                ]
            )
        if not macros and not recordatorios:
            filas_pr.append([CeldaXLSX("Sin proyectos ni recordatorios registrados.", 0)])

        hoja_proyectos = HojaXLSX(
            nombre="Proyectos y Recordatorios",
            filas=filas_pr,
            anchos=[22.0, 34.0, 28.0, 16.0, 22.0, 32.0],
            fila_autofiltro=4 if (macros or recordatorios) else None,
            inmovilizar_fila=4,
        )

        if ruta_destino is not None:
            destino = Path(ruta_destino)
        elif fecha_desde == fecha_hasta:
            destino = rutas.carpeta_reportes() / f"Reporte_Excel_{fecha_desde:%Y-%m-%d}.xlsx"
        else:
            destino = (
                rutas.carpeta_reportes()
                / f"Reporte_Excel_{fecha_desde:%Y-%m-%d}_a_{fecha_hasta:%Y-%m-%d}.xlsx"
            )

        return escribir_libro_xlsx(
            destino,
            [hoja_resumen, hoja_actividades, hoja_pausas, hoja_proyectos],
            color_primario=color_primario,
        )
