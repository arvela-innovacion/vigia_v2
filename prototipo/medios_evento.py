"""Selección de foto y clip temporal para un episodio de movimiento."""

from dataclasses import dataclass
from itertools import chain
from pathlib import Path
import subprocess

import cv2


@dataclass
class Medios:
    imagen: object
    video: Path | None
    duracion: float
    analisis: list
    resto: object


def comprobar_ffmpeg():
    try:
        resultado = subprocess.run(
            ["ffmpeg", "-hide_banner", "-encoders"],
            capture_output=True, timeout=10, check=True,
        )
    except (OSError, subprocess.SubprocessError):
        raise RuntimeError("Instala FFmpeg: sudo apt install ffmpeg") from None
    if b"libx264" not in resultado.stdout:
        raise RuntimeError("FFmpeg necesita el codificador libx264 para enviar vídeos.")


def reducir(imagen, ancho_maximo):
    alto, ancho = imagen.shape[:2]
    factor = min(1.0, ancho_maximo / max(alto, ancho))
    dimensiones = (max(2, round(ancho * factor) // 2 * 2),
                   max(2, round(alto * factor) // 2 * 2))
    return cv2.resize(imagen, dimensiones, interpolation=cv2.INTER_AREA)


def gris_calidad(imagen, zona):
    if zona is not None:
        x, y, ancho, alto = zona
        filas, columnas = imagen.shape[:2]
        izquierda, superior = int(x * columnas), int(y * filas)
        derecha = max(izquierda + 1, round((x + ancho) * columnas))
        inferior = max(superior + 1, round((y + alto) * filas))
        imagen = imagen[superior:inferior, izquierda:derecha]
    return cv2.cvtColor(reducir(imagen, 640), cv2.COLOR_BGR2GRAY)


def puntuacion(gris, fondo):
    diferencia = cv2.absdiff(gris, fondo)
    mascara = cv2.threshold(diferencia, 20, 255, cv2.THRESH_BINARY)[1]
    mascara = cv2.dilate(mascara, None, iterations=2)
    if cv2.countNonZero(mascara) < 100:
        return 0.0
    bordes = cv2.Laplacian(gris, cv2.CV_32F)
    pixeles = gris[mascara > 0]
    expuestos = ((pixeles > 10) & (pixeles < 245)).mean()
    return float(bordes[mascara > 0].var() * expuestos)


def guardar(ruta, imagen):
    if not cv2.imwrite(str(ruta), imagen, [cv2.IMWRITE_JPEG_QUALITY, 95]):
        raise RuntimeError("No se pudieron guardar los fotogramas temporales.")


def preparar_medios(evento, carpeta, fps_analisis, zona=None):
    """Consume hasta cinco segundos y conserva en disco las muestras para YOLO."""
    evento = iter(evento)
    primero = next(evento, None)
    if primero is None:
        raise RuntimeError("El episodio no contiene fotogramas.")

    inicio = primero[1]
    imagen_elegida = primero[2].copy()
    fondo = gris_calidad(imagen_elegida, zona)
    mejor = -1.0
    muestras = []
    video_frames = []
    siguiente_analisis = inicio
    ultimo_tiempo = inicio
    terminado = False

    for numero, tiempo, imagen in chain((primero,), evento):
        gris = gris_calidad(imagen, zona)
        calidad = puntuacion(gris, fondo)
        if calidad > mejor:
            mejor = calidad
            imagen_elegida = imagen.copy()

        if tiempo >= siguiente_analisis:
            ruta = carpeta / f"analisis_{len(muestras):04d}.jpg"
            guardar(ruta, imagen)
            muestras.append((numero, tiempo, ruta))
            siguiente_analisis = tiempo + 1 / fps_analisis

        ruta_video = carpeta / f"video_{len(video_frames):04d}.jpg"
        guardar(ruta_video, reducir(imagen, 1280))
        video_frames.append((tiempo, ruta_video.name))
        ultimo_tiempo = tiempo
        if tiempo - inicio >= 5:
            terminado = True
            break

    duracion = min(5.0, ultimo_tiempo - inicio)
    if not terminado:
        print(f"Captura terminada antes de 5 s. Clip disponible: {duracion:.1f} s.",
              flush=True)
    video = None
    if duracion > 0:
        lista = carpeta / "fotogramas.txt"
        with lista.open("w", encoding="utf-8") as salida:
            for (tiempo, nombre), (siguiente, _) in zip(video_frames, video_frames[1:]):
                salida.write(f"file '{nombre}'\nduration {siguiente - tiempo:.6f}\n")
            salida.write(f"file '{video_frames[-1][1]}'\n")
        video = carpeta / "movimiento.mp4"
        try:
            subprocess.run(
                ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
                 "-f", "concat", "-safe", "1", "-i", str(lista),
                 "-an", "-vf", "fps=10", "-t", f"{duracion:.6f}",
                 "-c:v", "libx264", "-threads", "2", "-preset", "ultrafast",
                 "-crf", "25", "-pix_fmt", "yuv420p", "-movflags", "+faststart",
                 str(video)],
                capture_output=True, timeout=60, check=True,
            )
        except (OSError, subprocess.SubprocessError):
            print("No se pudo codificar el vídeo. Se enviará la foto.", flush=True)
            video = None

    print(f"Foto elegida entre {len(video_frames)} fotogramas. "
          f"Clip: {duracion:.1f} s.", flush=True)
    return Medios(imagen_elegida, video, duracion, muestras, evento)


def fotogramas_analisis(medios, fps):
    siguiente = 0.0
    for numero, tiempo, ruta in medios.analisis:
        imagen = cv2.imread(str(ruta), cv2.IMREAD_COLOR)
        if imagen is None:
            raise RuntimeError("No se pudo recuperar una muestra del episodio.")
        yield numero, imagen
        siguiente = tiempo + 1 / fps
    for numero, tiempo, imagen in medios.resto:
        if tiempo >= siguiente:
            yield numero, imagen
            siguiente = tiempo + 1 / fps
