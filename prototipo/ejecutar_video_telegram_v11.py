#!/usr/bin/env python3

import argparse
from contextlib import closing
import json
from math import isfinite
import os
import sqlite3
import subprocess
import sys
import urllib.parse
import urllib.request
from uuid import uuid4
from pathlib import Path
from tempfile import TemporaryDirectory

BASE = Path.home() / "vigilancia"
PROTO = BASE / "prototipo"
PYTHON = BASE / ".venv/bin/python"
DB = PROTO / "datos/demo.db"


def conectar():
    db = sqlite3.connect(f"{DB.as_uri()}?mode=ro", uri=True)
    db.row_factory = sqlite3.Row
    return db


def obtener_sesiones():
    with conectar() as db:
        return {
            fila["id"]
            for fila in db.execute(
                "SELECT id FROM sesiones_ocr"
            )
        }


def enviar_telegram(mensaje, foto_jpeg=None, video_mp4=None):
    token = os.environ.get("VIG_TELEGRAM_TOKEN", "").strip()
    chat_id = os.environ.get("VIG_TELEGRAM_CHAT_ID", "").strip()
    if not token or not chat_id:
        print("Telegram no configurado en esta terminal.")
        return False

    if foto_jpeg is None and video_mp4 is None:
        metodo = "sendMessage"
        datos = urllib.parse.urlencode({"chat_id": chat_id, "text": mensaje}).encode()
        tipo = "application/x-www-form-urlencoded"
    else:
        metodo = "sendVideo" if video_mp4 is not None else "sendPhoto"
        campo = "video" if video_mp4 is not None else "photo"
        archivo = "movimiento.mp4" if video_mp4 is not None else "movimiento.jpg"
        mime = "video/mp4" if video_mp4 is not None else "image/jpeg"
        contenido = video_mp4 if video_mp4 is not None else foto_jpeg
        separador = uuid4().hex
        partes = []
        for nombre, valor in (("chat_id", chat_id), ("caption", mensaje)):
            partes.append(
                f'--{separador}\r\nContent-Disposition: form-data; name="{nombre}"'
                f'\r\n\r\n{valor}\r\n'.encode()
            )
        partes.extend((
            f'--{separador}\r\nContent-Disposition: form-data; '
            f'name="{campo}"; filename="{archivo}"\r\n'
            f'Content-Type: {mime}\r\n\r\n'.encode(),
            contenido,
            f"\r\n--{separador}--\r\n".encode(),
        ))
        datos = b"".join(partes)
        tipo = f"multipart/form-data; boundary={separador}"

    peticion = urllib.request.Request(
        f"https://api.telegram.org/bot{token}/{metodo}",
        data=datos,
        headers={"Content-Type": tipo},
        method="POST",
    )

    try:
        with urllib.request.urlopen(
            peticion, timeout=60 if video_mp4 is not None else 20
        ) as respuesta:
            resultado = json.load(respuesta)

        return resultado.get("ok") is True

    except Exception:
        # No mostrar excepciones que puedan
        # incluir el token en la URL.
        print("No se pudo enviar el mensaje.")
        return False


def codificar_foto(imagen):
    import cv2

    try:
        alto, ancho = imagen.shape[:2]
        if max(alto, ancho) > 1280:
            escala = 1280 / max(alto, ancho)
            imagen = cv2.resize(
                imagen, (max(1, round(ancho * escala)), max(1, round(alto * escala))),
                interpolation=cv2.INTER_AREA,
            )
        correcto, jpeg = cv2.imencode(".jpg", imagen, [cv2.IMWRITE_JPEG_QUALITY, 85])
    except cv2.error:
        correcto = False
    if not correcto:
        print("No se pudo preparar la foto de movimiento.", flush=True)
        return

    return jpeg.tobytes()


def enviar_foto(mensaje, foto):
    if foto is None:
        return False
    enviado = enviar_telegram(mensaje[:1024], foto_jpeg=foto)
    print("FOTO ENVIADA A TELEGRAM" if enviado else "FOTO NO ENVIADA A TELEGRAM", flush=True)
    return enviado


def enviar_foto_movimiento(imagen, nombre_camara=None):
    foto = codificar_foto(imagen)
    mensaje = "📷 Movimiento detectado"
    if nombre_camara is not None:
        mensaje += f"\nCámara: {nombre_camara}"
    enviar_foto(mensaje, foto)
    return foto


def enviar_resultado_listas(foto, *detalles):
    mensaje = "\n".join(("VIGIA · Resultado automático", *detalles))
    print(mensaje, flush=True)
    return enviar_foto(mensaje, foto)


def ejecutar_prueba_listas(personaje, matricula):
    import cv2
    from listas_vigia import RAIZ, cargar_listas, leer_matricula, resultado_personaje, resultado_vehiculo

    if personaje is None and matricula is None:
        personaje = RAIZ / "prueba_personaje.png"
        matricula = RAIZ / "prueba_matricula.png"
    referencias, placas = cargar_listas()
    pruebas = (
        (personaje, "personaje", lambda ruta, imagen: resultado_personaje(imagen, referencias)),
        (matricula, "matrícula", lambda ruta, imagen: resultado_vehiculo(leer_matricula(ruta), placas)),
    )
    correcto = True
    for ruta, tipo, analizar in pruebas:
        if ruta is None:
            continue
        imagen = cv2.imread(str(ruta), cv2.IMREAD_COLOR)
        if imagen is None:
            print(f"No se pudo abrir la imagen {ruta.name}.")
            correcto = False
            continue
        foto = codificar_foto(imagen)
        inicial = enviar_foto(f"VIGIA · Imagen recibida · {tipo}", foto)
        try:
            detalle = analizar(ruta, imagen)
        except (ValueError, KeyError, OSError, subprocess.SubprocessError, cv2.error) as exc:
            print(f"Error al analizar {ruta.name}: {exc}")
            detalle = "No se pudo completar el análisis."
            correcto = False
        final = enviar_resultado_listas(foto, detalle)
        correcto = correcto and inicial and final
    return correcto


def ejecutar_video(video, fps, mejores):
    comando = [
        str(PYTHON),
        str(PROTO / "ejecutar_ocr_v7.py"),
        "--video", str(video),
        "--fps", str(fps),
        "--mejores", str(mejores),
    ]

    subprocess.run(comando, check=True)


def obtener_resumen(sesion):
    with conectar() as db:
        datos = db.execute("""
            SELECT
                s.id,
                s.fotogramas,
                s.intentos,
                s.errores,
                s.fin
            FROM sesiones_ocr s
            WHERE s.id = ?
        """, (sesion,)).fetchone()

        if datos is None:
            raise SystemExit(f"No existe la sesión OCR: {sesion}")

        if datos["fin"] is None:
            raise SystemExit(f"La sesión OCR todavía no está cerrada: {sesion}")

        consensos = db.execute("""
            SELECT
                c.id,
                c.texto_candidato,
                c.confianza_media,
                c.fotogramas_distintos,
                c.estado
            FROM consensos_ocr c
            JOIN tracks_ocr t
              ON t.id = c.track_db_id
            WHERE t.sesion = ?
            ORDER BY c.id
        """, (sesion,)).fetchall()

    return datos, consensos


def procesar_video(video, fps, mejores):
    if not video.is_file():
        raise SystemExit("Vídeo no encontrado.")

    anteriores = obtener_sesiones()

    print("\n=== PROCESANDO VIDEO ===")

    ejecutar_video(
        video,
        fps,
        mejores,
    )

    nuevas = obtener_sesiones() - anteriores

    if len(nuevas) != 1:
        raise SystemExit(
            "No se pudo identificar una única "
            "sesión nueva. No se enviará resumen."
        )

    return next(iter(nuevas))


def enviar_medios_evento(mensaje, foto, medios):
    enviar_foto(mensaje, foto)
    if medios.video is not None:
        enviado = enviar_telegram(
            mensaje[:1024], video_mp4=medios.video.read_bytes()
        )
        print("VÍDEO ENVIADO A TELEGRAM" if enviado else "VÍDEO NO ENVIADO A TELEGRAM",
              flush=True)


def procesar_url(url, fps, mejores, umbral, calma, maximo, zona=None, usar_listas=False,
                 camara=None, nombre_camara=None):
    if url.lower().startswith("rtsp://"):
        os.environ["OPENCV_FFMPEG_LOGLEVEL"] = "-8"
        os.environ["OPENCV_LOG_LEVEL"] = "SILENT"

    import cv2
    from captura_movimiento import conexiones, configurar_fuente, episodios, muestras
    from consolidar_ocr_db import consolidar
    from motor_ocr_v5 import ejecutar_fotogramas
    from medios_evento import comprobar_ffmpeg, preparar_medios, fotogramas_analisis

    if usar_listas:
        from listas_vigia import cargar_listas, lecturas_consenso, resultado_personaje, resultado_vehiculo

        referencias, placas = cargar_listas()

    comprobar_ffmpeg()
    url_captura, directo = configurar_fuente(url, camara=camara)
    fuente = nombre_camara or ("tapo-c200" if directo else "captura-url")
    if camara is not None:
        print(f"Cámara {camara}: {fuente}", flush=True)
    with closing(conexiones(url_captura, directo)) as capturas:
        for captura in capturas:
            if directo:
                print("Captura RTSP abierta.", flush=True)
            print("En espera de movimiento.", flush=True)
            fps_captura = max(10, fps)
            fotogramas = muestras(captura, fps_captura, directo)
            for _, evento in episodios(
                fotogramas, fps_captura, umbral, calma, maximo, zona,
                con_tiempos=True, fps_movimiento=fps,
            ):
                print("Movimiento detectado. Capturando foto y vídeo de 5 s.", flush=True)
                with TemporaryDirectory(prefix="vigia-evento-") as temporal:
                    medios = preparar_medios(evento, Path(temporal), fps, zona)
                    foto = codificar_foto(medios.imagen)
                    inicial = (
                        f"VIGIA · Movimiento detectado\nCámara: {fuente}\n"
                        f"Foto seleccionada por nitidez · vídeo {medios.duracion:.1f} s"
                    )
                    enviar_medios_evento(inicial, foto, medios)
                    print("Iniciando análisis.", flush=True)
                    try:
                        sesion = ejecutar_fotogramas(
                            fotogramas_analisis(medios, fps), fuente, mejores,
                            automatico=usar_listas,
                        )
                        consolidar(sesion, automatico=usar_listas)
                        datos, consensos = obtener_resumen(sesion)
                        detalles = [f"Cámara: {fuente}", f"Sesión: {sesion}"]
                        if usar_listas:
                            try:
                                personaje = resultado_personaje(medios.imagen, referencias)
                            except (ValueError, OSError, cv2.error):
                                personaje = "No se pudo comparar la imagen del personaje."
                            detalles.extend((
                                personaje,
                                resultado_vehiculo(lecturas_consenso(consensos), placas),
                            ))
                        else:
                            detalles.extend(
                                f"Matrícula leída: {fila['texto_candidato']} · "
                                f"confianza OCR {fila['confianza_media']:.1%} · {fila['estado']}"
                                for fila in consensos
                            )
                            if not consensos:
                                detalles.append("Sin candidatos de matrícula.")
                        resultado = "\n".join(("VIGIA · Resultado automático", *detalles))
                    except (RuntimeError, ValueError, OSError, sqlite3.Error, cv2.error):
                        enviar_medios_evento(
                            f"VIGIA · Cámara: {fuente}\nNo se pudo completar el análisis.",
                            foto, medios,
                        )
                        raise
                    print(resultado, flush=True)
                    enviar_medios_evento(resultado, foto, medios)
                print("En espera de movimiento.", flush=True)

    print("Fin de la fuente de vídeo.")


def main():
    parser = argparse.ArgumentParser()
    fuente = parser.add_mutually_exclusive_group(required=True)
    fuente.add_argument("--video", help="Procesar un archivo y enviar su resumen")
    fuente.add_argument("--url", help="Analizar una fuente por URL al detectar movimiento")
    fuente.add_argument("--camara", choices=("1", "2"),
                        help="Usar la URL y credenciales VIG_CAM1_* o VIG_CAM2_*")
    fuente.add_argument("--sesion", help="Reenviar el resumen de una sesión cerrada")
    fuente.add_argument("--prueba-listas", action="store_true", help="Analizar imágenes con las listas de VIGIA")
    parser.add_argument("--personaje", type=Path, help="Imagen de personaje para --prueba-listas")
    parser.add_argument("--matricula", type=Path, help="Recorte de matrícula para --prueba-listas")
    parser.add_argument("--listas", "--listas-demo", dest="usar_listas", action="store_true",
                        help="Aplicar listas a --url y guardar lecturas automáticas")
    parser.add_argument("--fps", type=float, help="FPS de análisis (3 por defecto)")
    parser.add_argument("--mejores", type=int, help="Recortes por track (3 por defecto)")
    parser.add_argument("--umbral-movimiento", type=float, help="Proporción mínima de píxeles cambiados (0.01)")
    parser.add_argument("--segundos-calma", type=float, help="Segundos sin cambios para cerrar el episodio (3)")
    parser.add_argument("--max-segundos", type=float, help="Duración máxima del episodio (30)")
    parser.add_argument("--zona", nargs=4, type=float, metavar=("X", "Y", "ANCHO", "ALTO"),
                        help="Zona de movimiento en proporciones de la imagen (0 a 1)")
    args = parser.parse_args()

    captura = args.url is not None or args.camara is not None
    if args.usar_listas and not captura:
        parser.error("--listas requiere --url o --camara")
    if not args.prueba_listas and (args.personaje is not None or args.matricula is not None):
        parser.error("--personaje y --matricula requieren --prueba-listas")

    reenvio = args.sesion is not None
    if (reenvio or args.prueba_listas) and (args.fps is not None or args.mejores is not None):
        parser.error("--fps y --mejores se aplican con --video o --url")

    fps = 3 if args.fps is None else args.fps
    mejores = 3 if args.mejores is None else args.mejores
    if not isfinite(fps) or fps <= 0 or mejores < 1:
        parser.error("--fps y --mejores deben ser positivos")

    opciones_url = (args.umbral_movimiento, args.segundos_calma, args.max_segundos)
    if not captura and any(valor is not None for valor in (*opciones_url, args.zona)):
        parser.error("Las opciones de movimiento requieren --url o --camara")

    try:
        if args.prueba_listas:
            if not ejecutar_prueba_listas(args.personaje, args.matricula):
                sys.exit(1)
            return
        if captura:
            url = args.url
            nombre_camara = None
            if args.camara is not None:
                prefijo = f"VIG_CAM{args.camara}"
                url = os.environ.get(f"{prefijo}_URL", "").strip()
                if not url:
                    parser.error(f"Configura {prefijo}_URL en tu archivo privado")
                nombre_camara = os.environ.get(
                    f"{prefijo}_NAME", f"camara-{args.camara}"
                ).strip() or f"camara-{args.camara}"
                if (len(nombre_camara) > 80
                        or any(caracter in nombre_camara for caracter in "\r\n:@/\\")):
                    parser.error(f"{prefijo}_NAME debe ser un alias sencillo de hasta 80 caracteres")
            if args.zona is not None:
                x, y, ancho, alto = args.zona
                if not (x >= 0 and y >= 0 and ancho > 0 and alto > 0
                        and x + ancho <= 1 and y + alto <= 1):
                    parser.error("--zona debe definir un rectángulo dentro de la imagen")
            umbral, calma, maximo = (
                defecto if valor is None else valor
                for valor, defecto in zip(opciones_url, (0.01, 3, 30))
            )
            if not (0 < umbral <= 1 and isfinite(maximo) and 0 < calma < maximo and maximo >= 5):
                parser.error("Usa un umbral entre 0 y 1, calma menor que el máximo y máximo de al menos 5 s")
            procesar_url(url, fps, mejores, umbral, calma, maximo, args.zona,
                         args.usar_listas, camara=args.camara, nombre_camara=nombre_camara)
            return
        if reenvio:
            sesion = args.sesion
        else:
            sesion = procesar_video(
                Path(args.video).expanduser(),
                fps,
                mejores,
            )
    except sqlite3.Error as exc:
        raise SystemExit(f"No se pudo consultar la base OCR: {exc}") from exc
    except (RuntimeError, ValueError, OSError) as exc:
        raise SystemExit(str(exc)) from exc
    except KeyboardInterrupt:
        raise SystemExit(130) from None

    titulo = (
        "📹 VIGILANCIA PI - RESUMEN DE SESIÓN"
        if reenvio else "📹 VIGILANCIA PI - VIDEO PROCESADO"
    )
    try:
        enviado = enviar_resumen(sesion, titulo)
    except sqlite3.Error as exc:
        raise SystemExit(f"No se pudo consultar la base OCR: {exc}") from exc
    if not enviado:
        sys.exit(1)


def enviar_resumen(sesion, titulo, solo_con_candidatos=False):
    datos, consensos = obtener_resumen(sesion)
    if solo_con_candidatos and not consensos:
        print(f"Sesión {sesion} sin candidatos de matrícula.")
        return True

    lineas = [
        titulo,
        "",
        f"Sesión: {sesion}",
        f"Fotogramas: {datos['fotogramas']}",
        f"Intentos OCR: {datos['intentos']}",
        f"Errores OCR: {datos['errores']}",
        f"Consensos: {len(consensos)}",
        "",
        "LECTURAS CANDIDATAS:",
    ]

    if not consensos:
        lineas.append("Ninguna.")

    for consenso in consensos:
        lineas.append(
            f"ID {consenso['id']}: "
            f"{consenso['texto_candidato']} "
            f"(conf. {consenso['confianza_media']:.2f}) "
            f"[{consenso['estado']}]"
        )

    lineas.extend([
        "",
        "Los textos listados son candidatos de OCR. "
        "El estado indica el resultado de la revisión humana.",
        "Resumen informativo.",
        "",
        "FIN DEL PROCESAMIENTO.",
    ])

    mensaje = "\n".join(lineas)

    print("\n" + mensaje)

    if enviar_telegram(mensaje):
        print("\nRESUMEN ENVIADO A TELEGRAM")
        return True

    print("\nRESUMEN NO ENVIADO")
    print(f"Para reintentar el envío, usa --sesion {sesion}.")
    return False


if __name__ == "__main__":
    main()
