import { useEffect, useRef, useState } from "react";
import QRCode from "qrcode";
import { solicitar } from "./api";

const fecha = valor => new Intl.DateTimeFormat("es-CL", { dateStyle: "short", timeStyle: "short", timeZone: "America/Santiago" }).format(new Date(valor));
const pausa = ms => new Promise(r => setTimeout(r, ms));

export default function Celulares({ esAdmin }) {
  const [codigo, setCodigo] = useState(null);
  const [imagen, setImagen] = useState("");
  const [segundos, setSegundos] = useState(0);
  const [lista, setLista] = useState([]);
  const [preparando, setPreparando] = useState("");
  const [error, setError] = useState("");
  const [aviso, setAviso] = useState("");
  const [ocupado, setOcupado] = useState(false);
  const montado = useRef(true);

  async function cargar() { setLista(await solicitar("/dispositivos")); }
  useEffect(() => { montado.current = true; cargar().catch(e => setError(e.message)); return () => { montado.current = false; }; }, []);

  // Abre la conexión segura (la primera vez descarga un componente) y luego pide el código.
  async function generar() {
    setOcupado(true); setError(""); setAviso("");
    try {
      let estado = await solicitar("/dispositivos/conexion", { method: "POST" });
      for (let i = 0; i < 150 && estado.estado !== "listo" && estado.estado !== "error" && montado.current; i++) {
        setPreparando(estado.estado === "descargando" ? "Descargando el componente de conexión segura (solo la primera vez)…" : "Abriendo la conexión segura…");
        await pausa(1500);
        estado = await solicitar("/dispositivos/conexion");
      }
      if (estado.estado !== "listo") throw new Error(estado.mensaje || "No se pudo abrir la conexión segura.");
      const r = await solicitar("/dispositivos/codigo", { method: "POST" });
      setCodigo({ ...r, cantidad: lista.length });
      setSegundos(r.vence_en_segundos);
    } catch (e) { setError(e.message); }
    finally { setPreparando(""); setOcupado(false); }
  }

  // El QR lleva la dirección segura del PC y el código: el celular lo abre y queda conectado.
  useEffect(() => {
    if (!codigo) { setImagen(""); return; }
    QRCode.toDataURL(`${codigo.url}/?emparejar=${encodeURIComponent(codigo.codigo)}`, { width: 280, margin: 1 })
      .then(setImagen).catch(() => setError("No se pudo dibujar el código QR."));
  }, [codigo]);

  // Cuenta regresiva y revisión periódica para avisar cuando el celular se conecta.
  useEffect(() => {
    if (!codigo) return undefined;
    const reloj = setInterval(() => {
      setSegundos(s => {
        if (s <= 1) { setCodigo(null); return 0; }
        return s - 1;
      });
    }, 1000);
    const revisar = setInterval(() => {
      solicitar("/dispositivos").then(nueva => {
        setLista(nueva);
        if (nueva.length > codigo.cantidad) { setCodigo(null); setAviso("Celular conectado correctamente."); }
      }).catch(() => {});
    }, 3000);
    return () => { clearInterval(reloj); clearInterval(revisar); };
  }, [codigo]);

  async function desvincular(d) {
    setOcupado(true); setError(""); setAviso("");
    try { await solicitar(`/dispositivos/${d.id}`, { method: "DELETE" }); await cargar(); setAviso("Celular desvinculado."); }
    catch (e) { setError(e.message); }
    finally { setOcupado(false); }
  }

  return <div className="panel celulares-panel">
    <div className="panel-heading"><div><h2>Celulares</h2><p className="muted">Usa Agricolix desde un teléfono Android, desde cualquier red o con datos móviles: solo hay que escanear un código QR. Es la misma información y la misma cuenta.</p></div><button disabled={ocupado || !!codigo} onClick={generar}>Conectar un celular</button></div>
    {preparando && <p className="mensaje" role="status">{preparando}</p>}
    {error && <p className="error" role="alert">{error}</p>}{aviso && <p className="mensaje" role="status">{aviso}</p>}
    {codigo && imagen && <div className="celulares-qr">
      <img src={imagen} width={280} height={280} alt="Código QR para conectar un celular" />
      <div>
        <p><strong>Escanea este código con la app Agricolix del celular.</strong></p>
        <p className="muted">Vence en {Math.floor(segundos / 60)}:{String(segundos % 60).padStart(2, "0")} y solo sirve una vez.</p>
        <p className="muted">El PC debe estar encendido con Agricolix iniciado. Si se reinicia el PC, hay que escanear un código nuevo.</p>
        <p className="muted" style={{ wordBreak: "break-all" }}>Enlace manual: {codigo.url}/?emparejar={codigo.codigo}</p>
        <button className="boton-secundario" onClick={() => setCodigo(null)}>Cancelar</button>
      </div>
    </div>}
    <div className="tabla-contenedor"><table><thead><tr><th>Celular</th>{esAdmin && <th>Persona</th>}<th>Conectado</th><th>Sesión vence</th><th>Acción</th></tr></thead><tbody>
      {lista.map(d => <tr key={d.id}><td><strong>{d.nombre}</strong></td>{esAdmin && <td>{d.persona}</td>}<td>{fecha(d.vinculado_en)}</td><td>{fecha(d.vence_en)}</td><td><button className="boton-secundario" disabled={ocupado} onClick={() => desvincular(d)}>Desvincular</button></td></tr>)}
      {!lista.length && <tr><td colSpan={esAdmin ? 5 : 4} className="muted">Todavía no hay celulares conectados.</td></tr>}
    </tbody></table></div>
  </div>;
}
