"""Carga inicial de planillas: lectura, unión de nombres y lote final (sin base de datos)."""
from collections import Counter
from datetime import date, timedelta

import carga_inicial
from importador import leer_planilla


def _id_sectores():
    return list(range(1, len(carga_inicial.SECTORES) + 1))


def test_se_leen_todas_las_planillas_incluidas():
    archivos = sorted(carga_inicial.CARPETA_PLANILLAS.glob("*.xlsx"))
    assert len(archivos) == 11
    for archivo in archivos:
        assert leer_planilla(archivo.read_bytes(), archivo.name), archivo.name


def test_el_lote_no_repite_persona_y_fecha_y_conserva_los_kilos():
    registros = carga_inicial.leer_planillas()
    lote = carga_inicial.construir_lote(registros, _id_sectores())
    claves = [(carga_inicial._persona(r["trabajador"], lote["decisiones"]), r["fecha"]) for r in lote["registros"]]
    assert len(claves) == len(set(claves))
    assert round(sum(r["kilos"] for r in lote["registros"]), 2) == round(sum(r["kilos"] for r in registros), 2)
    assert lote["crear_faltantes"] is True


def test_cada_registro_va_a_un_solo_sector_con_horas_validas():
    lote = carga_inicial.construir_lote(carga_inicial.leer_planillas(), _id_sectores())
    for r in lote["registros"]:
        assert len(r["sectores"]) == 1
        assert r["sectores"][0]["kilos"] == r["kilos"]
        assert 0 < r["sectores"][0]["horas"] <= 24
        assert r["requiere_revision"] is False


def test_nombres_parecidos_se_unen_como_una_sola_persona():
    decisiones = carga_inicial.decidir_nombres(carga_inicial.leer_planillas())
    unidos = {n for n, d in decisiones.items() if d.get("igual_a")}
    assert unidos, "se esperaba al menos un nombre unido a otro"
    for nombre in unidos:
        assert carga_inicial._persona(nombre, decisiones) in {carga_inicial._persona(n, decisiones) for n in decisiones if n not in unidos}


def test_toda_semana_con_producción_tiene_tarifa():
    registros = carga_inicial.leer_planillas()
    lunes = {date.fromisoformat(r["fecha"]) - timedelta(days=date.fromisoformat(r["fecha"]).weekday()) for r in registros}
    assert lunes <= set(carga_inicial.TARIFAS), sorted(lunes - set(carga_inicial.TARIFAS))
    assert all(precio > 0 for precio in carga_inicial.TARIFAS.values())


def test_las_fechas_son_de_2026():
    assert Counter(r["fecha"][:4] for r in carga_inicial.leer_planillas()) == Counter({"2026": len(carga_inicial.leer_planillas())})
