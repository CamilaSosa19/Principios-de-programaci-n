"""Grafica la altura del maiz a traves de las mediciones por sustrato.

Ejecutar desde esta carpeta:
    python grafica_crecimiento_sustratos.py

Lee las hojas del Excel y guarda la figura en resultados_maiz/.
Cada panel corresponde a una concentracion de suelo donante. Cada linea
corresponde a un tipo y concentracion de frass. La linea muestra la media
y las barras muestran el error estandar entre plantas.
"""

from pathlib import Path
import math
import sys

# Prioriza las librerias instaladas dentro de este proyecto para evitar que
# otro paquete llamado PIL en el entorno de Python oculte la instalacion real.
CARPETA = Path(__file__).resolve().parent
sys.path.insert(0, str(CARPETA / ".python_packages"))

from PIL import Image, ImageDraw, ImageFont
import pandas as pd


ARCHIVO = CARPETA / "Experimentos_Maiz_Agave.xlsx"
SALIDA = CARPETA / "resultados_maiz" / "crecimiento_por_sustrato.png"


def preparar_datos():
    tratamientos = pd.read_excel(ARCHIVO, sheet_name="01_Tratamientos")
    crecimiento = pd.read_excel(ARCHIVO, sheet_name="03_Maiz_Growth")

    columnas_tratamiento = [
        "Planta",
        "Concentración Suelo Donante %",
        "Frass MSN",
        "Concentración Frass %",
        "R1", "R2", "R3", "R4", "R5", "R6",
    ]
    faltantes = set(columnas_tratamiento) - set(tratamientos.columns)
    if faltantes:
        raise ValueError(f"Faltan columnas en 01_Tratamientos: {sorted(faltantes)}")

    # Los IDs de cada planta estan distribuidos entre las columnas R1...R6.
    tratamientos = tratamientos[columnas_tratamiento].melt(
        id_vars=columnas_tratamiento[:4],
        value_vars=columnas_tratamiento[4:],
        var_name="Replica",
        value_name="ID",
    ).dropna(subset=["ID"])
    tratamientos = tratamientos[
        tratamientos["Planta"].astype(str).str.contains(r"ma[ií]z", case=False, regex=True)
    ]
    if tratamientos["ID"].duplicated().any():
        raise ValueError("Hay IDs de planta duplicados en la tabla de tratamientos.")

    mediciones = [
        columna for columna in crecimiento.columns
        if columna.startswith("M")
        and columna.endswith("_height_cm")
        and crecimiento[columna].notna().any()
    ]
    mediciones.sort(key=lambda columna: int(columna.split("_")[0][1:]))
    if not mediciones:
        raise ValueError("No se encontraron columnas M*_height_cm.")

    # Convierte M1...M6 a formato largo y descarta mediciones vacias.
    alturas = crecimiento[["ID", *mediciones]].melt(
        id_vars="ID", value_vars=mediciones,
        var_name="Columna", value_name="Altura_cm",
    ).dropna(subset=["Altura_cm"])
    alturas["Medicion"] = alturas["Columna"].str.extract(r"^(M\d+)")

    datos = alturas.merge(
        tratamientos.drop(columns="Replica"),
        on="ID", how="left", validate="many_to_one",
    )
    sin_sustrato = datos["Frass MSN"].isna().sum()
    if sin_sustrato:
        raise ValueError(f"{sin_sustrato} mediciones no encontraron su sustrato por ID.")
    datos["Sustrato"] = (
        datos["Frass MSN"].astype(str)
        + " - "
        + datos["Concentración Frass %"].map(lambda valor: f"{valor:g}% frass")
    )
    return datos, mediciones


def main():
    datos, columnas_medicion = preparar_datos()
    resumen = (
        datos.groupby(
            ["Concentración Suelo Donante %", "Sustrato", "Medicion"],
            observed=True,
        )["Altura_cm"]
        .agg(media="mean", desviacion="std", n="count")
        .reset_index()
    )
    resumen["error_estandar"] = resumen["desviacion"] / resumen["n"].pow(0.5)

    concentraciones = sorted(datos["Concentración Suelo Donante %"].dropna().unique())
    ncols = 2
    nrows = math.ceil(len(concentraciones) / ncols)
    mediciones = [columna.split("_")[0] for columna in columnas_medicion]
    SALIDA.parent.mkdir(parents=True, exist_ok=True)
    # Paleta compatible con Pillow; no requiere importar pyplot ni configurar Agg.
    colores = [
        "#1f77b4", "#aec7e8", "#ff7f0e", "#ffbb78", "#2ca02c",
        "#98df8a", "#d62728", "#ff9896", "#9467bd", "#c5b0d5",
        "#8c564b", "#c49c94", "#e377c2", "#f7b6d2", "#7f7f7f",
        "#c7c7c7", "#bcbd22", "#dbdb8d", "#17becf", "#9edae5",
    ]
    ancho_panel, alto_panel = 1500, 700
    margen = 30
    lienzo = Image.new(
        "RGB", (ncols * ancho_panel + margen, nrows * alto_panel + margen), "white"
    )
    dibujo = ImageDraw.Draw(lienzo)

    try:
        fuente = ImageFont.truetype("arial.ttf", 17)
        fuente_chica = ImageFont.truetype("arial.ttf", 14)
        fuente_titulo = ImageFont.truetype("arial.ttf", 23)
        fuente_general = ImageFont.truetype("arial.ttf", 30)
    except OSError:
        fuente = ImageFont.load_default()
        fuente_chica = ImageFont.load_default()
        fuente_titulo = ImageFont.load_default()
        fuente_general = ImageFont.load_default()

    maximo = resumen["media"].max() + resumen["error_estandar"].fillna(0).max()
    y_max = max(10, math.ceil(maximo / 10) * 10)
    dibujo.text(
        (margen, 12), "Crecimiento del maíz: M1 a M5 por sustrato",
        fill="black", font=fuente_general,
    )

    for indice, concentracion in enumerate(concentraciones):
        panel = resumen[resumen["Concentración Suelo Donante %"] == concentracion]
        sustratos = sorted(panel["Sustrato"].unique())
        base_x = margen + (indice % ncols) * ancho_panel
        base_y = 65 + (indice // ncols) * alto_panel
        # Area de datos y leyenda dentro de cada panel.
        x0, y0 = base_x + 80, base_y + 65
        x1, y1 = base_x + 1000, base_y + 600
        plot_w, plot_h = x1 - x0, y1 - y0
        dibujo.text(
            (base_x + 80, base_y + 12),
            f"Suelo donante: {concentracion:g}%",
            fill="black", font=fuente_titulo,
        )

        for marca in range(0, y_max + 1, 10):
            y = y1 - (marca / y_max) * plot_h
            dibujo.line((x0, y, x1, y), fill="#dddddd", width=1)
            dibujo.text((base_x + 28, y - 9), str(marca), fill="#333333", font=fuente_chica)
        dibujo.line((x0, y0, x0, y1), fill="#333333", width=2)
        dibujo.line((x0, y1, x1, y1), fill="#333333", width=2)

        posiciones_x = {
            medicion: x0 + i * plot_w / max(1, len(mediciones) - 1)
            for i, medicion in enumerate(mediciones)
        }
        for medicion, x in posiciones_x.items():
            dibujo.text((x - 12, y1 + 10), medicion, fill="#333333", font=fuente_chica)
        dibujo.text((x0 + plot_w / 2 - 35, y1 + 38), "Medición", fill="black", font=fuente)
        dibujo.text((base_x + 6, base_y + 310), "Altura (cm)", fill="black", font=fuente)

        for color_idx, sustrato in enumerate(sustratos):
            linea = panel[panel["Sustrato"] == sustrato].set_index("Medicion").reindex(mediciones)
            color = colores[color_idx % len(colores)]
            puntos = []
            for medicion in mediciones:
                media = linea.loc[medicion, "media"]
                if pd.isna(media):
                    continue
                x = posiciones_x[medicion]
                y = y1 - (media / y_max) * plot_h
                puntos.append((x, y))
                error = linea.loc[medicion, "error_estandar"]
                if pd.notna(error):
                    y_sup = y1 - (min(y_max, media + error) / y_max) * plot_h
                    y_inf = y1 - (max(0, media - error) / y_max) * plot_h
                    dibujo.line((x, y_sup, x, y_inf), fill=color, width=2)
                    dibujo.line((x - 5, y_sup, x + 5, y_sup), fill=color, width=2)
                    dibujo.line((x - 5, y_inf, x + 5, y_inf), fill=color, width=2)
            if len(puntos) > 1:
                dibujo.line(puntos, fill=color, width=3)
            for x, y in puntos:
                dibujo.ellipse((x - 5, y - 5, x + 5, y + 5), fill=color, outline=color)

            # Leyenda a la derecha de cada panel.
            leyenda_y = base_y + 65 + color_idx * 27
            leyenda_x = base_x + 1040
            dibujo.line((leyenda_x, leyenda_y + 8, leyenda_x + 27, leyenda_y + 8), fill=color, width=3)
            dibujo.ellipse((leyenda_x + 10, leyenda_y + 3, leyenda_x + 20, leyenda_y + 13), fill=color)
            dibujo.text((leyenda_x + 36, leyenda_y), sustrato, fill="#222222", font=fuente_chica)

    lienzo.save(SALIDA, format="PNG")

    print(f"Mediciones incluidas: {', '.join(mediciones)}")
    print(f"Plantas incluidas: {datos['ID'].nunique()}")
    print(f"Figura guardada en: {SALIDA}")


if __name__ == "__main__":
    main()
