"""Quita de la copia de demostración los rótulos que la identifican (marcas en nombres,
notas y comprobantes, y el aviso del entorno). Solo actúa sobre la copia registrada y verificada."""
import os
import re

from database import conectar_bd
from demo import ACCESOS, leer_estado, verificar_marca

# Cuentas de ejemplo con nombres de usuario sin la palabra «demo».
CUENTAS = {
    "demo.admin": "administracion",
    "demo.campo": "campo",
    "demo.supervisor": "supervision",
    "demo.operaciones": "operaciones",
    "demo.gerencia": "gerencia",
    "demo.reportes": "reportes",
}

SENTENCIAS = [
    r"UPDATE trabajadores SET apellido = btrim(regexp_replace(apellido, '\s*\[DEMO\]\s*$', '')) WHERE apellido LIKE '%[DEMO]%'",
    r"""UPDATE clientes SET nombre = btrim(regexp_replace(nombre, '\s*\[DEMO\]\s*$', '')),
        contacto = regexp_replace(contacto, '^Contacto ficticio ', 'Contacto '),
        notas = CASE WHEN notas ~* 'ficticia|sint' THEN '' ELSE notas END""",
    r"""UPDATE faenas SET nombre = btrim(regexp_replace(nombre, '\s*\[DEMO\]\s*$', '')),
        predio = btrim(regexp_replace(predio, '\s*\[DEMO\]\s*$', '')),
        notas = CASE WHEN notas ~* 'ficticia|sint' THEN '' ELSE notas END""",
    # Contactos y correos de apariencia normal en lugar de «Contacto 1» y «@example.invalid».
    r"""WITH orden AS (SELECT id_cliente, row_number() OVER (ORDER BY id_cliente) AS n FROM clientes)
        UPDATE clientes c SET
            contacto = CASE WHEN c.contacto ~ '^Contacto( ficticio)? [0-9]+$'
                THEN (ARRAY['Rodrigo Pérez','Carolina Muñoz','Andrés Fuentes','Paula Araya',
                            'Felipe Navarro','Daniela Castro','Cristián Vera','Marcela Soto'])[((orden.n - 1) % 8) + 1]
                ELSE c.contacto END,
            email = CASE WHEN c.email LIKE '%@example.invalid'
                THEN 'contacto@' || lower(regexp_replace(translate(c.nombre, 'áéíóúüñÁÉÍÓÚÑ', 'aeiouunAEIOUN'), '[^A-Za-z0-9]+', '', 'g')) || '.cl'
                ELSE c.email END
        FROM orden WHERE orden.id_cliente = c.id_cliente""",
    "UPDATE sectores SET descripcion = NULL WHERE descripcion ~* 'ficticio'",
    "UPDATE labores SET descripcion = NULL WHERE descripcion ~* 'ficticia'",
    "UPDATE jornadas SET observaciones = NULL WHERE observaciones ~* 'sint'",
    "UPDATE auditoria SET detalle = regexp_replace(detalle, '^SIMULADO · ', '') WHERE detalle LIKE 'SIMULADO · %'",
    "UPDATE auditoria SET detalle = replace(replace(detalle, 'DEMO-CLIENTE-', 'REF-'), 'DEMO-', 'COMP-') WHERE detalle LIKE '%DEMO-%'",
    "UPDATE ajustes_cosecha SET motivo = regexp_replace(motivo, '^SIMULADO · ', '') WHERE motivo LIKE 'SIMULADO · %'",
    "UPDATE correcciones_cosecha SET motivo = regexp_replace(motivo, '^SIMULADO · ', '') WHERE motivo LIKE 'SIMULADO · %'",
    r"""UPDATE cobros_cliente SET concepto = btrim(regexp_replace(regexp_replace(concepto, '^SIMULADO · ', ''), '\s*\[DEMO\]\s*$', ''))
        WHERE concepto LIKE '%SIMULADO%' OR concepto LIKE '%[DEMO]%'""",
    "UPDATE abonos_cliente SET referencia = regexp_replace(referencia, '^DEMO-CLIENTE-', 'REF-') WHERE referencia LIKE 'DEMO-%'",
    "UPDATE abonos_pago SET comprobante = regexp_replace(comprobante, '^DEMO-', 'COMP-') WHERE comprobante LIKE 'DEMO-%'",
    r"UPDATE usuarios SET nombre = btrim(regexp_replace(nombre, '\s+DEMO\s*$', '')) WHERE nombre ~ 'DEMO\s*$'",
]


def limpiar(conexion):
    for sentencia in SENTENCIAS:
        conexion.execute(sentencia)
    for antiguo, nuevo in CUENTAS.items():
        conexion.execute("UPDATE usuarios SET usuario = %s WHERE usuario = %s", (nuevo, antiguo))
    # La base conserva su identificación interna, pero el aviso de «entorno de demostración» deja de mostrarse.
    conexion.execute("ALTER TABLE entorno_demostracion ADD COLUMN IF NOT EXISTS visible BOOLEAN NOT NULL DEFAULT TRUE")
    conexion.execute("UPDATE entorno_demostracion SET visible = FALSE")


def reescribir_accesos():
    if not ACCESOS.is_file():
        return
    texto = ACCESOS.read_text(encoding="utf-8")
    for antiguo, nuevo in CUENTAS.items():
        texto = texto.replace(antiguo, nuevo)
    texto = re.sub(r"^CUENTAS EXCLUSIVAS DE DEMOSTRACIÓN\nNo corresponden a personas reales\.\n", "CUENTAS DE ACCESO\n", texto)
    ACCESOS.write_text(texto, encoding="utf-8")


def preparar():
    estado = leer_estado()
    if os.environ["DB_NAME"] != estado["demo"]:
        raise RuntimeError("Selecciona la copia de demostración antes de quitar sus rótulos")
    verificar_marca(estado)
    with conectar_bd() as conexion:
        limpiar(conexion)
    reescribir_accesos()
    print("Rótulos de demostración retirados de la copia.")


if __name__ == "__main__":
    preparar()
