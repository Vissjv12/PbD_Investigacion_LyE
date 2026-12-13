# Instalacion local reproducible; conserva volumen y secretos entre ejecuciones.
param(
    [ValidateRange(1024, 65535)][int]$Puerto = 8080,
    [ValidatePattern('^[a-z0-9][a-z0-9_-]*$')][string]$Proyecto = 'iso-guia'
)
$ErrorActionPreference = 'Stop'
$raiz = Split-Path -Parent $PSScriptRoot
Set-Location -LiteralPath $raiz

function Nuevo-Secreto([int]$Longitud = 32) {
    $bytes = New-Object byte[] $Longitud
    $generador = [Security.Cryptography.RandomNumberGenerator]::Create()
    try { $generador.GetBytes($bytes) } finally { $generador.Dispose() }
    return [Convert]::ToBase64String($bytes)
}

try {
    if (-not (Get-Command docker -ErrorAction SilentlyContinue)) {
        throw 'Instale Docker Desktop y abra el motor de contenedores Linux.'
    }
    & docker info --format '{{.OSType}}' | Out-Null
    if ($LASTEXITCODE -ne 0) { throw 'Abra Docker Desktop y espere a que el motor este listo.' }
    & docker compose version | Out-Null
    if ($LASTEXITCODE -ne 0) { throw 'Docker Compose no esta disponible.' }

    $archivoEnv = Join-Path $raiz '.env'
    if (-not (Test-Path -LiteralPath $archivoEnv)) {
        @(
            "COMPOSE_PROJECT_NAME=$Proyecto"
            "ISO_GUIA_PUERTO=$Puerto"
            "JWT_SECRET=$(Nuevo-Secreto 48)"
            'ADMIN_CORREO=admin@iso-guia.local'
            "ADMIN_PASSWORD=$(Nuevo-Secreto 18)"
            'DOCENTE_CORREO=docente@iso-guia.local'
            "DOCENTE_PASSWORD=$(Nuevo-Secreto 18)"
        ) | Set-Content -LiteralPath $archivoEnv -Encoding ASCII
    }
    $config = @{}
    Get-Content -LiteralPath $archivoEnv | ForEach-Object {
        if ($_ -match '^([A-Z_]+)=(.*)$') { $config[$matches[1]] = $matches[2] }
    }
    foreach ($clave in @('ISO_GUIA_PUERTO', 'JWT_SECRET', 'ADMIN_CORREO', 'ADMIN_PASSWORD', 'DOCENTE_CORREO', 'DOCENTE_PASSWORD')) {
        if (-not $config[$clave]) { throw "Falta $clave en .env. Consulte el manual tecnico." }
    }
    $nombreProyecto = if ($config['COMPOSE_PROJECT_NAME']) { $config['COMPOSE_PROJECT_NAME'] } else { 'iso-guia' }
    $compose = @('compose', '--project-name', $nombreProyecto, '--env-file', $archivoEnv, '-f', (Join-Path $raiz 'compose.yaml'))
    & docker @compose up --build -d --wait --wait-timeout 180
    if ($LASTEXITCODE -ne 0) { throw 'No se pudo iniciar. Consulte docker compose logs y el manual tecnico.' }
    $url = "http://127.0.0.1:$($config['ISO_GUIA_PUERTO'])"
    $acceso = Join-Path $raiz 'acceso-local.txt'
    if (-not (Test-Path -LiteralPath $acceso)) {
        $datos = @{correo=$config['ADMIN_CORREO']; password=$config['ADMIN_PASSWORD']} | ConvertTo-Json
        $sesion = Invoke-RestMethod -Uri "$url/auth/login" -Method Post -ContentType 'application/json' -Body $datos
        $cabecera = @{Authorization="Bearer $($sesion.access_token)"}
        $usuarios = Invoke-RestMethod -Uri "$url/admin/usuarios" -Headers $cabecera
        if ($usuarios.correo -contains $config['DOCENTE_CORREO']) {
            # Recupera el archivo de acceso si una ejecucion anterior se interrumpio al crearlo.
            $datosDocente = @{correo=$config['DOCENTE_CORREO']; password=$config['DOCENTE_PASSWORD']} | ConvertTo-Json
            $existente = Invoke-RestMethod -Uri "$url/auth/login" -Method Post -ContentType 'application/json' -Body $datosDocente
            if ($existente.usuario.rol -ne 'evaluador') { throw 'La cuenta docente existente no tiene rol evaluador. Revise Administracion.' }
        } else {
            $docente = @{nombre='Docente de prueba'; correo=$config['DOCENTE_CORREO']; password=$config['DOCENTE_PASSWORD']; rol='evaluador'} | ConvertTo-Json
            Invoke-RestMethod -Uri "$url/admin/usuarios" -Method Post -ContentType 'application/json' -Headers $cabecera -Body $docente | Out-Null
        }
        @(
            "URL local: $url"
            "Administrador: $($config['ADMIN_CORREO'])"
            "Clave administrador: $($config['ADMIN_PASSWORD'])"
            "Docente (evaluador): $($config['DOCENTE_CORREO'])"
            "Clave docente: $($config['DOCENTE_PASSWORD'])"
            'Archivo privado. No subir a Git ni compartir la clave de administrador.'
            'Si cambia una clave en Administracion, actualice su registro privado.'
        ) | Set-Content -LiteralPath $acceso -Encoding UTF8
    }
    Write-Host "Sistema listo: $url"
    Write-Host "Consulte las cuentas locales en: $acceso"
    Write-Host 'Los datos se conservan al detener y volver a iniciar. No elimine el volumen de Docker.'
} catch {
    Write-Host "Error: $($_.Exception.Message)" -ForegroundColor Red
    exit 1
}
