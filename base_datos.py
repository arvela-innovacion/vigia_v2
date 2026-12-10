import sqlite3
from pathlib import Path


BASE = Path.home() / "vigilancia"
BASE_DATOS = BASE / "vigilancia.db"


class BaseDatos:

    def __init__(self):
        self.conexion = sqlite3.connect(BASE_DATOS)
        self.conexion.execute("PRAGMA foreign_keys = ON")

    def guardar_evento(
        self,
        fecha_hora,
        tipo_objeto,
        confianza_yolo,
        imagen_evidencia
    ):
        cursor = self.conexion.execute(
            """
            INSERT INTO eventos (
                fecha_hora,
                tipo_objeto,
                confianza_yolo,
                imagen_evidencia
            )
            VALUES (?, ?, ?, ?)
            """,
            (
                fecha_hora,
                tipo_objeto,
                confianza_yolo,
                str(imagen_evidencia)
            )
        )

        self.conexion.commit()
        return cursor.lastrowid

    def guardar_lectura(
        self,
        evento_id,
        evaluacion
    ):
        self.conexion.execute(
            """
            INSERT INTO lecturas_ocr (
                evento_id,
                texto_original,
                texto_normalizado,
                categoria,
                confianza_ocr,
                motivo
            )
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                evento_id,
                evaluacion.get("texto_original"),
                evaluacion.get("texto_normalizado"),
                evaluacion["categoria"],
                evaluacion.get("confianza"),
                evaluacion.get("motivo")
            )
        )

        self.conexion.commit()

    def cerrar(self):
        self.conexion.close()
