# VIGIA — Estado y despliegue

Exportación creada el 2026-12-10_12-03-48, desde la instalación de la Raspberry.

## Funcionalidades probadas por el usuario

- Raspberry Pi 5 con detección YOLO/NCNN, ByteTrack y RapidOCR.
- Entrada desde vídeo local, imágenes de prueba o cámara RTSP.
- Tapo C200 y Reolink RLC-811WA configurables por separado.
- Detección ligera de movimiento, reconexión RTSP y selección de la cámara.
- Ráfaga de cinco segundos, selección de foto por nitidez y clip MP4.
- Envío de foto y vídeo a Telegram antes y después del análisis.
- Listas locales blanca y negra de matrículas, con nombres editables en CSV.
- Comparación visual de ilustraciones de referencia a varios tamaños.
- Lecturas automáticas y consensos guardados en SQLite.
- Reenvío de un resumen por ID de sesión.

El porcentaje de similitud visual describe la comparación de ilustraciones.
La identificación de personas reales queda pendiente.
La confianza OCR corresponde a la lectura del texto de matrícula.
Los nombres y las listas son asignaciones locales del operador.
Las pruebas con personajes ficticios y matrículas sintéticas se documentan como
pruebas de demostración. Las coincidencias de operación se basan en las listas
locales configuradas.

## Estructura y archivos privados

El código está en prototipo/ y la documentación histórica en docs/.
El estado descrito en este documento corresponde a la instalación exportada.
Consultar los argumentos efectivos con --help.

Las listas personales, fotos de referencia, bases de datos, modelos, vídeos,
entornos virtuales, credenciales e historial Git se conservan en el respaldo
privado. Esta exportación para GitHub incluye código, documentación y una
plantilla de configuración con valores vacíos.

La base de datos habitual es prototipo/datos/demo.db.
La configuración privada es ~/.config/vigia/vigia.env, con permisos 600.
El código carga esa configuración con prototipo/iniciar_vigia.sh.

## Configuración

Crear ~/.config/vigia con permisos 700.
Copiar .env.example a ~/.config/vigia/vigia.env y asignar permisos 600.
Editar allí las variables Telegram y VIG_CAM1_*/VIG_CAM2_*.
Cada cámara usa NAME, URL, USER y PASSWORD.
Ejemplos de rutas locales RTSP:

- Tapo C200: rtsp://IP_LOCAL:554/stream1
- Reolink RLC-811WA: rtsp://IP_LOCAL:554/Preview_01_main

En listas/lista_blanca/ y listas/lista_negra/, crear matriculas.csv:
primera línea matricula,nombre, seguida de una matrícula y un nombre por fila.
Las imágenes de referencia se guardan en la carpeta de lista correspondiente.
Las pruebas habituales están en la raíz de listas/, con los nombres
prueba_personaje.png y prueba_matricula.png.
Reiniciar VIGIA después de editar las listas.

## Ejecución en Raspberry/Linux

Desde ~/vigilancia:

```bash
bash prototipo/iniciar_vigia.sh --camara 2 --listas
bash prototipo/iniciar_vigia.sh --camara 1 --listas
bash prototipo/iniciar_vigia.sh --prueba-listas
bash prototipo/iniciar_vigia.sh --sesion ID_SESION
```

Ejecutar el comando correspondiente a la cámara elegida. Ctrl+C detiene VIGIA.
El funcionamiento de las dos cámaras simultáneamente requiere una prueba de carga.

## Dependencias y rendimiento

Conservar la versión funcional de .venv y .venv-ocr antes de reinstalar.
El respaldo privado incluye el inventario real de esos entornos.
Los entornos virtuales restaurados pueden necesitar regenerarse en otra máquina
o versión de Python.
Se necesitan FFmpeg con libx264 y los modelos locales de inferencia.
Hay que validar versiones y ruedas ARM64 para reproducir una instalación nueva.

La captura puede pausarse durante los envíos y el análisis.
El primer aviso necesita los cinco segundos de captura más codificación y subida.
Una caída de cámara puede producir un clip más corto.
La selección de foto depende de que haya algún fotograma nítido.
Pendiente medir rendimiento sostenido, pérdida de vehículos seguidos, temperatura,
precisión nocturna y efecto de los ajustes de exposición de la Reolink.

## Recuperar el respaldo privado

Detener VIGIA antes de restaurar.
Extraer en una carpeta temporal conservando permisos y enlaces simbólicos con
una herramienta compatible con ZIP Unix.
La carpeta vigilancia/ contiene la instalación del proyecto y
configuracion_vigia/ contiene la configuración privada.
Guardar una copia de la instalación actual antes de sustituir archivos.
Si se recupera una base SQLite, restaurar la instantánea del ZIP con los procesos
detenidos y apartar sus antiguos archivos WAL/SHM para que queden asociados a su
base original.

## Publicación en GitHub

Revisar el diff y los archivos de texto antes de publicar.
Usar un repositorio privado para este proyecto.
Añadir únicamente la exportación de código y este documento.
El respaldo completo incluye credenciales y datos locales, y se almacena como
archivo privado fuera del repositorio.
La exportación pasa un escaneo de patrones de secretos habituales. Revisar
también URLs, datos personales y cualquier configuración añadida manualmente.
Las credenciales de cámara y Telegram se configuran localmente tras desplegar.
