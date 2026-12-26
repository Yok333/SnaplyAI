param(
    [Parameter(Mandatory = $true)][string]$Setup,
    [string]$Log = ""
)

# Smoke test of a LightSeeAI release, without Python and without windows.
#
# It installs the setup without a window, checks the files, the shortcuts
# and the Windows "Apps" entry, updates over the install keeping the data,
# opens the app, and removes everything with the quiet uninstall.
#
# Run it in a clean Windows account or a virtual machine: it uses the
# LightSeeAI install and the registry entry of the current Windows user.
# Run it from the project folder, next to instalador.py, so that the script
# knows the version to check.
#
#   powershell -NoProfile -ExecutionPolicy Bypass -File humo_release.ps1 `
#       -Setup "dist\LightSeeAI Setup.exe" [-Log "C:\Temp\humo.log"]

$ErrorActionPreference = "Stop"
$ClaveDesinstalacion = "HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\LightSeeAI"
$Carpeta = Join-Path $env:LOCALAPPDATA "Programs\LightSeeAI"
$Exe = Join-Path $Carpeta "LightSeeAI.exe"
$Quitar = Join-Path $Carpeta "Uninstall LightSeeAI.exe"
$AccesoInicio = Join-Path ([Environment]::GetFolderPath("Programs")) "LightSeeAI.lnk"
$AccesoEscritorio = Join-Path ([Environment]::GetFolderPath("Desktop")) "LightSeeAI.lnk"
$Archivos = @("LightSeeAI.exe", "Uninstall LightSeeAI.exe", "icono.ico", "logo.png", "README.txt")
$CarpetaAnterior = Join-Path $env:LOCALAPPDATA "Programs\SnaplyAI"
$ExeAnterior = Join-Path $CarpetaAnterior "SnaplyAI.exe"
$QuitarAnterior = Join-Path $CarpetaAnterior "Uninstall SnaplyAI.exe"
$ClaveAnterior = "HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\SnaplyAI"
$AccesoInicioAnterior = Join-Path ([Environment]::GetFolderPath("Programs")) "SnaplyAI.lnk"
$AccesoEscritorioAnterior = Join-Path ([Environment]::GetFolderPath("Desktop")) "SnaplyAI.lnk"
$RunClave = "HKCU:\Software\Microsoft\Windows\CurrentVersion\Run"
$MarcadorOrigen = Join-Path $Carpeta "origen_anterior.txt"
$script:HumoTranscrito = $false

if ($Log) {
    try {
        Start-Transcript -Path $Log -Force | Out-Null
        $script:HumoTranscrito = $true
    } catch {
        Write-Host "Note: the log file could not be created: $Log"
    }
}

function Finish([int]$Code) {
    if ($script:HumoTranscrito) {
        try { Stop-Transcript | Out-Null } catch { }
        $script:HumoTranscrito = $false
    }
    exit $Code
}

function Ok([string]$Text) {
    Write-Host "OK: $Text"
}

function Write-Utf8([string]$Path, [string]$Text) {
    $carpeta = Split-Path $Path
    if ($carpeta -and -not (Test-Path $carpeta)) {
        New-Item -ItemType Directory -Path $carpeta -Force | Out-Null
    }
    [System.IO.File]::WriteAllText(
        $Path, $Text, (New-Object System.Text.UTF8Encoding($false))
    )
}

function Read-Utf8([string]$Path) {
    return [System.IO.File]::ReadAllText($Path, [System.Text.Encoding]::UTF8)
}

function New-Shortcut([string]$Lnk, [string]$Target) {
    $shell = New-Object -ComObject WScript.Shell
    $acceso = $shell.CreateShortcut($Lnk)
    $acceso.TargetPath = $Target
    $acceso.WorkingDirectory = (Split-Path $Target)
    $acceso.Save()
}

function Fail([string]$Text) {
    Write-Host "FAIL: $Text" -ForegroundColor Red
    Finish 1
}

function Get-AppProcesses([string]$RutaExe) {
    $lista = @(Get-Process -Name "LightSeeAI" -ErrorAction SilentlyContinue |
        Where-Object { $_.Path -eq $RutaExe })
    return $lista
}

function Invoke-Setup([string]$Archivo, [string]$Argumentos) {
    # Wait only for the installer itself: --update opens the app as a child
    # process, and "-Wait" would wait for the app window to close too.
    $proceso = Start-Process -FilePath $Archivo -ArgumentList $Argumentos -PassThru
    if (-not $proceso.HasExited) { $proceso.WaitForExit() }
    return $proceso.ExitCode
}

function Wait-AppWindow([string]$RutaExe, [int]$Segundos) {
    $limite = (Get-Date).AddSeconds($Segundos)
    while ((Get-Date) -lt $limite) {
        foreach ($proceso in Get-AppProcesses $RutaExe) {
            try { $proceso.Refresh() } catch { continue }
            if ($proceso.MainWindowHandle -ne 0 -and
                $proceso.MainWindowTitle -like "LightSeeAI*") {
                return $proceso
            }
        }
        Start-Sleep -Milliseconds 500
    }
    return $null
}

function Stop-AppProcesses([string]$RutaExe) {
    foreach ($proceso in Get-AppProcesses $RutaExe) {
        try {
            Stop-Process -Id $proceso.Id -Force -ErrorAction SilentlyContinue
        } catch { }
    }
    $limite = (Get-Date).AddSeconds(15)
    while ((Get-Date) -lt $limite) {
        if ((Get-AppProcesses $RutaExe).Count -eq 0) { return $true }
        Start-Sleep -Milliseconds 300
    }
    return ((Get-AppProcesses $RutaExe).Count -eq 0)
}

function Get-InstalledVersion {
    if (-not (Test-Path $ClaveDesinstalacion)) { return "" }
    $item = Get-ItemProperty -Path $ClaveDesinstalacion -ErrorAction SilentlyContinue
    if ($null -eq $item) { return "" }
    return [string]$item.DisplayVersion
}

function Check-Installed([string]$VersionEsperada) {
    foreach ($nombre in $Archivos) {
        if (-not (Test-Path (Join-Path $Carpeta $nombre) -PathType Leaf)) {
            Fail "missing installed file: $nombre"
        }
    }
    if (-not (Test-Path $AccesoInicio -PathType Leaf)) {
        Fail "missing Start Menu shortcut: $AccesoInicio"
    }
    if (-not (Test-Path $AccesoEscritorio -PathType Leaf)) {
        Fail "missing Desktop shortcut: $AccesoEscritorio"
    }
    if (-not (Test-Path $ClaveDesinstalacion)) {
        Fail "missing the LightSeeAI entry in Apps (HKCU Uninstall)"
    }
    $version = Get-InstalledVersion
    if (-not $version) { Fail "the Apps entry has no DisplayVersion" }
    if ($VersionEsperada -and $version -ne $VersionEsperada) {
        Fail "DisplayVersion is $version, expected $VersionEsperada"
    }
    return $version
}

# --- Check the setup file and the expected version -------------------------

if (-not (Test-Path $Setup -PathType Leaf)) {
    Write-Host "Setup not found: $Setup"
    Finish 2
}
$Setup = (Resolve-Path $Setup).Path

$Esperada = ""
$InstaladorPy = Join-Path $PSScriptRoot "instalador.py"
if (Test-Path $InstaladorPy -PathType Leaf) {
    $linea = Select-String -Path $InstaladorPy -Pattern '^VERSION = "([^"]+)"' |
        Select-Object -First 1
    if ($linea) { $Esperada = $linea.Matches[0].Groups[1].Value }
}

Write-Host "LightSeeAI smoke test"
Write-Host "  Setup:      $Setup"
Write-Host "  Install to: $Carpeta"
Write-Host "  Version:    $(if ($Esperada) { $Esperada } else { '(unknown)' })"

# --- Do not touch a real install -------------------------------------------

if ((Test-Path $Carpeta) -or (Test-Path $CarpetaAnterior) -or
    (Test-Path $ClaveDesinstalacion) -or (Test-Path $ClaveAnterior) -or
    ((Get-AppProcesses $Exe).Count -gt 0)) {
    Write-Host "LightSeeAI or SnaplyAI is already installed or open for this Windows user."
    Write-Host "Run this test in a clean Windows account or a virtual machine."
    Finish 2
}

# --- Simulate an old SnaplyAI install and migrate it ------------------------

Write-Host "Simulating an old SnaplyAI install with saved data..."
$ViejoDatos = Join-Path $CarpetaAnterior "datos"
$ViejasCopias = Join-Path $CarpetaAnterior "copias"
New-Item -ItemType Directory -Path (Join-Path $ViejoDatos "ia") -Force | Out-Null
New-Item -ItemType Directory -Path $ViejasCopias -Force | Out-Null
foreach ($nombre in @("SnaplyAI.exe", "Uninstall SnaplyAI.exe", "icono.ico", "logo.png", "README.txt")) {
    Set-Content -Path (Join-Path $CarpetaAnterior $nombre) -Value "old SnaplyAI file" -Encoding ASCII
}
$LogoMarcaViejo = Join-Path $CarpetaAnterior "logo_marca.png"
Copy-Item (Join-Path $PSScriptRoot "logo.png") $LogoMarcaViejo -Force
Copy-Item (Join-Path $PSScriptRoot "icono.ico") (Join-Path $ViejoDatos "icono.ico") -Force
$LogoMarcaJson = $LogoMarcaViejo.Replace("\", "\\")
$AjustesViejos = Join-Path $ViejoDatos "ajustes.json"
Write-Utf8 $AjustesViejos ('{"borde_blanco":true,"firma_activa":true,' +
    '"firma":"Old Smoke","firma_logo_activo":true,"firma_logo":"' +
    $LogoMarcaJson + '","export_calidad":77,"asistente_visto":true,' +
    '"vigilar":false}')
Write-Utf8 (Join-Path $ViejoDatos "sesion.json") '{"authorization":"smoke-session-token","uuid":"smoke-user"}'
Write-Utf8 (Join-Path $ViejoDatos "usuario.txt") "smoke_user"
Add-Type -AssemblyName System.Security
$ClaveProtegida = [Security.Cryptography.ProtectedData]::Protect(
    [Text.Encoding]::UTF8.GetBytes("old-password"), $null,
    [Security.Cryptography.DataProtectionScope]::CurrentUser
)
[IO.File]::WriteAllBytes((Join-Path $ViejoDatos "clave.bin"), $ClaveProtegida)
Write-Utf8 (Join-Path $ViejoDatos "borrador.json") '{"texto":"Old draft","fotos":[],"textos_fotos":{},"transformaciones":{}}'
Write-Utf8 (Join-Path $ViejoDatos "textos.json") '[{"nombre":"Old text","texto":"Saved text"}]'
Write-Utf8 (Join-Path $ViejoDatos "ia\config.json") '{"motor":"local"}'
$CopiaViejaNombre = "datos-2026-01-01_120000.zip"
$CopiaVieja = Join-Path $ViejasCopias $CopiaViejaNombre
Compress-Archive -Path @(
    (Join-Path $ViejoDatos "ajustes.json"),
    (Join-Path $ViejoDatos "sesion.json"),
    (Join-Path $ViejoDatos "textos.json")
) -DestinationPath $CopiaVieja -Force
$ArchivosMigrados = @(
    "datos\sesion.json", "datos\usuario.txt", "datos\clave.bin",
    "datos\borrador.json", "datos\textos.json", "datos\ia\config.json",
    "datos\icono.ico", "copias\$CopiaViejaNombre", "logo_marca.png"
)
$HuellasViejas = @{}
foreach ($rel in $ArchivosMigrados) {
    $HuellasViejas[$rel] = (Get-FileHash -Path (Join-Path $CarpetaAnterior $rel) -Algorithm SHA256).Hash
}
New-Shortcut $AccesoInicioAnterior $ExeAnterior
New-Shortcut $AccesoEscritorioAnterior $ExeAnterior
New-Item -Path $ClaveAnterior -Force | Out-Null
Set-ItemProperty -Path $ClaveAnterior -Name "DisplayName" -Value "SnaplyAI"
Set-ItemProperty -Path $ClaveAnterior -Name "DisplayVersion" -Value "2.7"
Set-ItemProperty -Path $ClaveAnterior -Name "InstallLocation" -Value $CarpetaAnterior
Set-ItemProperty -Path $ClaveAnterior -Name "UninstallString" -Value ('"' + $QuitarAnterior + '"')
New-Item -Path $RunClave -Force | Out-Null
Set-ItemProperty -Path $RunClave -Name "SnaplyAI" -Value ('"' + $ExeAnterior + '" --tray')
Ok "simulated SnaplyAI files, data, backup, shortcuts and registry written"

$codigo = Invoke-Setup $Setup "--quiet"
if ($codigo -ne 0) { Fail "silent install over SnaplyAI exit code: $codigo" }
$version = Check-Installed $Esperada
foreach ($nombre in @("SnaplyAI.exe", "Uninstall SnaplyAI.exe", "icono.ico", "logo.png", "README.txt")) {
    if (Test-Path (Join-Path $CarpetaAnterior $nombre)) {
        Fail "the installer left the old app file: $nombre"
    }
}
if (Test-Path $AccesoInicioAnterior) { Fail "the installer left the old Start Menu shortcut" }
if (Test-Path $AccesoEscritorioAnterior) { Fail "the installer left the old Desktop shortcut" }
if (Test-Path $ClaveAnterior) { Fail "the installer left the old Apps entry" }
$run = Get-ItemProperty -Path $RunClave
if ($null -ne $run.PSObject.Properties["SnaplyAI"]) {
    Fail "the installer left the old startup entry"
}
$runNuevo = $run.PSObject.Properties["LightSeeAI"]
if ($null -eq $runNuevo -or [string]$runNuevo.Value -notlike "*LightSeeAI.exe*--tray*") {
    Fail "the installer did not write the new startup entry"
}
if (-not (Test-Path $MarcadorOrigen -PathType Leaf)) {
    Fail "the installer did not leave the old-folder marker"
}
if ((Read-Utf8 $MarcadorOrigen).Trim() -ne $CarpetaAnterior) {
    Fail "the old-folder marker has the wrong path"
}
foreach ($rel in $ArchivosMigrados) {
    if (-not (Test-Path (Join-Path $CarpetaAnterior $rel) -PathType Leaf)) {
        Fail "the installer changed the old data before the first start: $rel"
    }
}
Ok "installer replaced SnaplyAI (version $version) and kept its data for migration"

Start-Process -FilePath $Exe -WorkingDirectory $Carpeta | Out-Null
$proceso = Wait-AppWindow $Exe 60
if ($null -eq $proceso) { Fail "the app did not open with the SnaplyAI data" }
$limite = (Get-Date).AddSeconds(30)
while ((Get-Date) -lt $limite -and (Test-Path $CarpetaAnterior)) {
    Start-Sleep -Milliseconds 300
}
if (Test-Path $CarpetaAnterior) { Fail "the old SnaplyAI folder was not removed after migration" }
foreach ($rel in $ArchivosMigrados) {
    $rutaNueva = Join-Path $Carpeta $rel
    if (-not (Test-Path $rutaNueva -PathType Leaf)) {
        Fail "missing migrated file: $rel"
    }
    $huellaNueva = (Get-FileHash -Path $rutaNueva -Algorithm SHA256).Hash
    if ($huellaNueva -ne $HuellasViejas[$rel]) {
        Fail "the migrated file changed: $rel"
    }
}
$ajustes = (Read-Utf8 (Join-Path $Carpeta "datos\ajustes.json")) | ConvertFrom-Json
if ($ajustes.firma -ne "Old Smoke" -or [int]$ajustes.export_calidad -ne 77 -or
    -not $ajustes.asistente_visto -or -not $ajustes.firma_logo_activo) {
    Fail "the migrated settings are not intact"
}
if ([string]$ajustes.firma_logo -ne (Join-Path $Carpeta "logo_marca.png")) {
    Fail "the migrated signature image path was not updated"
}
$Extraer = Join-Path $env:TEMP ("lightsee_humo_copia_" + [guid]::NewGuid().ToString("N"))
try {
    Expand-Archive -LiteralPath (Join-Path $Carpeta "copias\$CopiaViejaNombre") -DestinationPath $Extraer -Force
    if (-not (Test-Path (Join-Path $Extraer "sesion.json") -PathType Leaf)) {
        Fail "the old backup is not readable from LightSeeAI"
    }
} finally {
    Remove-Item -Path $Extraer -Recurse -Force -ErrorAction SilentlyContinue
}
if (-not (Stop-AppProcesses $Exe)) { Fail "the app did not close after migration" }
Ok "LightSeeAI migrated the SnaplyAI session, settings, draft, texts, backup and logo"

# Remove the simulated migrated install before the normal smoke test.
$codigo = Invoke-Setup $Quitar "--uninstall --quiet --remove-data"
if ($codigo -ne 0) { Fail "cleanup uninstall after migration exit code: $codigo" }
$limite = (Get-Date).AddSeconds(40)
while ((Get-Date) -lt $limite -and (Test-Path $Carpeta)) {
    Start-Sleep -Milliseconds 500
}
if (Test-Path $Carpeta) { Fail "the cleanup uninstall left $Carpeta" }
if (Test-Path $ClaveDesinstalacion) { Fail "the cleanup uninstall left the Apps entry" }
if (Test-Path $AccesoInicio) { Fail "the cleanup uninstall left the Start Menu shortcut" }
if (Test-Path $AccesoEscritorio) { Fail "the cleanup uninstall left the Desktop shortcut" }
if (Test-Path $CarpetaAnterior) { Fail "the old SnaplyAI folder is still there after cleanup" }
Ok "simulated SnaplyAI migration test cleaned up"

# --- Install without a window ----------------------------------------------

$codigo = Invoke-Setup $Setup "--quiet"
if ($codigo -ne 0) { Fail "silent install exit code: $codigo" }
$version = Check-Installed $Esperada
Ok "silent install left the files, the shortcuts and the Apps entry (version $version)"

# --- Put a marker in datos -------------------------------------------------

$Marca = Join-Path $Carpeta "datos\humo_release.txt"
New-Item -ItemType Directory -Path (Split-Path $Marca) -Force | Out-Null
Set-Content -Path $Marca -Value "LightSeeAI smoke test" -Encoding UTF8
Ok "data marker written to datos"

# --- Update over the install, keeping the data -----------------------------

$codigo = Invoke-Setup $Setup "--update --dest `"$Carpeta`""
if ($codigo -ne 0) { Fail "update exit code: $codigo" }
if (-not (Test-Path $Marca -PathType Leaf)) {
    Fail "the update deleted datos\humo_release.txt"
}
if ((Get-Content $Marca -Raw).Trim() -ne "LightSeeAI smoke test") {
    Fail "the update changed datos\humo_release.txt"
}
$version = Check-Installed $Esperada
Ok "update kept the data and installed version $version"

$proceso = Wait-AppWindow $Exe 60
if ($null -eq $proceso) { Fail "the app did not open a window after the update" }
Ok "the app opened a window after the update"
if (-not (Stop-AppProcesses $Exe)) { Fail "the app did not close after the update" }
Ok "the app closed"

# --- Open the app again -----------------------------------------------------

Start-Process -FilePath $Exe -WorkingDirectory $Carpeta | Out-Null
$proceso = Wait-AppWindow $Exe 60
if ($null -eq $proceso) { Fail "the app did not open a window" }
Ok "the app opened a window from the installed .exe"
if (-not (Stop-AppProcesses $Exe)) { Fail "the app did not close" }
Ok "the app closed"

# --- Uninstall without a window, keeping datos -----------------------------

$codigo = Invoke-Setup $Quitar "--uninstall --quiet"
if ($codigo -ne 0) { Fail "quiet uninstall exit code: $codigo" }
$limite = (Get-Date).AddSeconds(40)
while ((Get-Date) -lt $limite -and ((Test-Path $Exe) -or (Test-Path $Quitar))) {
    Start-Sleep -Milliseconds 500
}
if (Test-Path $Exe) { Fail "the uninstaller did not remove LightSeeAI.exe" }
if (Test-Path $Quitar) { Fail "the uninstaller did not remove Uninstall LightSeeAI.exe" }
if (Test-Path (Join-Path $Carpeta "README.txt")) {
    Fail "the uninstaller left app files in $Carpeta"
}
if (Test-Path $ClaveDesinstalacion) { Fail "the uninstaller left the Apps entry" }
if (Test-Path $AccesoInicio) { Fail "the uninstaller left the Start Menu shortcut" }
if (Test-Path $AccesoEscritorio) { Fail "the uninstaller left the Desktop shortcut" }
if ((Get-AppProcesses $Exe).Count -gt 0) { Fail "LightSeeAI is still open after the uninstall" }
if (-not (Test-Path $Marca -PathType Leaf)) {
    Fail "the uninstaller deleted datos without --remove-data"
}
if ((Get-Content $Marca -Raw).Trim() -ne "LightSeeAI smoke test") {
    Fail "the uninstaller changed datos\humo_release.txt"
}
Ok "quiet uninstall removed the app, the shortcuts and the Apps entry and kept datos"

# --- Uninstall again asking to delete the data ------------------------------

$codigo = Invoke-Setup $Setup "--quiet"
if ($codigo -ne 0) { Fail "second silent install exit code: $codigo" }
if (-not (Test-Path $Quitar -PathType Leaf)) { Fail "second silent install did not install the uninstaller" }
$codigo = Invoke-Setup $Quitar "--uninstall --quiet --remove-data"
if ($codigo -ne 0) { Fail "quiet uninstall with --remove-data exit code: $codigo" }
$limite = (Get-Date).AddSeconds(40)
while ((Get-Date) -lt $limite -and (Test-Path $Carpeta)) {
    Start-Sleep -Milliseconds 500
}
if (Test-Path $Carpeta) { Fail "the uninstaller with --remove-data left $Carpeta" }
if (Test-Path $ClaveDesinstalacion) { Fail "the uninstaller left the Apps entry" }
if (Test-Path $AccesoInicio) { Fail "the uninstaller left the Start Menu shortcut" }
if (Test-Path $AccesoEscritorio) { Fail "the uninstaller left the Desktop shortcut" }
Ok "quiet uninstall with --remove-data removed the folder and datos"

Write-Host "SMOKE TEST OK"
Finish 0
