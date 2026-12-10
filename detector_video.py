from pathlib import Path
import cv2
from ultralytics import YOLO

BASE = Path.home() / "vigilancia"
VIDEO = BASE / "videos" / "trafico_prueba.mp4"
MODELO = BASE / "modelos" / "yolo26n_ncnn_model"
SALIDA = BASE / "pruebas" / "video"
INTERVALO = 1  # Un fotograma por segundo

SALIDA.mkdir(parents=True, exist_ok=True)

print("Cargando modelo YOLO26n NCNN...")
modelo = YOLO(str(MODELO))

cap = cv2.VideoCapture(str(VIDEO))

if not cap.isOpened():
    raise RuntimeError(f"No se puede abrir el vídeo: {VIDEO}")

fps = cap.get(cv2.CAP_PROP_FPS)
total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
duracion = total / fps

print(f"Vídeo: {total} fotogramas, {fps:.1f} FPS, {duracion:.2f} segundos")
print(f"Analizando un fotograma cada {INTERVALO} segundo(s)...")

for segundo in range(0, int(duracion) + 1, INTERVALO):
    cap.set(cv2.CAP_PROP_POS_MSEC, segundo * 1000)
    correcto, fotograma = cap.read()

    if not correcto:
        continue

    resultados = modelo.predict(
        source=fotograma,
        imgsz=640,
        device="cpu",
        verbose=False
    )

    resultado = resultados[0]
    anotado = resultado.plot()

    archivo = SALIDA / f"fotograma_{segundo:03d}s.jpg"
    cv2.imwrite(str(archivo), anotado)

    print(f"\nSegundo {segundo}:")

    if resultado.boxes is None or len(resultado.boxes) == 0:
        print("  Sin objetos detectados")
        continue

    for caja in resultado.boxes:
        clase_id = int(caja.cls[0])
        confianza = float(caja.conf[0])
        nombre = resultado.names[clase_id]
        print(f"  {nombre}: {confianza:.1%}")

cap.release()

print(f"\nAnálisis terminado. Imágenes guardadas en: {SALIDA}")
