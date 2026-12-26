param(
    [Parameter(Mandatory = $true)][string]$Setup,
    [string]$Log = ""
)

# Smoke test of a SnaplyAI release, without Python and without windows.
#
# It installs the setup without a window, checks the files, the shortcuts
# and the Windows "Apps" entry, updates over the install keeping the data,
# opens the app, and removes everything with the quiet uninstall.
#
# Run it in a clean Windows account or a virtual machine: it uses the
# SnaplyAI install and the registry entry of the current Windows user.
# Run it from the project folder, next to instalador.py, so that the script
# knows the version to check.
#
#   powershell -NoProfile -ExecutionPolicy Bypass -File humo_release.ps1 `
#       -Setup "dist\SnaplyAI Setup.exe" [-Log "C:\Temp\humo.log"]

$ErrorActionPreference = "Stop"
$ClaveDesinstalacion = "HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\SnaplyAI"
$Carpeta = Join-Path $env:LOCALAPPDATA "Programs\SnaplyAI"
$Exe = Join-Path $Carpeta "SnaplyAI.exe"
$Quitar = Join-Path $Carpeta "Uninstall SnaplyAI.exe"
$AccesoInicio = Join-Path ([Environment]::GetFolderPath("Programs")) "SnaplyAI.lnk"
$AccesoEscritorio = Join-Path ([Environment]::GetFolderPath("Desktop")) "SnaplyAI.lnk"
$Archivos = @("SnaplyAI.exe", "Uninstall SnaplyAI.exe", "icono.ico", "logo.png", "README.txt")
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

function Fail([string]$Text) {
    Write-Host "FAIL: $Text" -ForegroundColor Red
    Finish 1
}

function Get-AppProcesses([string]$RutaExe) {
    $lista = @(Get-Process -Name "SnaplyAI" -ErrorAction SilentlyContinue |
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
                $proceso.MainWindowTitle -like "SnaplyAI*") {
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
        Fail "missing the SnaplyAI entry in Apps (HKCU Uninstall)"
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

Write-Host "SnaplyAI smoke test"
Write-Host "  Setup:      $Setup"
Write-Host "  Install to: $Carpeta"
Write-Host "  Version:    $(if ($Esperada) { $Esperada } else { '(unknown)' })"

# --- Do not touch a real install -------------------------------------------

if ((Test-Path $Carpeta) -or (Test-Path $ClaveDesinstalacion) -or
    ((Get-AppProcesses $Exe).Count -gt 0)) {
    Write-Host "SnaplyAI is already installed or open for this Windows user."
    Write-Host "Run this test in a clean Windows account or a virtual machine."
    Finish 2
}

# --- Install without a window ----------------------------------------------

$codigo = Invoke-Setup $Setup "--quiet"
if ($codigo -ne 0) { Fail "silent install exit code: $codigo" }
$version = Check-Installed $Esperada
Ok "silent install left the files, the shortcuts and the Apps entry (version $version)"

# --- Put a marker in datos -------------------------------------------------

$Marca = Join-Path $Carpeta "datos\humo_release.txt"
New-Item -ItemType Directory -Path (Split-Path $Marca) -Force | Out-Null
Set-Content -Path $Marca -Value "SnaplyAI smoke test" -Encoding UTF8
Ok "data marker written to datos"

# --- Update over the install, keeping the data -----------------------------

$codigo = Invoke-Setup $Setup "--update --dest `"$Carpeta`""
if ($codigo -ne 0) { Fail "update exit code: $codigo" }
if (-not (Test-Path $Marca -PathType Leaf)) {
    Fail "the update deleted datos\humo_release.txt"
}
if ((Get-Content $Marca -Raw).Trim() -ne "SnaplyAI smoke test") {
    Fail "the update changed datos\humo_release.txt"
}
$version = Check-Installed $Esperada
Ok "update kept the data and installed version $version"

$proceso = Wait-AppWindow $Exe 30
if ($null -eq $proceso) { Fail "the app did not open a window after the update" }
Ok "the app opened a window after the update"
if (-not (Stop-AppProcesses $Exe)) { Fail "the app did not close after the update" }
Ok "the app closed"

# --- Open the app again -----------------------------------------------------

Start-Process -FilePath $Exe -WorkingDirectory $Carpeta | Out-Null
$proceso = Wait-AppWindow $Exe 30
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
if (Test-Path $Exe) { Fail "the uninstaller did not remove SnaplyAI.exe" }
if (Test-Path $Quitar) { Fail "the uninstaller did not remove Uninstall SnaplyAI.exe" }
if (Test-Path (Join-Path $Carpeta "README.txt")) {
    Fail "the uninstaller left app files in $Carpeta"
}
if (Test-Path $ClaveDesinstalacion) { Fail "the uninstaller left the Apps entry" }
if (Test-Path $AccesoInicio) { Fail "the uninstaller left the Start Menu shortcut" }
if (Test-Path $AccesoEscritorio) { Fail "the uninstaller left the Desktop shortcut" }
if ((Get-AppProcesses $Exe).Count -gt 0) { Fail "SnaplyAI is still open after the uninstall" }
if (-not (Test-Path $Marca -PathType Leaf)) {
    Fail "the uninstaller deleted datos without --remove-data"
}
if ((Get-Content $Marca -Raw).Trim() -ne "SnaplyAI smoke test") {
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
