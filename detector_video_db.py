from pathlib import Path
from datetime import datetime
import cv2
from ultralytics import YOLO
from base_datos import BaseDatos

BASE = Path.home() / "vigilancia"
VIDEO = BASE / "videos" / "trafico_prueba.mp4"
MODELO = BASE / "modelos" / "yolo26n_ncnn_model"
SALIDA = BASE / "pruebas" / "video_db"
INTERVALO = 1

SALIDA.mkdir(parents=True, exist_ok=True)

print("Cargando YOLO26n NCNN...")
modelo = YOLO(str(MODELO))
bd = BaseDatos()
cap = cv2.VideoCapture(str(VIDEO))

if not cap.isOpened():
    bd.cerrar()
    raise RuntimeError(f"No se puede abrir el vídeo: {VIDEO}")

fps = cap.get(cv2.CAP_PROP_FPS)
total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
duracion = total / fps

print(f"Vídeo: {total} fotogramas, {fps:.1f} FPS")
print("Iniciando detección y registro en SQLite...")

eventos_guardados = 0

try:
    for segundo in range(0, int(duracion) + 1, INTERVALO):
        cap.set(cv2.CAP_PROP_POS_MSEC, segundo * 1000)
        correcto, fotograma = cap.read()

        if not correcto:
            continue

        resultado = modelo.predict(
            source=fotograma,
            imgsz=640,
            device="cpu",
            verbose=False
        )[0]

        if resultado.boxes is None or len(resultado.boxes) == 0:
            print(f"Segundo {segundo}: sin detecciones")
            continue

        anotado = resultado.plot()
        evidencia = SALIDA / f"fotograma_{segundo:03d}s.jpg"
        cv2.imwrite(str(evidencia), anotado)

        print(f"\nSegundo {segundo}:")

        for caja in resultado.boxes:
            clase_id = int(caja.cls[0])
            confianza = float(caja.conf[0])
            nombre = resultado.names[clase_id]

            fecha_hora = datetime.now().astimezone().isoformat(
                timespec="seconds"
            )

            evento_id = bd.guardar_evento(
                fecha_hora,
                nombre,
                confianza,
                evidencia
            )

            eventos_guardados += 1
            print(
                f"  Evento {evento_id}: {nombre} "
                f"({confianza:.1%})"
            )

finally:
    cap.release()
    bd.cerrar()

print(f"\nTerminado. Eventos guardados: {eventos_guardados}")
print(f"Evidencias: {SALIDA}")
