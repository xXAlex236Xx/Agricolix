# ==========================================================
# AGRICOLIX - GENERAR EL APK DE ANDROID
# Requisitos: Node.js y Android Studio (incluye JDK y SDK).
# Uso: powershell -ExecutionPolicy Bypass -File generar_apk.ps1
# Resultado: movil\Agricolix.apk
# ==========================================================
$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot

# Gradle 8 no funciona con Java 24 o superior: se prefiere un JDK 21 o 17.
$jdk = @(Get-ChildItem 'C:\Program Files\Eclipse Adoptium', 'C:\Program Files\Java', 'C:\Program Files\Microsoft' -Directory -ErrorAction SilentlyContinue |
    Where-Object { $_.Name -match '^(jdk|microsoft)-?(21|17)' } | Select-Object -First 1 -ExpandProperty FullName)
if ($jdk) { $env:JAVA_HOME = $jdk }
elseif (-not $env:JAVA_HOME -and (Test-Path -LiteralPath 'C:\Program Files\Android\Android Studio\jbr')) { $env:JAVA_HOME = 'C:\Program Files\Android\Android Studio\jbr' }
if (-not $env:ANDROID_HOME) {
    $sdk = Join-Path $env:LOCALAPPDATA 'Android\Sdk'
    if (Test-Path -LiteralPath $sdk) { $env:ANDROID_HOME = $sdk }
}
if (-not $env:JAVA_HOME) { throw 'No se encontró Java. Instala Android Studio o define JAVA_HOME.' }
if (-not $env:ANDROID_HOME) { throw 'No se encontró el SDK de Android. Abre Android Studio una vez para instalarlo.' }
if (-not (Get-Command npm.cmd -ErrorAction SilentlyContinue)) { throw 'Falta Node.js (npm).' }

npm.cmd install
if ($LASTEXITCODE -ne 0) { throw 'Falló npm install.' }
if (-not (Test-Path -LiteralPath 'android')) {
    npx.cmd cap add android
    if ($LASTEXITCODE -ne 0) { throw 'Falló la creación del proyecto Android.' }
}

# Permiso de cámara y módulo del lector de códigos QR.
$manifiesto = 'android\app\src\main\AndroidManifest.xml'
$texto = Get-Content -LiteralPath $manifiesto -Raw
if ($texto -notmatch 'android.permission.CAMERA') {
    $texto = $texto -replace '<application', "<uses-permission android:name=`"android.permission.CAMERA`" />`r`n    <application"
}
if ($texto -notmatch 'com.google.mlkit.vision.DEPENDENCIES') {
    $texto = $texto -replace '(<application[^>]*>)', "`$1`r`n        <meta-data android:name=`"com.google.mlkit.vision.DEPENDENCIES`" android:value=`"barcode_ui`" />"
}
Set-Content -LiteralPath $manifiesto -Value $texto -Encoding UTF8

# Ícono y pantalla de carga de Agricolix, en lugar de los de Capacitor (se generan con crear_iconos.py).
Copy-Item -Path 'recursos\res\*' -Destination 'android\app\src\main\res' -Recurse -Force

npx.cmd cap sync android
if ($LASTEXITCODE -ne 0) { throw 'Falló cap sync.' }

Push-Location android
try {
    .\gradlew.bat assembleDebug
    if ($LASTEXITCODE -ne 0) { throw 'Falló la compilación del APK.' }
} finally { Pop-Location }

Copy-Item -LiteralPath 'android\app\build\outputs\apk\debug\app-debug.apk' -Destination 'Agricolix.apk' -Force
Write-Host 'Listo: movil\Agricolix.apk' -ForegroundColor Green
