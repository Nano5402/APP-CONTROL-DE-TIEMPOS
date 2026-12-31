# Control de Tiempos — Gente Útil (`v1.4.0`)

Suite **100 % local y privada** de productividad, cronometraje laboral, planeación semanal, macro-tareas, recordatorios recurrentes con alertas sonoras personalizables y generación de reportes ejecutivos en **PDF y Excel (`.xlsx`)** — disponible para **PC Windows (x64)** y **Android (desde Android 5.0 hasta Android 15)**.

> **Última versión publicada:** [**v1.4.0 — Ver en GitHub Releases**](https://github.com/Nano5402/APP-CONTROL-DE-TIEMPOS/releases/latest)

---

## Descarga Rápida (Un solo archivo por plataforma)

No necesitas descargar el código fuente ni instalar Python o herramientas adicionales. Solo descarga el instalador de tu dispositivo:

| Plataforma | Compatibilidad | Descarga Directa (1 clic) |
|---|---|---|
| **PC Windows (64 bits)** | Windows 10 / Windows 11 (`x64`) — *sin permisos de administrador* | [**Descargar `Control_de_Tiempos_Gente_Util_PC_x64_Setup.exe`**](https://github.com/Nano5402/APP-CONTROL-DE-TIEMPOS/releases/latest/download/Control_de_Tiempos_Gente_Util_PC_x64_Setup.exe) |
| **Android (Universal)** | Android 5.0 Lollipop (`API 21`) hasta Android 15 (`API 35`) | [**Descargar `Control_de_Tiempos_Gente_Util_Android_Universal.apk`**](https://github.com/Nano5402/APP-CONTROL-DE-TIEMPOS/releases/latest/download/Control_de_Tiempos_Gente_Util_Android_Universal.apk) |
| **Sumas SHA-256** | Verificación de integridad de descarga | [`SHA256SUMS.txt`](https://github.com/Nano5402/APP-CONTROL-DE-TIEMPOS/releases/latest/download/SHA256SUMS.txt) |

> Usando los enlaces `/releases/latest/download/...` de esta tabla siempre descargarás automáticamente la versión más reciente publicada en el repositorio.

---

## Guía de Instalación Paso a Paso

### 1. Instalación en PC Windows (`x64`)

1. Descarga [`Control_de_Tiempos_Gente_Util_PC_x64_Setup.exe`](https://github.com/Nano5402/APP-CONTROL-DE-TIEMPOS/releases/latest/download/Control_de_Tiempos_Gente_Util_PC_x64_Setup.exe).
2. Haz doble clic sobre el archivo descargado.
   - *Si Windows SmartScreen muestra el aviso azul "Windows protegió su PC" (normal en instaladores internos sin certificado EV de pago), haz clic en **"Más información"** → **"Ejecutar de todas formas"**.*
3. En el asistente gráfico de **Gente Útil**:
   - La carpeta por defecto es `%LOCALAPPDATA%\Programs\ControlTiempos` (**no solicita contraseña ni permisos de administrador**).
   - Marca si deseas crear accesos directos en **Escritorio / Menú Inicio** e **iniciar automáticamente con Windows** en la bandeja del sistema.
4. Haz clic en **"Instalar ahora"** y luego en **"Finalizar"**.

**¿Qué incluye la edición de PC (`v1.4.0`)?**
- Cronómetro de jornada, bloques **Pomodoro (`25/5` y `50/10`)** y **detector automático de ausencia/inactividad en Windows** (pregunta al volver si deseas descontar el tiempo ausente como Pausa).
- Tablero de **Planeación Semanal** y **Proyectos / Macro-tareas**.
- Módulo de **Recordatorios Programados y Recurrentes** (*Diario*, *Lunes a viernes*, *Semanal*, *Mensual*), con conversión en 1 clic a actividad activa y **sonido configurable por tipo de notificación y prioridad** (compatible con altavoces y audífonos Bluetooth).
- Exportación de **Reportes PDF vectoriales** y **Libros Ejecutivos Excel (`.xlsx`)** de 4 hojas con fórmulas `SUM` reales, más mensajes listos para WhatsApp.
- **Auto-actualizador en 1 clic desde GitHub Releases** (con verificación `SHA-256`) y **Puente JSON Universal (`PC ↔ Android`)** sin requerir red compartida.
- Asistente flotante **Utilín** (modos **2.5D** y **3D**).

---

### 2. Instalación en Teléfonos y Tablets Android (Android 5.0 a Android 15)

La edición móvil es **100 % independiente y offline** (no depende de estar en la misma red Wi-Fi que el PC y guarda sus propios datos en el teléfono).

1. Abre esta página desde tu teléfono Android (o envía el archivo por WhatsApp / cable USB) y descarga [`Control_de_Tiempos_Gente_Util_Android_Universal.apk`](https://github.com/Nano5402/APP-CONTROL-DE-TIEMPOS/releases/latest/download/Control_de_Tiempos_Gente_Util_Android_Universal.apk).
2. Toca el archivo `.apk` descargado:
   - **En Android 8.0 o superior:** si el navegador pregunta, activa **"Confiar en esta fuente" / "Permitir desde esta fuente"** y pulsa **Instalar**.
   - **En Android 5.0, 6.0 o 7.x:** en *Ajustes → Seguridad*, habilita temporalmente **"Orígenes desconocidos"** y pulsa **Instalar**.
   - *Si Google Play Protect muestra "Aplicación desconocida", toca **"Más detalles"** → **"Instalar de todas formas"**.*
3. Al abrir la app por primera vez:
   - **Acepta el permiso de Notificaciones** (Android 13+).
   - Ve a **Configuración → Permisos y sonidos en el teléfono** dentro de la app para verificar en un toque que **Notificaciones**, **Alarmas exactas** y **Sin restricción de batería** aparezcan en verde (`Activo`), garantizando que los recordatorios suenen puntualmente incluso con la pantalla apagada.

---

## Cómo Actualizar a una Nueva Versión (Sin perder tus datos)

Tanto en Windows como en Android, **tus actividades, jornadas, configuraciones, sonidos y recordatorios están separados de los binarios de la aplicación**, por lo que nunca se borran al actualizar:

### Actualizar en PC Windows
1. **Desde la propia app (recomendado desde `v1.4.0`):** ve a **Configuración → Seguridad y Copias → Buscar actualizaciones** (o pulsa el botón verde **"Actualizar a vX.Y.Z"** en la barra lateral cuando haya una nueva versión). La app descargará el instalador oficial, validará su firma `SHA-256` y lo abrirá automáticamente.
2. **Manualmente:** descarga el nuevo [`Control_de_Tiempos_Gente_Util_PC_x64_Setup.exe`](https://github.com/Nano5402/APP-CONTROL-DE-TIEMPOS/releases/latest/download/Control_de_Tiempos_Gente_Util_PC_x64_Setup.exe) desde [Releases](https://github.com/Nano5402/APP-CONTROL-DE-TIEMPOS/releases/latest) y ejecútalo directamente **sin desinstalar la versión anterior**:
   - El instalador cierra cualquier instancia abierta de `ControlTiempos.exe`, reemplaza los ejecutables en `%LOCALAPPDATA%\Programs\ControlTiempos` y aplica automáticamente las migraciones pendientes sobre `%LOCALAPPDATA%\ControlTiempos\control_tiempos.db`.
3. *(Opcional recomendado)* Antes de actualizar puedes generar un respaldo manual desde **Configuración → Copias de seguridad**.

### Actualizar en Android
1. En la app móvil ve a **Configuración → Buscar actualización** (o descarga directamente el nuevo [`Control_de_Tiempos_Gente_Util_Android_Universal.apk`](https://github.com/Nano5402/APP-CONTROL-DE-TIEMPOS/releases/latest/download/Control_de_Tiempos_Gente_Util_Android_Universal.apk)).
2. Ábrelo y pulsa **"Actualizar"** (no desinstales la app previa para conservar tus datos locales; también puedes exportar o fusionar respaldos `.json` universales con tu PC en **Configuración**).
   - *Nota:* Todos los APKs oficiales se firman con el mismo certificado `genteutil-release.keystore` (`v1 + v2 + v3`), lo que permite instalar actualizaciones encima sin conflictos de firma.

### Desinstalación en PC Windows
- Puedes desinstalar desde **Configuración de Windows → Aplicaciones → Aplicaciones instaladas → Control de Tiempos — Gente Útil**, o ejecutando `%LOCALAPPDATA%\Programs\ControlTiempos\Desinstalar_ControlTiempos.exe`. Tus reportes PDF y copias en `Documentos\ControlTiempos` se conservan intactos.

---

## Dónde se Guardan los Datos en PC

| Contenido | Modo instalado por usuario | Modo portable (`portable.flag`) |
|---|---|---|
| Base de datos SQLite y logs | `%LOCALAPPDATA%\ControlTiempos` | `<carpeta_portable>\datos` |
| Tonos personalizados del usuario | `%LOCALAPPDATA%\ControlTiempos\sonidos` | `<carpeta_portable>\datos\sonidos` |
| Copias de seguridad automáticas | `Documentos\ControlTiempos\Copias` | `<carpeta_portable>\datos\Copias` |
| Reportes PDF exportados | `Documentos\ControlTiempos\Reportes` | `<carpeta_portable>\datos\Reportes` |

---

## Desarrollo, Compilación y Publicación de Nuevas Versiones

### Requisitos de desarrollo (PC)
- Windows 10/11 (64 bits)
- Python 3.11 o superior (probado en Python 3.12 y 3.14)

```powershell
# 1. Crear entorno virtual e instalar dependencias
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt pyinstaller

# 2. Ejecutar en modo desarrollo
.\.venv\Scripts\python.exe src\main.py              # interfaz completa
.\.venv\Scripts\python.exe src\main.py --bandeja    # minimizada en bandeja
.\.venv\Scripts\python.exe src\main.py --verificar  # diagnóstico de BD

# 3. Ejecutar suite completa de pruebas (137 tests)
.\.venv\Scripts\python.exe -m pytest -q
```

### Generar los instaladores y publicar un nuevo Release en GitHub

1. Actualiza `VERSION` en [`src/config/rutas.py`](src/config/rutas.py) y `VersionApp` en [`build/instalador_usuario.iss`](build/instalador_usuario.iss).
2. Compila el binario de Windows x64 y genera el instalador único `.exe`:

```powershell
.\.venv\Scripts\python.exe -m PyInstaller --noconfirm --clean --workpath build\work --distpath dist build\control_tiempos.spec
.\.venv\Scripts\python.exe build\construir_instalador_x64.py C:\Users\Usuario\Desktop\Release_GitHub\Control_de_Tiempos_Gente_Util_PC_x64_Setup.exe
```

3. *(Si actualizaste la app móvil)* En la carpeta del proyecto móvil ejecuta `build_apk.ps1` para regenerar `Control_de_Tiempos_Gente_Util_Android_Universal.apk` en `Release_GitHub\`.
4. Sube tu commit/tag y publica automáticamente ambos instaladores en **GitHub Releases**:

```powershell
git add -A
git commit -m "release(vX.Y.Z): descripción de mejoras"
git tag vX.Y.Z
git push origin main --tags
.\.venv\Scripts\python.exe build\publicar_release_github.py --tag vX.Y.Z --publicar
```

*(También puedes lanzar la compilación automática del instalador de Windows desde la pestaña **Actions → Publicar Release Windows x64 → Run workflow** en GitHub).*

---

## Estructura del Repositorio

```text
├── .github/workflows/
│   └── release.yml                     # Compilación y publicación en GitHub Releases
├── build/
│   ├── control_tiempos.spec            # Especificación PyInstaller x64 (sin UAC)
│   ├── construir_instalador_x64.py     # Ensamblador del instalador gráfico único (.exe)
│   ├── empaquetar_portable.py          # Generador de edición portable (.zip)
│   ├── instalador_usuario.iss          # Script equivalente para Inno Setup
│   └── publicar_release_github.py      # Publicador automático de assets y SHA-256 en GitHub Releases
├── docs/                               # Manual de usuario, arquitectura, decisiones y changelog
├── src/
│   ├── main.py                         # Punto de entrada principal
│   ├── config/                         # Versión y rutas en espacio de usuario
│   ├── data/                           # Modelos SQLAlchemy + migraciones Alembic (0001..0005)
│   ├── services/                       # Cronómetro, planeación, macro-tareas, recordatorios, backups
│   ├── reports/                        # Motor vectorial de reportes PDF (QPdfWriter)
│   ├── ui/                             # Pantallas PySide6, temas, audio, bandeja y Utilín 2.5D/3D
│   └── assets/                         # Iconos, tipografía Montserrat, tonos WAV y sprites de Utilín
└── tests/                              # Suite automatizada con pytest
```

## Documentación Adicional

- [Manual de usuario](docs/manual_usuario.md)
- [Documentación técnica](docs/documentacion_tecnica.md)
- [Registro de decisiones](docs/decisiones.md)
- [Historial de cambios (Changelog)](docs/changelog.md)
