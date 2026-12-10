# VIGIA

Sistema de vigilancia asistida y reconocimiento de matrículas desarrollado para
Raspberry Pi 5.

VIGIA recibe vídeo de cámaras IP mediante RTSP, detecta movimiento, selecciona una
fotografía por nitidez y genera un clip de cinco segundos. Envía ambos a Telegram,
analiza el episodio y vuelve a enviarlos con el resultado.

El proyecto está en fase de prototipo. El usuario ha probado la integración con
Tapo C200 y Reolink RLC-811WA, la selección de cámara, los avisos con foto y vídeo
y las listas locales.

## Funcionamiento

1. Espera movimiento mediante comparación ligera de imágenes.
2. Captura cinco segundos de imágenes y selecciona una fotografía por nitidez.
3. Envía la fotografía y el vídeo a Telegram.
4. Ejecuta detección, seguimiento, OCR y consolidación del episodio.
5. Consulta las listas locales.
6. Reenvía la misma fotografía y el mismo vídeo con el resultado.
7. Vuelve a esperar movimiento.

Un episodio genera cuatro mensajes multimedia si los envíos se completan.
El primer envío necesita cinco segundos de captura más codificación y subida.
El clip se genera sin audio, a diez fotogramas por segundo y con un máximo de
1280 píxeles en su dimensión mayor. El análisis utiliza muestras de mayor
resolución conservadas temporalmente.

Con la opción --listas, los avisos salen automáticamente y las lecturas se guardan
en SQLite con estado lectura_automatica. El operador puede consultar los mensajes
o la base de datos y añadir las matrículas que conozca al CSV correspondiente.
Los módulos históricos de revisión manual siguen disponibles para sus flujos.

La confianza OCR describe la lectura del texto. La similitud visual describe la
comparación con una ilustración de referencia. Estos porcentajes requieren
evaluación experimental para interpretarlos como probabilidades de acierto.
La identificación de personas reales queda pendiente.

## Hardware y dependencias

La instalación de desarrollo utiliza Raspberry Pi 5 de 8 GB con Raspberry Pi OS
Lite de 64 bits, arquitectura ARM64 y entornos Python separados para detección y OCR.

Las dependencias principales incluyen OpenCV, Ultralytics, NCNN, ByteTrack,
RapidOCR, SQLite y FFmpeg con el codificador libx264.
Los módulos de panel también utilizan FastAPI, Pydantic y Uvicorn.

Las versiones efectivas deben obtenerse de los entornos instalados.
La instalación reproducible desde cero está pendiente de completar.
Conservar los entornos y modelos funcionales antes de actualizar dependencias.

## Estructura

| Ruta | Contenido |
| --- | --- |
| prototipo/iniciar_vigia.sh | Lanzador que carga la configuración privada. |
| prototipo/ejecutar_video_telegram_v11.py | Entradas de ejecución, análisis y Telegram. |
| prototipo/captura_movimiento.py | Cámaras, captura, movimiento y reconexión. |
| prototipo/medios_evento.py | Selección de foto, muestras temporales y MP4. |
| prototipo/motor_ocr_v5.py | Detección, seguimiento y recortes para OCR. |
| prototipo/ocr_worker.py | RapidOCR en .venv-ocr. |
| prototipo/ocr_db.py | Sesiones y lecturas OCR en SQLite. |
| prototipo/consolidar_ocr_db.py | Consolidación de una sesión concreta. |
| prototipo/listas_vigia.py | Listas y comparación de imágenes y matrículas. |
| prototipo/revision_ocr_v6.py | Revisión manual de los flujos históricos. |
| docs/ | Arquitectura, dependencias y traspaso. |
| ESTADO_VIGIA.md | Estado al generar la exportación del respaldo. |

La instalación local también contiene entornos, modelos, vídeos, imágenes,
listas personales y bases de datos. Estos recursos se conservan en el respaldo
privado y se proporcionan por separado al desplegar.

## Configuración privada

El lanzador lee ~/.config/vigia/vigia.env. El archivo debe pertenecer al usuario
de ejecución y tener permisos 600. Su directorio debe tener permisos 700.
La plantilla .env.example contiene los nombres de las variables.

Ejemplo con valores que deben rellenarse localmente:

    VIG_TELEGRAM_TOKEN=''
    VIG_TELEGRAM_CHAT_ID=''

    VIG_CAM1_NAME='tapo-c200'
    VIG_CAM1_URL='rtsp://IP_LOCAL_C200:554/stream1'
    VIG_CAM1_USER=''
    VIG_CAM1_PASSWORD=''

    VIG_CAM2_NAME='reolink-811wa'
    VIG_CAM2_URL='rtsp://IP_LOCAL_REOLINK:554/Preview_01_main'
    VIG_CAM2_USER=''
    VIG_CAM2_PASSWORD=''

Sustituir las direcciones de ejemplo por las IP actuales.
Utilizar las credenciales locales de cada cámara y activar RTSP.
El archivo tiene sintaxis Bash. Mantener los valores correctamente entrecomillados.

## Listas locales

Las carpetas de la instalación son:

    ~/vigilancia/listas/lista_blanca/
    ~/vigilancia/listas/lista_negra/

Cada carpeta puede contener imágenes de referencia y un matriculas.csv.
El nombre del archivo de imagen se utiliza como nombre de la referencia visual.

Ejemplo ficticio de matriculas.csv:

    matricula,nombre
    VIG1234,Vehiculo de ejemplo

Guardar los CSV en UTF-8 y conservar la cabecera matricula,nombre.
Cada matrícula debe aparecer una sola vez entre ambas listas.
Si un nombre contiene una coma, utilizar las comillas del formato CSV.

Las coincidencias de matrícula se comparan por texto normalizado.
Las lecturas ajenas a las listas también aparecen en los avisos y en SQLite.
Después de modificar un CSV o las referencias visuales, reiniciar VIGIA.

Las pruebas incluidas originalmente usan personajes ficticios y matrículas
sintéticas. Las imágenes de prueba están en la raíz de listas/, con los nombres
prueba_personaje.png y prueba_matricula.png.
La comparación de ilustraciones admite cambios de tamaño y posición.
Los cambios de pose, perspectiva e iluminación requieren otro método y validación.

## Ejecutar en Raspberry por SSH

Todos estos comandos se ejecutan desde ~/vigilancia.

Reolink:

    bash prototipo/iniciar_vigia.sh --camara 2 --listas

Tapo C200:

    bash prototipo/iniciar_vigia.sh --camara 1 --listas

Prueba con las imágenes locales:

    bash prototipo/iniciar_vigia.sh --prueba-listas

Procesamiento de un MP4 local:

    bash prototipo/iniciar_vigia.sh --video videos/matriculas_prueba.mp4

Reenvío de un resumen existente:

    bash prototipo/iniciar_vigia.sh --sesion ID_DE_SESION

Consultar opciones:

    bash prototipo/iniciar_vigia.sh --help

En una ejecución interactiva, Ctrl+C detiene VIGIA.
Cada proceso selecciona una cámara. El uso simultáneo de dos procesos requiere
validar carga, latencia y acceso concurrente a SQLite.

## Ejecución independiente del PC

Se ha proporcionado una configuración systemd con la plantilla vigia@.service.
Su instalación y estado deben comprobarse en cada Raspberry.

Si el servicio está instalado, estos comandos controlan la Reolink:

    sudo systemctl start vigia@2
    systemctl status vigia@2 --no-pager
    journalctl -u vigia@2 -f
    sudo systemctl stop vigia@2

Cambiar @2 por @1 para la C200.
La instancia puede seguir activa después de cerrar SSH y apagar el PC.
La configuración propuesta tiene arranque manual después de reiniciar la Pi.

El archivo del servicio reside en /etc/systemd/system/vigia@.service y requiere
incorporación independiente al repositorio y al respaldo de despliegue.

## Persistencia

La base de datos habitual está en ~/vigilancia/prototipo/datos/demo.db.

Las tablas sesiones_ocr, tracks_ocr, lecturas_ocr_v2 y consensos_ocr conservan
la fuente, las sesiones, los vehículos seguidos, las lecturas y los consensos.
El campo fuente de sesiones_ocr almacena el nombre configurado de la cámara.
Las lecturas y consensos automáticos usan el estado lectura_automatica.
La confianza OCR es un valor entre 0 y 1, que se multiplica por 100 para mostrarlo
como porcentaje.

El operador consulta las matrículas detectadas en Telegram o mediante consultas
de solo lectura sobre SQLite y administra sus listas CSV por separado.

## Red y acceso remoto

La Raspberry necesita alcanzar la IP local de cada cámara.
Internet se utiliza para los envíos a Telegram.
Tailscale permite acceder por SSH a la Raspberry desde otro equipo autorizado.
La cámara se comunica localmente con VIGIA.

## Respaldos y GitHub

El procedimiento de respaldo genera dos ZIP:

- vigia-completo-PRIVADO.zip contiene la instalación, entornos, modelos, vídeos,
  SQLite, listas, configuración privada e historial Git.
- vigia-para-github.zip contiene una exportación de código y documentación,
  con .env.example vacío y exclusiones para datos locales.

El respaldo completo incluye contraseñas y tokens. Guardarlo de forma privada.
El ZIP de código es mucho más pequeño porque el mayor volumen corresponde a
modelos, bibliotecas y material audiovisual.

Revisar el contenido y el diff antes de subir la exportación al repositorio
privado. El escaneo automático de patrones de secretos es una comprobación
adicional. La plantilla de servicio y cualquier configuración externa al
proyecto deben respaldarse por separado.

## Limitaciones y tareas pendientes

- La captura actual puede pausarse durante los envíos y el análisis.
  Un segundo vehículo podría pasar en ese intervalo.
- Una caída del flujo durante la ráfaga puede producir un clip de menos de cinco
  segundos. La selección por nitidez depende de que exista una muestra legible.
- Falta medir CPU, RAM, temperatura y latencia sostenida con una y dos cámaras.
- Falta evaluar precisión con vehículos reales de día y de noche.
- Deben ajustarse encuadre, exposición, zona y sensibilidad de movimiento.
- Queda completar el despliegue reproducible con versiones verificadas ARM64.
- Las nuevas tareas de reconocimiento visual necesitan métodos y validación propios.
