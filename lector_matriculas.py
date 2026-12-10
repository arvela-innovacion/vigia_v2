import argparse
import json
import statistics
from rapidocr_onnxruntime import RapidOCR


class LectorMatriculas:
    def __init__(self):
        self.ocr = RapidOCR()

    def leer(self, imagen):
        resultado, tiempos = self.ocr(imagen)

        detecciones = []

        for elemento in resultado or []:
            caja, texto, confianza = elemento[:3]

            xs = [p[0] for p in caja]
            ys = [p[1] for p in caja]

            detecciones.append({
                "texto": str(texto).strip(),
                "confianza": float(confianza),
                "caja": caja,
                "x": min(xs),
                "centro_y": sum(ys) / len(ys),
                "altura": max(ys) - min(ys)
            })

        lineas = []

        if detecciones:
            altura_media = statistics.median(
                d["altura"] for d in detecciones
            )
            tolerancia = max(12, altura_media * 0.55)

            for d in sorted(detecciones, key=lambda x: x["centro_y"]):
                fila = min(
                    lineas,
                    key=lambda f: abs(
                        d["centro_y"] -
                        statistics.mean(x["centro_y"] for x in f)
                    ),
                    default=None
                )

                if fila is not None and abs(
                    d["centro_y"] -
                    statistics.mean(x["centro_y"] for x in fila)
                ) <= tolerancia:
                    fila.append(d)
                else:
                    lineas.append([d])

        lineas.sort(
            key=lambda f: statistics.mean(x["centro_y"] for x in f)
        )

        salida_lineas = []

        for fila in lineas:
            fila.sort(key=lambda x: x["x"])

            texto = "".join(x["texto"] for x in fila).strip()
            confianza = statistics.mean(
                x["confianza"] for x in fila
            )

            salida_lineas.append({
                "texto": texto,
                "confianza": round(confianza, 4)
            })

        tiempos = tiempos or []

        return {
            "imagen": imagen,
            "texto": "\n".join(x["texto"] for x in salida_lineas),
            "lineas": salida_lineas,
            "detecciones": [
                {
                    "texto": d["texto"],
                    "confianza": round(d["confianza"], 4),
                    "caja": d["caja"],
                    "evaluacion": self.evaluar_texto(
                        d["texto"],
                        d["confianza"]
                    )
                }
                for d in detecciones
            ],
            "tiempos_segundos": {
                "deteccion": tiempos[0] if len(tiempos) > 0 else None,
                "clasificacion": tiempos[1] if len(tiempos) > 1 else None,
                "reconocimiento": tiempos[2] if len(tiempos) > 2 else None,
                "total": sum(tiempos)
            }
        }

    def evaluar_texto(self, texto, confianza):
        import re

        texto_original = str(texto).strip()
        normalizado = re.sub(r"[^A-Z0-9]", "", texto_original.upper())

        if not normalizado:
            return {
                "categoria": "poco_probable",
                "motivo": "Sin caracteres reconocibles"
            }

        longitud = len(normalizado)
        letras = sum(c.isalpha() for c in normalizado)
        numeros = sum(c.isdigit() for c in normalizado)

        if longitud < 4 or longitud > 12:
            categoria = "poco_probable"
            motivo = "Longitud poco habitual"

        elif letras == 0 or numeros == 0:
            categoria = "dudosa"
            motivo = "Solo contiene letras o números"

        elif confianza < 0.50:
            categoria = "dudosa"
            motivo = "Confianza OCR baja"

        elif confianza >= 0.70:
            categoria = "candidata"
            motivo = "Longitud, composición y confianza compatibles"

        else:
            categoria = "dudosa"
            motivo = "Confianza OCR moderada"

        return {
            "texto_original": texto_original,
            "texto_normalizado": normalizado,
            "categoria": categoria,
            "confianza": round(float(confianza), 4),
            "motivo": motivo
        }

if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Lector OCR universal de matrículas"
    )
    parser.add_argument("imagen", help="Ruta de la imagen")
    args = parser.parse_args()

    lector = LectorMatriculas()
    resultado = lector.leer(args.imagen)

    print(json.dumps(resultado, indent=2, ensure_ascii=False))
