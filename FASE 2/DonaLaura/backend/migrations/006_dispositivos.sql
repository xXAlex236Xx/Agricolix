-- Celulares vinculados al sistema mediante un código QR.
-- El código es de un solo uso y vence a los pocos minutos; se guarda solo su hash.
CREATE TABLE IF NOT EXISTS codigos_emparejamiento (
    codigo_hash TEXT PRIMARY KEY,
    id_usuario INTEGER NOT NULL REFERENCES usuarios(id_usuario),
    vence_en TIMESTAMPTZ NOT NULL,
    usado BOOLEAN NOT NULL DEFAULT FALSE
);
CREATE INDEX IF NOT EXISTS codigos_emparejamiento_vencimiento ON codigos_emparejamiento(vence_en);

-- Cada celular vinculado tiene su propia sesión. Al vencer o cerrarse la sesión
-- (o al desactivar al usuario) el dispositivo desaparece de la lista.
CREATE TABLE IF NOT EXISTS dispositivos (
    id_dispositivo INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    token_hash TEXT NOT NULL UNIQUE REFERENCES sesiones(token_hash) ON DELETE CASCADE,
    id_usuario INTEGER NOT NULL REFERENCES usuarios(id_usuario),
    nombre VARCHAR(80) NOT NULL,
    creado_en TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS dispositivos_usuario ON dispositivos(id_usuario);
