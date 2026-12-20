# NES Video Converter 1.0

## Inicio rápido en Windows
1. Instala Python 3.12 (recomendado) y FFmpeg/FFprobe. Coloca `ffmpeg.exe` y
   `ffprobe.exe` junto a gui.py o en PATH; también se admite FFMPEG_HOME.
2. Ejecuta `build_windows.bat` para construir dist/NESVideoConverter-v1.0.exe.
   Para usar Python directamente: `py -m pip install -r requirements.txt`
   y `py gui.py`.
3. Selecciona el video. En Calidad y recorte, prueba un perfil:
   Fast (búsqueda rápida), Balanced (equilibrio), Quality (Wide/Enhanced),
   Small-ROM (Delta+ experimental). Puedes comparar tres muestras por perfil.
4. Personaliza menús y escenas utilizando el editor visual y las miniaturas.
   Las filas y columnas corresponden a tiles de 8×8 de la pantalla NES.
   El valor 0 en columna del botón habilita posicionamiento automático.
   Puedes elegir una paleta de menú de cuatro códigos hexadecimales NES,
   por ejemplo 0F 30 00 10. No todos los códigos NES producen colores diferentes.
5. En Reproducción y tareas, agrega subtítulos SRT, color, posición y líneas.
   Desfase de audio: positivo retrasa el sonido; negativo lo adelanta (±2000 ms).
   Mantén la corrección de ritmo de TV activada si quieres minimizar la deriva teórica.
6. Convierte. Con recuperación activada, si cancelas, carga el job.json de la v1.0
   (ruta en Registro) para continuar. Los archivos de recuperación de versiones anteriores
   no son compatibles; los proyectos .nesproj anteriores sí se pueden abrir.
7. En Herramientas, detecta FFmpeg/Mesen, verifica el ROM o guarda el registro.
   El botón Verificar ROM comprueba estructura y vectores, NO emula la consola.
   Usa Abrir ROM en Mesen para comprobar imagen, sonido, escenas y menú.
8. Buscar actualizaciones consulta el último lanzamiento público de GitHub al
   pulsarlo y ofrece abrir Releases. No descarga ni ejecuta actualizaciones.

## Novedades 1.0
- **Modo sencillo:** elige Fast, Balanced, Quality o Small-ROM, audio y región;
  opcionalmente, compresión Smart. Cambia a Avanzado para editar todo.
- El asistente inicial detecta herramientas y recursos y recomienda workers.
- **Cola:** configura un video y pulsa Cola → Añadir actual. Repite con los
  ajustes de cada video. Ejecuta la cola cuando esté lista; los trabajos que
  no terminan pueden reintentarse. La lista se mantiene durante la sesión.
- En Herramientas → Perfiles guardados, guarda y recupera tus propios ajustes
  (incluidas escenas). El historial conserva hasta 200 conversiones de la GUI,
  con estado, ruta, tamaño y detalles; puedes abrir los ROMs en Mesen.
- **Smart:** compara Packed y Delta+ cuando es necesario, según los bancos
  físicos que ocupa el video ya codificado. Prefiere Packed en caso de empate.
  Activa ROM compacta para que el tamaño del archivo pueda disminuir. Delta+
  sigue siendo experimental y Smart puede aumentar el tiempo de conversión.
- Filtros de audio: Estándar, Voz y Amplio. Son filtros previos a DMC mono,
  no eliminan los límites de sonido de la NES.
- Comprobación de disco antes de convertir, procesamiento paralelo acotado,
  cálculo RGB exacto con menos memoria temporal y nuevo icono.

## Distribución Windows
Instala Python 3.12, FFmpeg/FFprobe e Inno Setup 6; ejecuta
`build_release.bat` para ejecutar las pruebas y construir en dist:
- NESVideoConverter-v1.0.exe
- NESVideoConverter-v1.0-Portable.zip
- NESVideoConverter-v1.0-Setup.exe

La versión portable usa la carpeta data junto al programa, por lo que debe
extraerse en una ubicación escribible. Si no incluyes FFmpeg en la compilación,
instálalo por separado. El workflow de GitHub Actions también permite compilar
los tres archivos en Windows. El ZIP fuente no incluye estos binarios ya
compilados. Consulta NOTICE.txt para créditos y licencias de dependencias.

## Límites de la versión
El modo Packed sigue siendo el predeterminado. Delta+ usa el mismo decodificador
experimental de Delta y busca hasta cuatro bases independientes por etapa, sin
cadenas de referencias. Ahorro variable según contenido y modo compacto.
El comparador usa tres muestras, no convierte todo el video; las estimaciones
de tamaño son intervalos. Fast usa un conjunto de paletas fijo y puede perder detalle.
La paleta de subtítulos puede añadir colores fuera del filtro monocromo/caliente/frío.
La interfaz conserva inglés en algunos identificadores y mensajes.
No se ha compilado el EXE ni verificado directamente en Mesen, CUDA, NES física
o TkDND nativo durante esta versión. Consulta TEST_RESULTS.md y demo/README.txt.
