# Changelog

## [1.4.0 Release Oficial Unificado] — 2026-12-31 — Auto-Actualizador, Recordatorios Recurrentes, Exportación Excel (.xlsx), Detector de Inactividad, Pomodoro y Puente JSON Universal (PC x64 + Android 5.0–15)

### Agregado
- **Auto-Actualizador en 1 Clic desde GitHub Releases (`src/services/actualizador.py`, `VentanaPrincipal` y Android `js/app.js`)**:
  - Consulta asíncrona contra `Nano5402/APP-CONTROL-DE-TIEMPOS/releases/latest` (100 % tolerante a operación offline), aviso discreto de nueva versión disponible, descarga con barra de progreso y verificación criptográfica `SHA-256` antes de lanzar el instalador.
- **Recordatorios Recurrentes e Inicio Directo de Cronómetro (Migración Alembic `0006` + Android)**:
  - Frecuencias `ninguna`, `diaria`, `laborales` (Lun–Vie), `semanal` (selector de días Lun–Dom) y `mensual` (con ajuste automático de fin de mes).
  - Al completar un recordatorio recurrente (desde la tarjeta, el diálogo emergente o la acción rápida de la notificación en Android), avanza automáticamente a la siguiente ocurrencia futura y rearma su alarma.
  - Botón **"Cronómetro"** tanto en las tarjetas como en la alerta emergente para convertir el recordatorio en actividad del día y arrancar el cronómetro al instante.
- **Exportación Ejecutiva Nativa a Excel (`.xlsx` OpenXML) sin Dependencias Externas (`src/reports/generador_xlsx.py` y `js/xlsx.js`)**:
  - Generación de libros `.xlsx` compatibles con Microsoft Excel, Google Sheets y LibreOffice en PC y Android, con estilos corporativos Gente Útil, autofiltros, paneles inmovilizados y fórmulas `SUM`/`AVERAGE` reales.
- **Detector de Inactividad en Windows + Bloques de Enfoque Pomodoro con Utilín (`src/services/detector_inactividad.py`)**:
  - Detección nativa con `GetLastInputInfo` (`user32.dll`) cuando el cronómetro queda corriendo durante una ausencia prolongada; al regresar al equipo ofrece descontar el tiempo ausente registrándolo como Pausa.
  - Bloques de enfoque Pomodoro (`25/5 min` y `50/10 min`) en PC (con celebraciones y avisos de **Utilín**) y en Android.
- **Puente de Intercambio JSON Universal (`src/services/intercambio_json.py` y `AlmacenLocal.importarJSON`)**:
  - Exportación y fusión inteligente sin duplicar actividades, sesiones, categorías, proyectos ni recordatorios entre el PC y el teléfono Android sin requerir conexión a la misma red Wi-Fi.
- **Empaquetado Descargable Único**:
  - Instalador único sin UAC para Windows x64 (`Control_de_Tiempos_Gente_Util_PC_x64_Setup.exe`) y APK Universal (`Control_de_Tiempos_Gente_Util_Android_Universal.apk`) compatible desde **Android 5.0 Lollipop (API 21)** hasta **Android 15** (bundle ES5 + triple firma `v1 + v2 + v3`).

## [1.6.0] — 2026-12-14 — Integración de Módulo de Recordatorios Programados con Diseño Glassmorphism

### Agregado
- **Pantalla Integrada de Recordatorios Programados (`src/ui/pantallas/pantalla_recordatorios.py`)**:
  - Nueva vista accesible desde la sección **OPERACIÓN DIARIA** de la barra lateral (`Recordatorios`) y desde el menú contextual de la bandeja del sistema.
  - Conserva el 100% de las funciones de `app_recordatorios` (título, descripción opcional, fecha/hora con calendario desplegable, prioridades **Alta**, **Media** y **Baja**, edición con rearme automático de notificación, completado y eliminación) rediseñadas con estética **Glassmorphism** adaptable a los 4 temas visuales (`gente_util`, `claro`, `oscuro`, `pizarra`).
  - Indicadores KPI en tiempo real (**Pendientes**, **Para hoy**, **Prioridad Alta**, **Completados**), chips de programación rápida (`+15 min`, `+1 hora`, `+3 horas`, `Mañana 08:00`), buscador instantáneo y filtros por estado y prioridad.
  - Tarjetas ejecutivas con barra lateral semántica según prioridad, badges de estado (`Hoy`, `Atrasado`, `Notificado`, `Completado`) y botones directos de acción.
- **Notificaciones Nativas por Prioridad, Sonidos y Diálogo Rápido (`src/ui/notificador_recordatorios.py`)**:
  - Supervisión continua en segundo plano integrada en `CoordinadorRecordatoriosUI` (`src/ui/bandeja.py`).
  - Generación vectorial automática de iconos circulares PNG por prioridad (Rojo = Alta, Ámbar = Media, Verde = Baja) sin requerir dependencias externas.
  - Notificaciones Toast nativas en Windows (`winotify` si está disponible, con respaldo automático a `plyer`, bandeja del sistema y audio `QtMultimedia` diferenciado por prioridad), detección automática de recordatorios **ATRASADOS** (> 5 minutos), reacción animada de Utilín y ventana emergente con acciones rápidas (**Marcar completado**, **Posponer 10 min** y **Entendido**).
- **Persistencia SQLite, Migración Alembic `0005` e Importación Automática (`src/services/recordatorios_programados.py`)**:
  - Nueva tabla `recordatorios_programados` con migración Alembic `20261214_0005_recordatorios_programados.py`.
  - Importación automática y sin duplicados al primer arranque desde `Desktop/app_recordatorios/recordatorios.db`, además de botón manual **Importar .db** en la interfaz.

## [1.5.2] — 2026-11-28 — Restauración Auténtica de Ojos y Rostro 2.5D y Corrección de Saludo

### Corregido
- **Preservación Integral de los Ojos Originales de Utilín en 2.5D**:
  - Se eliminó el reemplazo artificial del sprite de ojos por trazos o parches sintéticos en la ilustración 2.5D. En todo momento (reposo, físicas de levitación, squash & stretch e interacción), Utilín conserva su rostro auténtico, nítido y original de `src/assets/mascota_codex.png` con sus expresivos ojos azules brillantes, pupilas profundas y destellos de luz.
  - Se restauró el archivo `src/assets/mascota_blink.png` a su versión original sin modificaciones sintéticas ni trazos dibujados artificialmente.
- **Corrección de Saludo en Modo 2.5D**:
  - Se corrigió el error en la animación de saludo (`SALUDAR`) en 2.5D, que alternaba erróneamente un sprite de ojos cerrados a 7.2 Hz produciendo un parpadeo acelerado y antinatural. Ahora Utilín ejecuta su saludo agitando fluidamente el brazo con `self._pix_wave` (`src/assets/mascota_wave.png`) manteniendo su rostro original y natural.

## [1.5.1] — 2026-11-27 — Corrección Anatómica de Rascado 3D y Caminata 2.5D Sin Efecto Espejo Facial

### Corregido
- **Corrección de la Caminata 2.5D hacia la Izquierda (Sin Inversión en Rostro)**:
  - Se solucionó el error en el modo Ilustración 2.5D donde caminar a la izquierda (`_direccion_caminar == -1`) aplicaba una transformación global en espejo (`t.scale(-1.0, 1.0)`), invirtiendo horizontalmente el logo asimétrico de "G" y la posición relativa de los ojos de Utilín.
  - Se generaron sprites dedicados de paso izquierdo (`src/assets/mascota_walk1_l.png` y `src/assets/mascota_walk2_l.png`) que mantienen la orientación frontal auténtica e inalterada de la cabeza, el rostro y el isotipo "G", invirtiendo exclusivamente el avance de las extremidades inferiores y el torso con empalme anatómico perfecto.
  - Se eliminó la inversión de coordenadas en el lienzo para que la ilustración 2.5D mantenga su fisonomía oficial en todas las direcciones.

- **Rediseño Anatómico y Fotorrealista de la Pose de Rascarse en 3D (`utilin_3d_rascar.png`)**:
  - Se rediseñó por completo la pose de rascado del modelo 3D real de Utilín: el brazo derecho ahora flexiona de forma natural a nivel del codo (~65°), con articulación esférica de felpa continua y la mano curvada posándose tiernamente sobre el bisel superior de la sien.
  - Se eliminaron las desconexiones angulares y artefactos de corte rígido previos.
  - Textura 100% fotorrealista de felpa de microfibra azul con especularidad idéntica al modelo 3D escaneado, acompañada de una inclinación sutil y curiosa de la cabeza y un balanceo rítmico suave (`math.sin(t * 10.0) * 2.8°`) al activarse desde el menú o durante comportamientos autónomos.

## [1.5.0] — 2026-11-26 — Modo 3D Real 360° Articulado, Preservación Intacta del Modelo 2.5D y Limpieza de IA

### Agregado
- **Animaciones Articuladas Realistas Exclusivas para el Modelo 3D**:
  - **Pose de Reposo Neutral 3D con Brazos Abajo (`utilin_3d_reposo.png`)**: El modelo 3D real de Utilín ahora descansa de pie con **ambos brazos abajo** de forma relajada y simétrica en textura de felpa 3D real, eliminando el brazo permanentemente levantado durante reposo (`RESPIRAR`), miradas al frente y caminata.
  - **Guiño y Siesta en 3D (`utilin_3d_blink.png`)**: Ojos cerrados plácidos con sonrisa alegre en textura 3D para siesta, caricias y parpadeos biológicos.
  - **Saludo Realista Moviendo la Mano en 3D (`utilin_3d_wave.png`)**: Al saludar en 3D, Utilín mantiene su pose orientada al usuario y oscila armónicamente de forma fluida (`math.sin(t * 8.0) * 4.0°`), eliminando el giro forzado de 360° anterior para un saludo tierno y orgánico.
  - **Rascarse la Cabeza en 3D (`utilin_3d_rascar.png`)**: Postura articulada 3D donde Utilín lleva su patita a la sien con balanceo rítmico (`math.sin(t * 12.0) * 3.0°`), inclinación curiosa de cabeza y destellos brillantes (`✨`).
  - **Preservación Total del Modelo 2.5D**: La ilustración 2.5D original (`mascota_codex.png`, `mascota_blink.png`, `mascota_walk1.png`, `mascota_walk2.png`) permanece 100% pura, intacta y sin ninguna modificación sintética, tal como fue concebida.
- **Recuperación del Modelo 3D Original (`utilin_real.glb`)**:
  - Extracción directa desde la caché binaria local tras sesión en Tripo3D.
  - Modelo tridimensional completo con 2.429.955 vértices, 4.778.094 triángulos y texturas PBR completas.
  - Exportado en `src/assets/utilin_real.glb` y fotogramas 360° en `src/assets/turntable/`.
- **Motor 3D Turntable 360° Interactivo**:
  - Giro libre en 360° con la rueda del ratón (`wheelEvent`) y rotación continua ligada a la mirada hacia el cursor (`yaw_deg`).
- **Conmutación Inmediata 3D / 2.5D**:
  - Clic derecho en la mascota: `Activar Modo 3D Real (360°)` / `Cambiar a Ilustración 2.5D`.

### Modificado / Limpieza
- **Eliminación Completa de Componentes de IA en la Interfaz**:
  - Desconexión del servicio de Ollama local (`ServicioUtilinIA`) en `VentanaPrincipal` y `MascotaWidget`.
  - Ocultamiento de la barra de chat y botones de consulta IA en `GloboTextoWidget`. El globo de texto queda enfocado exclusivamente en su propósito central: cronómetro en vivo, título de la actividad, botones directos de acción (Abrir app, Pausar, Finalizar) y consejos amigables sin conexión.
  - Eliminación de la opción "Hablar con Utilín IA" del menú contextual de la mascota, reemplazada por interacciones táctiles vivas.
  - Mantenimiento retrocompatible de firmas y métodos para asegurar que el 100% de la suite de pruebas automatizadas siga pasando.

## [1.4.0] — 2026-11-26 — Macro-tareas y Proyectos de Largo Plazo (Lead Time vs. Effort Time)

### Agregado
- **Migración de base de datos `0004`**:
  - Nueva tabla `macro_tareas` para registrar iniciativas de semanas o meses de duración.
  - Relación `actividades.macro_tarea_id` para enlazar sesiones de trabajo del cronómetro diario con proyectos de largo plazo.
- **Servicio `ServicioMacroTareas` (`services/macrotareas.py`)**:
  - Motor de conversión de unidades laborales estándar: semanas (40h), días laborales (8h) y horas.
  - Cálculo automático de **Lead Time** (días calendario transcurridos desde el encargo).
  - Cálculo de **Effort Time** (horas de dedicación efectiva real acumuladas de forma manual o mediante el cronómetro).
  - Indicador de **Eficiencia de Flujo** (`%` de tiempo laboral invertido vs. tiempo transcurrido).
  - Estimación de días de espera y pausas externas del proyecto.
  - Botón de acción `vincular_actividad_a_hoy` para agregar bloques de trabajo directo al plan diario.
- **Interfaz en `PantallaPlaneacion` (`ui/pantallas/pantalla_planeacion.py` y `ui/pantallas/componente_macrotareas.py`)**:
  - Barra superior de navegación por pestañas segmentadas: `[ 📅 Tablero Semanal ]` y `[ 🚀 Proyectos & Macro-tareas ]`.
  - Tarjetas ejecutivas con barra de flujo visual bicolor (verde para trabajo activo, gris para tiempo en espera).
  - Diálogo modal para alta y edición de macro-tareas con selector de fechas, conversión en tiempo real de unidades y notas de justificación de esperas.
  - Panel superior con KPIs consolidados en tiempo real: conteo de proyectos, esfuerzo acumulado en horas y eficiencia promedio.
- Pruebas unitarias completas en `tests/test_macrotareas.py` y ampliación de `tests/test_planeacion.py` (134 pruebas pasando al 100%).

## [1.3.0] — 2026-11-26 — Motor Volumétrico 3.5D de Utilín y Optimización de Rendimiento

### Agregado
- **Perspectiva y Profundidad 3.5D en tiempo real (60 FPS)**:
  - Seguimiento del cursor del ratón en dos ejes con sesgado de profundidad (`Yaw depth shear`) y compresión vertical (`Pitch foreshortening`).
  - Iluminación volumétrica con resplandor especular dinámico en la cúpula de la cabeza y luz de rebote inferior (*ground bounce light*).
  - Sombra de contacto multicapa en el suelo: núcleo nítido de Oclusión Ambiental (AO) + penumbra difusa + onda expansiva de impacto (*ground shockwave ripple ring*).
  - Físicas elásticas orgánicas (*Squash & Stretch* amortiguado estilo Disney/Pixar) con micro-vibración de ronroneo y ojitos cerrados al acariciarlo con el ratón.
- **Optimización para equipos de 8 GB de RAM**:
  - Carga diferida (*lazy loading*) de sprites, iconos y recursos pesados para acelerar el arranque en frío.
  - Huella de memoria mínima: consumo medido de apenas ~65 MB de RAM para la mascota flotante (< 0.8% del sistema) y ~170 MB para la aplicación completa.
  - Menos del 0.5% de uso de CPU y < 15 MB de VRAM en tarjeta de video.

## [1.2.0] — 2026-11-23 — Mascota Virtual Interactiva «UTILÍN» y Asistente IA

### Agregado
- **Widget flotante multimonitor (`ui/mascota_widget.py`)**:
  - Mascota viva de escritorio con ventana transparente (`WA_TranslucentBackground`) y arrastre libre a cualquier monitor.
  - Ciclo de caminata bidireccional con paso activo y volteo horizontal automático al arrastrarlo.
  - Sistema biológico de parpadeo con variación aleatoria y doble guiño natural.
  - Emotes flotantes estilo *VS Code Pets* (corazones, notas musicales, estrellas, destellos y Zzz en siesta).
- **Asistente IA y Modo Copiloto (`services/ia_utilin.py`)**:
  - Integración de lenguaje natural con soporte de Gemini y motor local de respaldo offline por patrones y árbol de decisiones.
  - Navegación inteligente a pantallas de la app, inicio/pausa de tareas por comandos de voz/texto, consulta de productividad y cálculo rápido de horas.
  - Globo de diálogo expandible con reloj en vivo, botones de acción contextuales y scroll adaptativo.

## [1.1.0] — 2026-11-12 — Tablero Colaborativo de Planeación Semanal

### Agregado
- **Migración de base de datos `0003`**:
  - Tabla `items_planeacion` con soporte de responsable, día de la semana, fecha de semana, prioridad y tiempo estimado.
- **Servicio `ServicioPlaneacion` (`services/planeacion.py`)**:
  - Operaciones de alta, edición, alternancia de completado y traslado de tareas directamente a la jornada de hoy (`pasar_a_plan_hoy`).
  - Listado de responsables conocidos y cálculo automático del lunes de cada semana.
- **Pantalla de Planeación Semanal (`ui/pantallas/pantalla_planeacion.py`)**:
  - Tablero Kanban organizado por columnas de lunes a sábado con tarjetas dinámicas con código de color por prioridad y categoría.
  - Navegación entre semanas, buscador en vivo, filtros por responsable y estado.
  - Menú contextual rápido para mover tareas entre días con un solo clic.

## [1.0.0] — 2026-11-09 — Fase 9: empaquetado sin administrador, versión portable, identidad Gente Util y documentación v1.0

### Agregado
- Modo portable automático en `config/rutas.py` mediante el archivo bandera `portable.flag` (almacena BD, logs, copias y PDFs en `./datos`).
- Logo vectorial corporativo `src/assets/logo_gente_util.svg`, cuarto tema visual **Gente Util (Corporativo)** en `ui/temas.py`, y configuración de logo/color primario en `PantallaConfiguracion`.
- Scripts de empaquetado en `build/` sin permisos de administrador (`uac_admin=False` en `build/control_tiempos.spec`, `PrivilegesRequired=lowest` en `build/instalador_usuario.iss`, y generador de `.zip` portable en `build/empaquetar_portable.py`).
- Manual de usuario completo en `docs/manual_usuario.md`.
- 84 pruebas automáticas en total.

## [0.8.0] — 2026-11-09 — Fase 8: pruebas integrales y herramientas de beta

### Agregado
- `ServicioBeta` (`services/beta_herramientas.py`): simulador no destructivo de pesos de la fórmula de productividad (`simular_pesos_formula`) y generador del informe comparativo en Markdown (`exportar_informe_validacion_beta`) para la validación en la beta de equipo con el Ing. Luis Eduardo.
- `tests/test_aceptacion_v1.py`: suite integral de aceptación extremo a extremo que recorre dos jornadas laborales completas y un domingo no laboral verificando todos los criterios de la sección 14 del plan.
- 81 pruebas automáticas en total.

## [0.7.0] — 2026-11-09 — Fase 7: reportes PDF

### Agregado
- `reports/generador_pdf.py` y `ServicioReportesPDF` (`services/reportes_pdf.py`): generación local en PDF A4 (`QPdfWriter` + `QTextDocument`) para los 4 tipos de reporte (8.1 diario de jornada, 8.2 día no laboral sin porcentaje, 8.3 específico de actividad con revisiones y tramos, y 8.4 semanal/mensual con tendencia, categorías, solicitantes y revisiones).
- `PantallaReportes` (`ui/pantallas/pantalla_reportes.py`) e integración del botón "Exportar reporte diario en PDF" en `PantallaCierre` y `ServicioCierreJornada`.
- 80 pruebas automáticas en total.

## [0.6.0] — 2026-11-09 — Fase 6: historial y estadísticas

### Agregado
- `ServicioHistorial` (`services/historial.py`) y `PantallaHistorial` (`ui/pantallas/pantalla_historial.py`): consulta por día, semana, mes y rango libre; filtros por categoría, estado, solicitante y tipo; detalle de tramos, pausas, revisiones y bitácora de ediciones (`ediciones_log`); corrección de registros históricos con motivo obligatorio.
- `ServicioEstadisticas` (`services/estadisticas.py`) y `PantallaEstadisticas` (`ui/pantallas/pantalla_estadisticas.py`): gráfico vectorial de tendencia por día/semana/mes (`GraficoTendenciaWidget`), tiempo por categoría, estimado vs. real, tiempo por solicitante y conteo de revisiones con sus motivos.
- 79 pruebas automáticas en total.

## [0.5.0] — 2026-11-09 — Fase 5: interfaz moderna, temas, mini-widget, atajos, autocompletado y PIN

### Agregado
- `ServicioPIN` (`services/seguridad_pin.py`): PIN opcional con PBKDF2-HMAC-SHA256.
- Sistema de temas QSS (`ui/temas.py`): Claro Neutro, Oscuro Grafito y Azul Pizarra.
- `MiniWidgetCronometro` (`ui/mini_widget.py`): mini-ventana flotante siempre encima con cronómetro en vivo y botones Pausar, Finalizar y Siguiente pieza.
- Pantallas operativas completas (`ui/pantallas/`):
  - `PantallaHoy`: cronómetro grande, barra de meta de tiempo efectivo, inicio rápido de no planeadas, tabla del día y botones para Iniciar, Pausar, Finalizar, "Finalizar y empezar siguiente", Aprobar/Rechazar, Revisión, Reasignar y Corregir.
  - `PantallaPlanear`: alta rápida con autocompletado (`QCompleter`), creación de lotes, plantillas propuestas para hoy y "Copiar plan para WhatsApp".
  - `PantallaExtra`: registro de actividades extra con reglas de prioridad y alta rápida de solicitantes.
  - `PantallaCierre`: asistente interactivo de cierre, indicadores de productividad/semáforo y "Copiar resumen para WhatsApp".
  - `PantallaConfiguracion`: perfil, temas, recordatorios, pesos de productividad, plantillas, PIN, copias de seguridad e inicio con Windows.
- Atajos de teclado en `VentanaPrincipal`: `Ctrl+Espacio`, `Ctrl+Shift+F`, `Ctrl+Shift+S` y `Ctrl+M`.
- 77 pruebas automáticas en total.

## [0.4.0] — 2026-11-09 — Fase 4: jornada, productividad, copias de seguridad y WhatsApp

### Agregado
- `ServicioProductividad` (`services/productividad.py`): cálculo de Cumplimiento, Eficiencia, Foco, porcentaje total con pesos configurables (`40/30/30`), reglas especiales (extras de jefe/doctoras, arrastradas con `% de avance`, pausas por causa externa, tiempo fuera de horario, días no laborales sin porcentaje), semáforo (`🟢/🟡/🔴`), meta de tiempo efectivo y datos de referencia por categoría.
- `ServicioBackups` (`services/backups.py`): copias automáticas con rotación, copia a USB/carpeta elegida y restauración manual con verificación de integridad SQLite.
- `ServicioWhatsApp` (`services/whatsapp.py`): generación de texto para "Copiar plan para WhatsApp" y "Copiar resumen para WhatsApp".
- `ServicioCierreJornada` (`services/cierre_jornada.py`): asistente de cierre para resolver actividades abiertas (finalizar, arrastrar con motivo y `% avance`, aplazar), guardar productividad y disparar la copia de seguridad diaria.
- 74 pruebas automáticas en total.

## [0.3.0] — 2026-11-09 — Fase 3: recordatorios, bandeja e inicio con Windows

### Agregado
- Migración `0002`: columna `intervalo_recordatorio_min` en `categorias`.
- `ServicioRecordatorios` (`services/recordatorios.py`): recordatorios de continuidad con jerarquía (`actividad → plantilla → categoría → global`), registro automático de `sin_respuesta` y repetición del aviso manteniendo el cronómetro, recordatorio de finalización (por estimado o promedio histórico), aviso por inactividad en horario laboral, aviso de almuerzo y de salida.
- `ServicioInicioWindows` (`services/inicio_windows.py`): registro en `HKCU\Software\Microsoft\Windows\CurrentVersion\Run` sin permisos de administrador.
- Ventana emergente al frente (`ui/dialogo_recordatorio.py`), sonido configurable (`ui/sonido.py`), bandeja del sistema (`ui/bandeja.py`) y soporte de `--bandeja` en `src/main.py`.
- 68 pruebas automáticas en total.

## [0.2.0] — 2026-11-09 — Fase 2: núcleo de tiempos

### Agregado
- Repositorios de categorías libres, solicitantes (con reglas de prioridad y aprobación) y plantillas recurrentes por día (`data/repositorios/catalogos.py`).
- Repositorio de jornadas con detección automática de días laborales y no laborales (`data/repositorios/jornadas.py`).
- Numeración automática de piezas y generación de lotes (`services/numeracion.py`).
- `ServicioActividades`: actividades planeadas, no planeadas, lotes, desde plantilla, extras con bloqueo/aprobación del ingeniero, revisiones vinculadas (`Revisión 1, 2...`), desglose de tiempos y correcciones manuales con registro en `ediciones_log`.
- `ServicioCronometro`: iniciar (1 activa a la vez, pausa automática ante prioridad máxima), pausar (con % de avance en fin de jornada y soporte de actividades arrastradas), reanudar, finalizar, "finalizar y empezar siguiente", reasignar y corte automático de sesiones al cruzar límites del horario laboral.
- 61 pruebas automáticas en total.

## [0.1.0] — 2026-11-09 — Fase 1: base del proyecto

### Agregado
- Estructura del proyecto, entorno virtual y dependencias (PySide6, SQLAlchemy, Alembic, pytest).
- Modelos de datos completos (sección 9 del plan) con restricciones de integridad.
- Tabla `ediciones_log`, `pausas.jornada_id`, `actividades.creada_en/finalizada_en`, estado `eliminada`.
- Migración inicial de Alembic, aplicada automáticamente al arrancar.
- Datos iniciales: horario laboral, solicitantes (Ing. Luis Eduardo y doctoras) y configuración por defecto.
- Repositorios de configuración y horarios (duración de jornada por día, día laboral, en horario).
- Ventana provisional de verificación y modo `--verificar`.
- 42 pruebas automáticas.
- Documentación: README, documentación técnica, decisiones y changelog.
