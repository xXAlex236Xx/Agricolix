import { useEffect } from "react";
import Icon from "./Icon";

// Se muestra en un celular (entrada por el túnel) cuando su sesión ya no existe: lo desvincularon
// desde el PC, venció o se reinició el PC. Desde fuera no hay inicio de sesión con contraseña:
// hay que escanear un código QR nuevo. En la app Android se vuelve solo a la pantalla de escanear.
export default function CelularDesvinculado() {
  const enApp = /; wv\)/.test(navigator.userAgent);
  useEffect(() => {
    if (enApp) window.location.replace("http://localhost/?reiniciar=1");
  }, [enApp]);
  return <div className="pantalla-carga" style={{ textAlign: "center", padding: 24 }}>
    <span className="logo"><Icon nombre="cosechas" /></span>
    <h2>Este celular ya no está vinculado</h2>
    {enApp
      ? <p>Volviendo a la pantalla para escanear un código nuevo…</p>
      : <p>Pide un código QR nuevo en el PC (Mi cuenta → Celulares → Conectar un celular) y escanéalo con la app Agricolix.</p>}
  </div>;
}
