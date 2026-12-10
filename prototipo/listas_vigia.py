#!/usr/bin/env python3
"""Comparación de referencias locales y clasificación de lecturas OCR."""

import csv
import json
from math import isfinite
from pathlib import Path
import re
import subprocess

PROYECTO = Path.home() / "vigilancia"
RAIZ = PROYECTO / "listas"
EXTENSIONES = {".jpg", ".jpeg", ".png", ".webp", ".bmp"}
ESCALAS = tuple(2 ** (paso / 8) for paso in range(-8, 9))


def normalizar(texto):
    return re.sub(r"[^A-Z0-9]", "", texto.upper())


def cargar_listas():
    personajes = []
    matriculas = {}
    for lista in ("blanca", "negra"):
        carpeta = RAIZ / f"lista_{lista}"
        for imagen in sorted(carpeta.iterdir()):
            if imagen.is_file() and imagen.suffix.lower() in EXTENSIONES:
                personajes.append({
                    "nombre": imagen.stem,
                    "lista": lista,
                    "referencia": imagen,
                })

        archivo = carpeta / "matriculas.csv"
        if not archivo.is_file():
            continue
        with archivo.open(encoding="utf-8-sig", newline="") as contenido:
            lector = csv.DictReader(contenido)
            if lector.fieldnames != ["matricula", "nombre"]:
                raise ValueError(f"{lista}/matriculas.csv debe empezar por matricula,nombre.")
            for fila in lector:
                clave = normalizar(fila["matricula"] or "")
                nombre = (fila["nombre"] or "").strip()
                if not clave or not nombre:
                    raise ValueError(f"Falta matrícula o nombre en la lista {lista}.")
                if clave in matriculas:
                    raise ValueError(f"La matrícula {clave} figura más de una vez.")
                matriculas[clave] = {"nombre": nombre, "lista": lista, "matricula": clave}
    return personajes, matriculas


def buscar_personaje(escena, referencias):
    import cv2

    def leer(ruta):
        foto = cv2.imread(str(ruta), cv2.IMREAD_GRAYSCALE)
        if foto is None:
            raise ValueError(f"No se pudo abrir la imagen {ruta.name}.")
        return foto

    escena = cv2.cvtColor(escena, cv2.COLOR_BGR2GRAY)
    escala_escena = min(1, 1280 / max(escena.shape))
    if escala_escena < 1:
        escena = cv2.resize(
            escena, (max(1, round(escena.shape[1] * escala_escena)),
                     max(1, round(escena.shape[0] * escala_escena))),
            interpolation=cv2.INTER_AREA,
        )
    resultados = []
    for fila in referencias:
        patron = leer(fila["referencia"])
        if patron.std() < 5:
            raise ValueError("La imagen de referencia necesita contraste.")
        alto, ancho = patron.shape
        mejor = -1.0
        for escala in ESCALAS:
            factor = escala * escala_escena
            ancho_escalado = round(ancho * factor)
            alto_escalado = round(alto * factor)
            if not (16 <= alto_escalado <= escena.shape[0]
                    and 16 <= ancho_escalado <= escena.shape[1]):
                continue
            referencia = cv2.resize(
                patron, (ancho_escalado, alto_escalado),
                interpolation=cv2.INTER_AREA if factor < 1 else cv2.INTER_LINEAR,
            )
            respuesta = cv2.matchTemplate(escena, referencia, cv2.TM_CCOEFF_NORMED)
            puntuacion = cv2.minMaxLoc(respuesta)[1]
            if isfinite(puntuacion):
                mejor = max(mejor, puntuacion)
        resultados.append((mejor, fila))
    resultados.sort(key=lambda item: item[0], reverse=True)
    if not resultados or resultados[0][0] < 0.88:
        return None
    if len(resultados) > 1 and resultados[0][0] - resultados[1][0] < 0.05:
        print("Varias referencias visuales tienen una puntuación parecida.")
        return None
    puntuacion, fila = resultados[0]
    return fila, puntuacion


def leer_matricula(imagen):
    worker = PROYECTO / "prototipo" / "ocr_worker.py"
    python = PROYECTO / ".venv-ocr" / "bin" / "python"
    respuesta = subprocess.run(
        [str(python), str(worker)],
        input=json.dumps({"imagen": str(imagen.resolve())}) + "\n",
        text=True, capture_output=True, timeout=60, check=True,
    )
    for linea in reversed(respuesta.stdout.splitlines()):
        try:
            datos = json.loads(linea)
        except json.JSONDecodeError:
            continue
        if isinstance(datos, dict) and "lecturas" in datos:
            break
    else:
        raise ValueError("El worker OCR no devolvió lecturas válidas.")

    lecturas = {}
    for lectura in datos["lecturas"]:
        texto = normalizar(lectura["texto"])
        confianza = float(lectura["confianza"])
        if texto and 0 <= confianza <= 1:
            lecturas[texto] = max(confianza, lecturas.get(texto, 0.0))
    print("Lecturas candidatas:", ", ".join(sorted(lecturas)) or "ninguna")
    return lecturas


def lecturas_consenso(consensos):
    lecturas = {}
    for consenso in consensos:
        texto = normalizar(consenso["texto_candidato"])
        confianza = float(consenso["confianza_media"])
        if texto and 0 <= confianza <= 1:
            lecturas[texto] = max(confianza, lecturas.get(texto, 0.0))
    return lecturas


def resultado_personaje(imagen, referencias):
    candidato = buscar_personaje(imagen, referencias)
    if candidato is None:
        return "Imagen: sin coincidencia visual clara en las listas."
    fila, similitud = candidato
    return (
        f"Posible coincidencia visual: {fila['nombre']} · lista {fila['lista']}\n"
        f"Similitud visual: {similitud:.1%}"
    )


def resultado_vehiculo(lecturas, matriculas):
    if not lecturas:
        return "Matrícula: sin lectura OCR."
    resultados = []
    for texto, confianza in sorted(lecturas.items(), key=lambda item: -item[1]):
        detalle = f"Matrícula leída: {texto} · confianza OCR {confianza:.1%}"
        fila = matriculas.get(texto)
        if fila is None:
            detalle += " · fuera de las listas"
        else:
            detalle += f"\nCoincidencia en lista {fila['lista']}: {fila['nombre']}"
        resultados.append(detalle)
    return "\n".join(resultados)
