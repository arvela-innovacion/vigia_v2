from pathlib import Path
from datetime import datetime
import sqlite3
import cv2
from ultralytics import YOLO

BASE = Path.home() / "vigilancia"
VIDEO = BASE / "videos" / "trafico_prueba.mp4"
MODELO = BASE / "modelos" / "yolo26n_ncnn_model"
SALIDA = BASE / "pruebas" / "video_track"
BASE_DATOS = BASE / "vigilancia.db"

SALIDA.mkdir(parents=True, exist_ok=True)

print("Cargando YOLO26n NCNN...")
modelo = YOLO(str(MODELO))

conexion = sqlite3.connect(BASE_DATOS)
conexion.execute("PRAGMA foreign_keys = ON")

cap = cv2.VideoCapture(str(VIDEO))
if not cap.isOpened():
    conexion.close()
    raise RuntimeError(f"No se puede abrir el vídeo: {VIDEO}")

fps = cap.get(cv2.CAP_PROP_FPS)
total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
paso = max(1, round(fps / 5))

print(f"Vídeo: {total} fotogramas, {fps:.1f} FPS")
print(f"Seguimiento: aproximadamente 5 fotogramas por segundo")

fotograma_num = 0
eventos = 0
tracks = set()

try:
    while True:
        correcto, fotograma = cap.read()
        if not correcto:
            break

        if fotograma_num % paso == 0:
            segundo = fotograma_num / fps

            resultado = modelo.track(
                source=fotograma,
                persist=True,
                tracker="bytetrack.yaml",
                imgsz=640,
                device="cpu",
                verbose=False
            )[0]

            if resultado.boxes is not None and len(resultado.boxes):
                anotado = resultado.plot()
                evidencia = SALIDA / f"fotograma_{fotograma_num:04d}.jpg"
                cv2.imwrite(str(evidencia), anotado)

                for caja in resultado.boxes:
                    clase_id = int(caja.cls[0])
                    confianza = float(caja.conf[0])
                    nombre = resultado.names[clase_id]

                    track_id = None
                    if resultado.boxes.id is not None:
                        track_id = int(caja.id[0])
                        tracks.add(track_id)

                    fecha = datetime.now().astimezone().isoformat(
                        timespec="seconds"
                    )

                    conexion.execute(
                        """
                        INSERT INTO eventos (
                            fecha_hora, tipo_objeto, confianza_yolo,
                            imagen_evidencia, track_id
                        ) VALUES (?, ?, ?, ?, ?)
                        """,
                        (
                            fecha, nombre, confianza,
                            str(evidencia), track_id
                        )
                    )
                    eventos += 1

                    print(
                        f"{segundo:5.1f}s | {nombre:15s} | "
                        f"confianza {confianza:.1%} | "
                        f"track_id={track_id}"
                    )

                conexion.commit()

        fotograma_num += 1

finally:
    cap.release()
    conexion.close()

print("\nSeguimiento terminado.")
print(f"Detecciones registradas: {eventos}")
print(f"Identificadores temporales distintos: {len(tracks)}")
print(f"Evidencias: {SALIDA}")
