# Prepara Alfred en esta carpeta. No necesita permisos de administrador.
param(
    [string]$Nombre,
    [string]$Trato = 'señor',
    [string]$Escritorio = [Environment]::GetFolderPath('Desktop')
)
$ErrorActionPreference = 'Stop'
$base = $PSScriptRoot

Write-Host "`nPreparando a Alfred...`n"

# 1. Lo que tiene que estar instalado de antes
if (-not (Get-Command claude -ErrorAction SilentlyContinue)) {
    throw 'Falta Claude Code. Instálelo desde https://claude.com/claude-code, inicie sesión y vuelva a ejecutar esto.'
}
$chrome = $env:ProgramFiles, ${env:ProgramFiles(x86)}, $env:LOCALAPPDATA |
    Where-Object { $_ -and (Test-Path "$_\Google\Chrome\Application\chrome.exe") }
if (-not $chrome) { throw 'Falta Google Chrome: https://www.google.com/chrome/' }

# 2. Dependencias, en .venv: se borran con la carpeta
$python = "$base\.venv\Scripts\python.exe"
if (Get-Command uv -ErrorAction SilentlyContinue) {
    if (-not (Test-Path $python)) { uv venv --quiet --python 3.13 "$base\.venv" }
    if ($LASTEXITCODE) { throw 'No se pudo crear el entorno de Python.' }
    uv pip install --quiet --python $python -r "$base\requirements.txt"
} else {
    if (-not (Test-Path $python)) { python -m venv "$base\.venv" }
    if (-not (Test-Path $python)) { throw 'Falta Python 3.10 o más nuevo: https://www.python.org/downloads/' }
    & $python -m pip install --quiet -r "$base\requirements.txt"
}
if ($LASTEXITCODE) { throw 'No se pudieron instalar las dependencias. Revise la conexión a internet.' }
Write-Host 'Dependencias: listas'

# 3. Configuración: si ya existe, no se toca
if (-not (Test-Path "$base\config.json")) {
    if (-not $Nombre) { $Nombre = Read-Host '¿Cómo se llama usted?' }
    $proyectos = Join-Path ([Environment]::GetFolderPath('MyDocuments')) 'Proyectos'
    New-Item -ItemType Directory -Force $proyectos | Out-Null
    $config = Get-Content "$base\config.example.json" -Raw -Encoding UTF8 | ConvertFrom-Json
    $config.user_name = $Nombre
    $config.user_address = $Trato
    $config.projects_dirs = @($proyectos)
    [IO.File]::WriteAllText("$base\config.json", ($config | ConvertTo-Json), (New-Object Text.UTF8Encoding($false)))
    Write-Host "Configuración: creada. Alfred solo va a poder entrar a $proyectos"
} else {
    Write-Host 'Configuración: se conserva la que había'
}

# 4. Ícono en el escritorio
$link = (New-Object -ComObject WScript.Shell).CreateShortcut("$Escritorio\Alfred.lnk")
$link.TargetPath = "$base\.venv\Scripts\pythonw.exe"
$link.Arguments = "`"$base\abrir_alfred.pyw`""
$link.WorkingDirectory = $base
$link.IconLocation = "$base\frontend\alfred.ico"
$link.Description = 'Abre Alfred'
$link.Save()
Write-Host 'Ícono: creado'

Write-Host "`nListo. Abra VoiceStudio para que Alfred tenga voz y haga doble clic en el ícono."
Write-Host "Para que maneje videos y pestañas, falta cargar la extensión en Chrome: está explicado en README.md.`n"
