# Agricolix para Android

Aplicación Android que abre la interfaz de Agricolix que corre en el PC. No tiene base
de datos propia: usa la misma información y la misma cuenta que la versión de escritorio.

## Cómo se conecta

0. Función experimental: un administrador debe activar el modo desarrollador en **Mi cuenta** (pregunta la clave al equipo de desarrollo). Al activarlo, el sistema abre solo la red local; no hay que tocar nada en Agricolix.exe.
1. En Agricolix, entra a **Mi cuenta → Celulares → Conectar un celular**. Aparece un QR
   que vence en 3 minutos y solo sirve una vez.
2. En el celular, abre la app, pulsa **Escanear código QR** y apunta al QR.
3. Queda con la sesión iniciada por 30 días. Se puede desvincular desde la misma pantalla.

El PC debe estar encendido, con el sistema iniciado, y el celular en la misma red Wi-Fi.
Si la red cambia, cierra y abre la app y escanea un código nuevo.

## Generar el APK

Requisitos: Node.js y Android Studio (abrirlo una vez para que instale el SDK).

```powershell
cd "FASE 2\DonaLaura\movil"
powershell -ExecutionPolicy Bypass -File generar_apk.ps1
```

Deja `Agricolix.apk` en esta carpeta. Para instalarlo, copia el archivo al celular y
permite instalar aplicaciones de origen desconocido, o conéctalo por USB con la
depuración activada y usa `adb install Agricolix.apk`.

## Notas

- La conexión es HTTP dentro de la red local, sin cifrar. Úsala solo en redes de confianza.
- El APK generado es de depuración, suficiente para uso interno.
- Sin el APK también funciona: la cámara del celular puede abrir el enlace del QR en Chrome.
