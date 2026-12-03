# ==========================================================
# AGRICOLIX - CARGA INICIAL DE PLANILLAS
# Lee las planillas guardadas en planillas_iniciales/ y arma el lote
# que la importación normal guarda: trabajadores, jornadas, labores,
# sectores, producción y tarifas semanales. Solo sirve con el
# sistema vacío y exige la clave de desarrollador.
# ==========================================================
from datetime import date, timedelta
from pathlib import Path
import zlib

from database import conectar_bd
from importacion_inteligente import analizar_trabajadores, clave_nombre
from importador import leer_planilla

CARPETA_PLANILLAS = Path(__file__).resolve().parent / "planillas_iniciales"
SECTORES = [f"Sector {n}" for n in (401, 402, 403, 404, 405, 406, 407, 408, 409, 411)]
HORAS_POR_DIA = 8
LABOR = "Cosecha"

# Precio por kilo de cada semana (lunes), según las planillas.
TARIFAS = {
    date(2026, 3, 23): 325,
    date(2026, 7, 27): 55,
    date(2026, 8, 3): 60,
    date(2026, 8, 10): 60,
    date(2026, 8, 17): 75,
    date(2026, 8, 24): 75,
    date(2026, 8, 31): 75,
    date(2026, 9, 7): 80,
    date(2026, 9, 14): 80,
    date(2026, 9, 21): 80,
    date(2026, 9, 28): 80,
}


def esta_vacio() -> bool:
    """La carga solo se permite si todavía no hay trabajadores ni producción."""
    with conectar_bd() as conexion:
        trabajadores = conexion.execute("SELECT COUNT(*) FROM trabajadores").fetchone()[0]
        produccion = conexion.execute("SELECT COUNT(*) FROM produccion").fetchone()[0]
    return trabajadores == 0 and produccion == 0


def leer_planillas():
    """Registros de todas las planillas, en orden cronológico."""
    registros = []
    for archivo in sorted(CARPETA_PLANILLAS.glob("*.xlsx")):
        registros.extend(leer_planilla(archivo.read_bytes(), archivo.name))
    registros.sort(key=lambda r: (r["fecha"], r["archivo"], r["numero_planilla"]))
    return registros


def decidir_nombres(registros):
    """Un nombre parecido a otro de las planillas se toma como la misma persona;
    el resto se crea como trabajador nuevo."""
    cantidades = {}
    for r in registros:
        cantidades[r["trabajador"]] = cantidades.get(r["trabajador"], 0) + 1
    decisiones = {}
    for t in analizar_trabajadores(cantidades, [], {}):
        parecidos = [c["nombre"] for c in t["candidatos"] if c["tipo"] == "planilla"]
        decisiones[t["nombre"]] = {"igual_a": parecidos[0]} if parecidos else {"crear": True}
    return decisiones


def _persona(nombre, decisiones):
    """Clave de la persona a la que pertenece un nombre de planilla."""
    clave = clave_nombre(nombre)
    por_clave = {clave_nombre(n): d for n, d in decisiones.items()}
    for _ in range(10):
        decision = por_clave.get(clave)
        if not decision or not decision.get("igual_a"):
            break
        clave = clave_nombre(decision["igual_a"])
    return clave


def construir_lote(registros, id_sectores):
    """Lote para /importacion/guardar. Cada persona trabaja una semana en un solo
    sector y cada jornada se registra con las horas habituales."""
    decisiones = decidir_nombres(registros)
    unidos = {}
    for r in registros:
        persona = _persona(r["trabajador"], decisiones)
        clave = (persona, r["fecha"])
        if clave in unidos:
            unidos[clave]["kilos"] = round(unidos[clave]["kilos"] + r["kilos"], 2)
        else:
            unidos[clave] = {"trabajador": r["trabajador"], "fecha": r["fecha"], "kilos": r["kilos"], "persona": persona}
    lote = []
    for (persona, fecha), r in unidos.items():
        lunes = date.fromisoformat(fecha)
        lunes -= timedelta(days=lunes.weekday())
        posicion = zlib.crc32(f"{persona}|{lunes}".encode()) % len(id_sectores)
        lote.append({
            "trabajador": r["trabajador"],
            "fecha": fecha,
            "kilos": r["kilos"],
            "labor": LABOR,
            "requiere_revision": False,
            "sectores": [{"id_sector": id_sectores[posicion], "kilos": r["kilos"], "horas": HORAS_POR_DIA}],
        })
    return {"registros": lote, "decisiones": decisiones, "crear_faltantes": True}


def preparar_lote():
    """Crea los sectores y las tarifas semanales y devuelve el lote por guardar."""
    registros = leer_planillas()
    with conectar_bd() as conexion:
        for nombre in SECTORES:
            conexion.execute("INSERT INTO sectores (nombre) VALUES (%s) ON CONFLICT (nombre) DO NOTHING", (nombre,))
        id_sectores = [
            conexion.execute("SELECT id_sector FROM sectores WHERE nombre = %s", (nombre,)).fetchone()[0]
            for nombre in SECTORES
        ]
        for semana, precio in TARIFAS.items():
            conexion.execute(
                "INSERT INTO tarifas (semana_inicio, precio_kg) VALUES (%s, %s) ON CONFLICT (semana_inicio) DO NOTHING",
                (semana, precio),
            )
    return construir_lote(registros, id_sectores)
