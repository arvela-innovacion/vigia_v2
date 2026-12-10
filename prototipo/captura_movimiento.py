"""Captura por URL y selección de intervalos con movimiento."""

from collections import deque
from itertools import chain
from math import isfinite
import os
from time import monotonic, sleep
from urllib.parse import quote, urlsplit

import cv2


def configurar_fuente(url, camara=None):
    try:
        partes = urlsplit(url)
        valido = partes.scheme in {"http", "https", "rtsp"} and partes.hostname
    except ValueError:
        raise ValueError("Usa una URL HTTP, HTTPS o RTSP válida.") from None
    if not valido:
        raise ValueError("Usa una URL HTTP, HTTPS o RTSP válida.")
    if partes.username is not None:
        raise ValueError("Introduce la URL sin usuario ni contraseña.")

    directo = partes.scheme == "rtsp"
    if directo:
        prefijo = f"VIG_CAM{camara}" if camara is not None else "VIG_RTSP"
        usuario = os.environ.get(f"{prefijo}_USER", "")
        clave = os.environ.get(f"{prefijo}_PASSWORD", "")
        if not usuario or not clave:
            raise ValueError(f"Carga {prefijo}_USER y {prefijo}_PASSWORD para abrir RTSP.")
        acceso = f"{quote(usuario, safe='')}:{quote(clave, safe='')}"
        url = partes._replace(netloc=f"{acceso}@{partes.netloc}").geturl()
    return url, directo


def abrir_captura(url):
    try:
        captura = cv2.VideoCapture(
            url, cv2.CAP_FFMPEG,
            [cv2.CAP_PROP_OPEN_TIMEOUT_MSEC, 5000,
             cv2.CAP_PROP_READ_TIMEOUT_MSEC, 5000]
        )
    except cv2.error:
        raise RuntimeError("No se pudo abrir la fuente de vídeo.") from None
    if not captura.isOpened():
        captura.release()
        raise RuntimeError("No se pudo abrir la fuente de vídeo.")
    return captura


def conexiones(url, directo):
    espera = 1
    while True:
        try:
            captura = abrir_captura(url)
        except RuntimeError:
            if not directo:
                raise
            motivo = "RTSP no disponible"
        else:
            inicio = monotonic()
            try:
                yield captura
            finally:
                captura.release()
            if not directo:
                return
            if monotonic() - inicio >= 60:
                espera = 1
            motivo = "Flujo RTSP interrumpido"

        print(f"{motivo}. Reintentando en {espera} s.", flush=True)
        sleep(espera)
        espera = min(30, espera * 2)


def muestras(captura, fps, directo):
    fps_fuente = captura.get(cv2.CAP_PROP_FPS)
    if not isfinite(fps_fuente) or fps_fuente <= 0:
        fps_fuente = 30.0

    siguiente = 0.0
    inicio = monotonic()
    numero = 0
    while True:
        try:
            correcto, imagen = captura.read()
        except cv2.error:
            if directo:
                return
            raise RuntimeError("Error al leer la fuente de vídeo.") from None
        if not correcto:
            return
        tiempo = monotonic() - inicio if directo else numero / fps_fuente
        if tiempo >= siguiente:
            siguiente = (int(tiempo * fps) + 1) / fps
            yield numero, tiempo, imagen
        numero += 1


def imagen_movimiento(imagen, zona):
    if zona is not None:
        x, y, ancho, alto = zona
        filas, columnas = imagen.shape[:2]
        izquierda, superior = int(x * columnas), int(y * filas)
        derecha = max(izquierda + 1, round((x + ancho) * columnas))
        inferior = max(superior + 1, round((y + alto) * filas))
        imagen = imagen[superior:inferior, izquierda:derecha]
    reducida = cv2.resize(imagen, (160, 90), interpolation=cv2.INTER_AREA)
    gris = cv2.cvtColor(reducida, cv2.COLOR_BGR2GRAY)
    return cv2.GaussianBlur(gris, (5, 5), 0)


def detectar(fotogramas, umbral, zona, fps_movimiento=None):
    anterior = None
    siguiente = 0.0
    for numero, tiempo, imagen in fotogramas:
        if fps_movimiento is not None and tiempo < siguiente:
            yield numero, tiempo, imagen, None
            continue
        if fps_movimiento is not None:
            siguiente = tiempo + 1 / fps_movimiento
        actual = imagen_movimiento(imagen, zona)
        hay_movimiento = False
        if anterior is not None:
            diferencia = cv2.absdiff(actual, anterior)
            _, mascara = cv2.threshold(diferencia, 20, 255, cv2.THRESH_BINARY)
            hay_movimiento = cv2.countNonZero(mascara) / mascara.size >= umbral
        anterior = actual
        yield numero, tiempo, imagen, hay_movimiento


def intervalo(pendientes, primero, calma, maximo, con_tiempos=False):
    inicio = ultimo_movimiento = primero[1]
    for numero, tiempo, imagen, movimiento in chain((primero,), pendientes):
        if movimiento:
            ultimo_movimiento = tiempo
        yield (numero, tiempo, imagen) if con_tiempos else (numero, imagen)
        if (tiempo - inicio >= maximo
                or tiempo - inicio >= 5 and tiempo - ultimo_movimiento >= calma):
            return


def episodios(fotogramas, fps, umbral, calma, maximo, zona=None, con_tiempos=False,
              fps_movimiento=None):
    lecturas = detectar(fotogramas, umbral, zona, fps_movimiento)
    recientes = deque(maxlen=min(8, max(2, round(fps))))
    consecutivos = 0
    for numero, tiempo, imagen, movimiento in lecturas:
        if movimiento is not None:
            consecutivos = consecutivos + 1 if movimiento else 0
        if consecutivos < 2:
            recientes.append((numero, tiempo, imagen) if con_tiempos else (numero, imagen))
            continue

        anteriores = tuple(recientes)
        recientes.clear()
        consecutivos = 0
        fotogramas_evento = chain(
            anteriores,
            intervalo(lecturas, (numero, tiempo, imagen, movimiento), calma, maximo,
                      con_tiempos=con_tiempos)
        )
        yield imagen, fotogramas_evento
