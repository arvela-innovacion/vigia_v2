import argparse
import json
import subprocess
from datetime import datetime
from pathlib import Path

import cv2
from ultralytics import YOLO

from base_datos import BaseDatos


BASE = Path.home() / "vigilancia"
MODELO = BASE / "modelos" / "yolo26n_ncnn_model"
OCR_PYTHON = BASE / ".venv-ocr" / "bin" / "python"
SERVICIO_OCR = BASE / "servicio_ocr.py"

CLASES_VEHICULOS = {2, 3, 5, 7}


def main():
    parser = argparse.ArgumentParser(
        description="Detector de vehículos integrado con OCR y SQLite"
    )
    parser.add_argument("imagen", help="Imagen que se va a analizar")
    args = parser.parse_args()

    imagen_path = Path(args.imagen).expanduser()
    imagen = cv2.imread(str(imagen_path))

    if imagen is None:
        raise SystemExit(f"No se puede abrir la imagen: {imagen_path}")

    salida = BASE / "pruebas" / "integracion"
    salida.mkdir(parents=True, exist_ok=True)

    print("Cargando YOLO...")
    modelo = YOLO(str(MODELO))

    print("Conectando con SQLite...")
    db = BaseDatos()

    print("Iniciando servicio OCR...")
    ocr = None

    try:
        ocr = subprocess.Popen(
            [str(OCR_PYTHON), str(SERVICIO_OCR)],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            text=True
        )

        resultados = modelo.predict(
            source=imagen,
            imgsz=640,
            device="cpu",
            verbose=False
        )

        numero = 0

        for resultado in resultados:
            for caja in resultado.boxes:
                clase = int(caja.cls[0].item())

                if clase not in CLASES_VEHICULOS:
                    continue

                confianza = float(caja.conf[0].item())

                x1, y1, x2, y2 = map(
                    int, caja.xyxy[0].tolist()
                )

                alto, ancho = imagen.shape[:2]

                x1 = max(0, min(x1, ancho))
                x2 = max(0, min(x2, ancho))
                y1 = max(0, min(y1, alto))
                y2 = max(0, min(y2, alto))

                recorte = imagen[y1:y2, x1:x2]

                if recorte.size == 0:
                    continue

                numero += 1
                nombre = modelo.names[clase]
                archivo = salida / f"vehiculo_{numero:02d}.jpg"

                if not cv2.imwrite(str(archivo), recorte):
                    print(f"Error al guardar {archivo}")
                    continue

                evento_id = db.guardar_evento(
                    datetime.now().astimezone().isoformat(),
                    nombre,
                    confianza,
                    archivo
                )

                print(
                    f"\nVehículo {numero}: {nombre} "
                    f"(confianza YOLO: {confianza:.3f})"
                )
                print(f"Evento guardado en SQLite: {evento_id}")

                solicitud = json.dumps({
                    "imagen": str(archivo)
                })

                ocr.stdin.write(solicitud + "\n")
                ocr.stdin.flush()

                respuesta = ocr.stdout.readline()

                if not respuesta:
                    print("Error: el servicio OCR no respondió.")
                    continue

                datos = json.loads(respuesta)

                if "error" in datos:
                    print("Error OCR:", datos["error"])
                    continue

                print("Texto OCR:", datos["texto"] or "(sin texto)")

                for deteccion in datos["detecciones"]:
                    evaluacion = deteccion["evaluacion"]

                    db.guardar_lectura(
                        evento_id,
                        evaluacion
                    )

                    print(
                        "  -", deteccion["texto"],
                        "| confianza:", deteccion["confianza"],
                        "| categoría:", evaluacion["categoria"],
                        "| guardada en SQLite"
                    )

        if numero == 0:
            print("No se han detectado vehículos.")

        print(f"\nRecortes guardados en: {salida}")
        print("Eventos y lecturas almacenados en SQLite.")

    finally:
        if ocr is not None:
            if ocr.stdin:
                ocr.stdin.close()
            ocr.wait()

        db.cerrar()


if __name__ == "__main__":
    main()
