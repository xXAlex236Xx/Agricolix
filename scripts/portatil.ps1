# Modo portátil: cuando estos scripts viven dentro de "agricolix data" (después de abrir
# Agricolix.exe por primera vez), el sistema usa su propio Python y PostgreSQL. En ese caso
# cada acción se delega al lanzador, que ya sabe encender, apagar y cambiar los datos.
$raizAgricolix = Split-Path -Parent $PSScriptRoot
$pythonPortatil = Join-Path $raizAgricolix 'runtime\python\python.exe'
$EsPortatil = Test-Path -LiteralPath $pythonPortatil
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$env:PYTHONIOENCODING = 'utf-8'

# Abre Agricolix como un enlace en el navegador predeterminado.
function Abrir-Agricolix {
    Start-Process 'http://127.0.0.1:5173'
}

function Invoke-Portatil([string]$Accion) {
    $lanzador = Join-Path (Join-Path $raizAgricolix 'launcher') 'agricolix.py'
    if (-not (Test-Path -LiteralPath $lanzador)) { throw 'Falta el lanzador del sistema. Abre Agricolix.exe.' }
    & $pythonPortatil $lanzador --raiz (Split-Path -Parent $raizAgricolix) $Accion
    if ($LASTEXITCODE -ne 0) { throw 'La operación no se completó.' }
}
