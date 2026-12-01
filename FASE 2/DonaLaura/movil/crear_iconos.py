# ==========================================================
# AGRICOLIX - ICONOS DE LA APP ANDROID
# Herramienta de desarrollo: toma el mismo dibujo del ícono de
# Agricolix.exe (launcher/crear_icono.py) y genera los íconos y la
# pantalla de carga de Android en movil/recursos/res. generar_apk.ps1
# los copia al proyecto. Solo hace falta volver a ejecutarla si cambia
# el diseño del ícono.
# Uso: python crear_iconos.py   (requiere Pillow: pip install pillow)
# ==========================================================
import sys
from pathlib import Path

from PIL import Image, ImageDraw

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI.parent / "launcher"))
from crear_icono import VERDE, dibujar  # noqa: E402

SALIDA = AQUI / "recursos" / "res"
FONDO_CARGA = (243, 246, 239, 255)  # mismo color de la pantalla de inicio de la app
DENSIDADES = {"mdpi": 1.0, "hdpi": 1.5, "xhdpi": 2.0, "xxhdpi": 3.0, "xxxhdpi": 4.0}


def guardar(imagen, carpeta, nombre):
    destino = SALIDA / carpeta
    destino.mkdir(parents=True, exist_ok=True)
    imagen.save(destino / nombre)


def redimensionar(imagen, lado):
    return imagen.resize((lado, lado), Image.LANCZOS)


def circular(base):
    """Ícono redondo: el dibujo sobre un círculo verde."""
    fondo = Image.new("RGBA", base.size, VERDE)
    fondo.alpha_composite(base)
    mascara = Image.new("L", base.size, 0)
    ImageDraw.Draw(mascara).ellipse((0, 0, base.size[0] - 1, base.size[1] - 1), fill=255)
    fondo.putalpha(mascara)
    return fondo


def en_lienzo(base, lado, proporcion):
    """El dibujo centrado en un lienzo transparente, ocupando 'proporcion' del ancho."""
    lienzo = Image.new("RGBA", (lado, lado), (0, 0, 0, 0))
    ancho = round(lado * proporcion)
    lienzo.alpha_composite(redimensionar(base, ancho), ((lado - ancho) // 2, (lado - ancho) // 2))
    return lienzo


def pantalla_de_carga(base, ancho, alto):
    imagen = Image.new("RGBA", (ancho, alto), FONDO_CARGA)
    lado = round(min(ancho, alto) * 0.3)
    imagen.alpha_composite(redimensionar(base, lado), ((ancho - lado) // 2, (alto - lado) // 2))
    return imagen.convert("RGB")


if __name__ == "__main__":
    base = dibujar()
    redonda = circular(base)
    for densidad, escala in DENSIDADES.items():
        carpeta = f"mipmap-{densidad}"
        guardar(redimensionar(base, round(48 * escala)), carpeta, "ic_launcher.png")
        guardar(redimensionar(redonda, round(48 * escala)), carpeta, "ic_launcher_round.png")
        # Ícono adaptable (Android 8+): lienzo de 108 dp; el dibujo ocupa el 80 % para quedar
        # dentro de la zona segura que no recorta la máscara del sistema.
        guardar(en_lienzo(base, round(108 * escala), 0.8), carpeta, "ic_launcher_foreground.png")
    # Pantalla de carga (vertical y horizontal) en cada densidad.
    for densidad, escala in DENSIDADES.items():
        ancho, alto = round(320 * escala), round(480 * escala)
        if densidad == "mdpi":
            guardar(pantalla_de_carga(base, ancho, alto), "drawable-port-mdpi", "splash.png")
            guardar(pantalla_de_carga(base, alto, ancho), "drawable-land-mdpi", "splash.png")
        else:
            guardar(pantalla_de_carga(base, ancho, alto), f"drawable-port-{densidad}", "splash.png")
            guardar(pantalla_de_carga(base, alto, ancho), f"drawable-land-{densidad}", "splash.png")
    guardar(pantalla_de_carga(base, 320, 480), "drawable", "splash.png")
    # Fondo del ícono adaptable: el verde del ícono.
    (SALIDA / "values").mkdir(parents=True, exist_ok=True)
    (SALIDA / "values" / "ic_launcher_background.xml").write_text(
        '<?xml version="1.0" encoding="utf-8"?>\n<resources>\n    <color name="ic_launcher_background">#%02X%02X%02X</color>\n</resources>\n' % VERDE[:3],
        encoding="utf-8")
    print("Listo:", SALIDA)
