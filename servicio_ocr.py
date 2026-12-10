import json
import sys
from lector_matriculas import LectorMatriculas


def main():
    lector = LectorMatriculas()

    for linea in sys.stdin:
        try:
            solicitud = json.loads(linea)
            imagen = solicitud["imagen"]
            resultado = lector.leer(imagen)

            print(
                json.dumps(resultado, ensure_ascii=False),
                flush=True
            )

        except Exception as error:
            print(
                json.dumps({"error": str(error)}, ensure_ascii=False),
                flush=True
            )


if __name__ == "__main__":
    main()
