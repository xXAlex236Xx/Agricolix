import { useEffect, useState } from "react";
import { enviarJSON, solicitar } from "./api";
import Celulares from "./Celulares";

// Funciones experimentales: solo existen tras ingresar la clave de desarrollador (administrador).
export default function Desarrollador({ usuario }) {
  const esAdmin = usuario.rol === "administrador";
  const [activo, setActivo] = useState(false);
  const [pidiendo, setPidiendo] = useState(false);
  const [clave, setClave] = useState("");
  const [error, setError] = useState("");
  const [ocupado, setOcupado] = useState(false);

  useEffect(() => {
    let vivo = true;
    solicitar("/desarrollador").then(r => vivo && setActivo(r.activo)).catch(() => {});
    return () => { vivo = false; };
  }, []);

  async function activar(e) {
    e.preventDefault(); setOcupado(true); setError("");
    try { const r = await solicitar("/desarrollador/activar", enviarJSON("POST", { clave })); setActivo(r.activo); setPidiendo(false); setClave(""); }
    catch (err) { setError(err.message); }
    finally { setOcupado(false); }
  }

  async function desactivar() {
    if (!window.confirm("Se desactivará el modo desarrollador y se desvincularán los celulares. ¿Continuar?")) return;
    setOcupado(true); setError("");
    try { const r = await solicitar("/desarrollador/desactivar", { method: "POST" }); setActivo(r.activo); }
    catch (err) { setError(err.message); }
    finally { setOcupado(false); }
  }

  if (activo) return <>
    <Celulares esAdmin={esAdmin} />
    {esAdmin && <p className="muted"><button className="boton-secundario" disabled={ocupado} onClick={desactivar}>Desactivar modo desarrollador</button></p>}
    {error && <p className="error" role="alert">{error}</p>}
  </>;
  if (!esAdmin) return null;
  return <div className="desarrollador-acceso">
    {!pidiendo && <button type="button" className="enlace-discreto" onClick={() => setPidiendo(true)}>Acceso de desarrollador</button>}
    {pidiendo && <form onSubmit={activar} className="panel">
      <label className="campo">Clave de desarrollador<input type="password" inputMode="numeric" autoComplete="off" autoFocus required value={clave} onChange={e => setClave(e.target.value)} /></label>
      {error && <p className="error" role="alert">{error}</p>}
      <button disabled={ocupado}>Ingresar</button> <button type="button" className="boton-secundario" onClick={() => { setPidiendo(false); setClave(""); setError(""); }}>Cancelar</button>
    </form>}
  </div>;
}
