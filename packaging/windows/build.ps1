[CmdletBinding()]
param(
    [string]$Python,
    [switch]$PreflightOnly,
    [string]$ResultFile,
    [string]$ISCC = "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe"
)
$ErrorActionPreference = 'Stop'
$root = (Resolve-Path "$PSScriptRoot\..\..").Path
if (!$Python) {
    $Python = "$root\.venv-build\Scripts\python.exe"
    if (!(Test-Path -LiteralPath $Python)) {
        $matchesFound = @(Get-Item "$env:LOCALAPPDATA\*\P2DBuild\py312-08643F8CF8AD\Scripts\python.exe" -ErrorAction SilentlyContinue)
        if ($matchesFound.Count -eq 1) { $Python = $matchesFound[0].FullName } else { $Python = $null }
    }
    if (!$Python) { throw 'Prepare .venv-build as documented in packaging\windows\README.md.' }
}
$Python = (Resolve-Path -LiteralPath $Python).Path
if (!(Test-Path -LiteralPath $ISCC)) { $ISCC = "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe" }
$ISCC = (Resolve-Path $ISCC).Path
function Get-ProjectHash([string]$LiteralPath) {
    $stream = [IO.File]::OpenRead((Resolve-Path -LiteralPath $LiteralPath).ProviderPath)
    $sha = [Security.Cryptography.SHA256]::Create()
    try {
        [PSCustomObject]@{ Hash = [BitConverter]::ToString($sha.ComputeHash($stream)).Replace('-', '') }
    } finally {
        $stream.Dispose()
        $sha.Dispose()
    }
}
function Invoke-Checked($program, [string[]]$arguments) {
    & $program @arguments
    if ($LASTEXITCODE -ne 0) { throw "$program exited with $LASTEXITCODE" }
}
$previousPath = $env:PATH
$previousPythonPath = $env:PYTHONPATH
$work = Join-Path ([IO.Path]::GetTempPath()) ("p2d-" + [guid]::NewGuid().ToString('N').Substring(0,10))
New-Item -ItemType Directory -Path $work | Out-Null
Push-Location $work
try {
    $env:PYTHONPATH = "$root\src"
    $base = Invoke-Checked $Python @('-c','import sys; print(sys.base_prefix)')
    $env:PATH = "$base\Library\bin;$previousPath"
    $version = Invoke-Checked $Python @('-c','from prospectus2d import __version__; print(__version__)')
    if ($version -notmatch '^\d+\.\d+\.\d+$') { throw "Invalid version $version" }
    $stem = "Prospectus2D-$version"
    $exe = "$stem.exe"
    $icon = "$root\src\prospectus2d\icons\prospectus2d.ico"
    $output = "$root\dist\$stem\$(Split-Path $work -Leaf)"
    Invoke-Checked $Python @('-m','pip','check')
    Invoke-Checked $Python @("$PSScriptRoot\release_check.py", 'inputs', "$work\inputs.json")
    if ($PreflightOnly) { Write-Host "Preflight OK: $stem"; return }
    Copy-Item -LiteralPath "$PSScriptRoot\launcher.py" -Destination launcher.py
    Invoke-Checked $Python @('-VV') | Set-Content tools.txt
    Invoke-Checked $Python @('-m','nuitka','--version') | Add-Content tools.txt
    $innoKeys = @('HKLM:\SOFTWARE\WOW6432Node', 'HKLM:\SOFTWARE', 'HKCU:\SOFTWARE')
    $innoInstall = foreach ($key in $innoKeys) {
        Get-ItemProperty "$key\Microsoft\Windows\CurrentVersion\Uninstall\Inno Setup 6_is1" -ErrorAction SilentlyContinue
    }
    $innoVersion = $innoInstall | Where-Object { $_.InstallLocation -and
        (Join-Path $_.InstallLocation 'ISCC.exe') -eq $ISCC } | Select-Object -First 1 -ExpandProperty DisplayVersion
    "Inno Setup: $innoVersion ($ISCC)" | Add-Content tools.txt
    Copy-Item "$PSScriptRoot\requirements-build.txt" requirements-build.txt
    Invoke-Checked $Python @('-m','pip','freeze','--all') | Add-Content tools.txt
    $argsBuild = @('-m','nuitka','--mode=standalone','--mingw64','--assume-yes-for-downloads',
        '--enable-plugin=tk-inter','--include-package-data=sv_ttk','--include-package-data=prospectus2d',
        '--include-package=rasterio','--include-package-data=rasterio','--include-package-data=pyproj','--include-module=matplotlib.backends.backend_tkagg',
        '--windows-console-mode=disable',
        "--windows-icon-from-ico=$icon","--output-filename=$exe",
        '--product-name=Prospectus2D',
        '--file-description=Prospectus2D',"--product-version=$version","--file-version=$version",
        '--report=compilation-report.xml','--jobs=6')
    if (Test-Path "$base\Library\lib\tcl8.6") {
        $argsBuild += "--tcl-library-dir=$base\Library\lib\tcl8.6","--tk-library-dir=$base\Library\lib\tk8.6"
    }
    Write-Host "Compiling with Nuitka and MinGW64"
    Invoke-Checked $Python ($argsBuild + 'launcher.py')
    Invoke-Checked $Python @('-m','nuitka','--version') | Select-String '^Version C compiler:' | ForEach-Object { $_.Line } | Add-Content tools.txt
    if (!(Test-Path "launcher.dist\$exe")) { throw 'Standalone executable missing.' }
    foreach ($directory in 'icons','examples') {
        foreach ($source in Get-ChildItem "$root\src\prospectus2d\$directory" -File) {
            $file = "launcher.dist\prospectus2d\$directory\$($source.Name)"
            if (!(Test-Path -LiteralPath $file) -or
                (Get-ProjectHash -LiteralPath $file).Hash -ne (Get-ProjectHash -LiteralPath $source.FullName).Hash) {
                throw "Resource missing or changed: $file"
            }
        }
    }
    if (Get-ChildItem 'launcher.dist' -Recurse -File -Include '*.key','*.pfx','*.p12','*.priv','*.env') {
        throw 'Unexpected credential file in distribution.'
    }
    foreach ($pattern in 'proj.db','*geos*.dll','_tkagg*.pyd','init.tcl','tk.tcl','sv.tcl','DejaVuSans.ttf') {
        if (!(Get-ChildItem 'launcher.dist' -Recurse -File -Filter $pattern | Select-Object -First 1)) {
            throw "Runtime dependency missing: $pattern"
        }
    }
    Invoke-Checked $Python @("$PSScriptRoot\release_check.py", 'standalone', "$work\launcher.dist\$exe", "$work\inputs.json")
    Write-Host "Collecting licenses and documentation"
    Invoke-Checked $Python @("$PSScriptRoot\notices.py","$work\launcher.dist","$work\compilation-report.xml")
    if ((Get-ProjectHash "launcher.dist\LICENSE").Hash -ne (Get-ProjectHash "$root\LICENSE").Hash) {
        throw 'GPL text differs from LICENSE.'
    }
    New-Item -ItemType Directory -Path $output | Out-Null
    Write-Host "Building the Inno Setup installer"
    Invoke-Checked $ISCC @('/Q',"/DVersion=$version","/DStem=$stem","/DIcon=$icon",
        "/DDist=$work\launcher.dist","/O$output","$PSScriptRoot\Prospectus2D.iss")
    Move-Item -LiteralPath "$work\launcher.dist" -Destination "$output\standalone"
    Copy-Item -Path tools.txt,requirements-build.txt,compilation-report.xml -Destination $output
    Copy-Item -LiteralPath inputs.json -Destination $output
    Invoke-Checked $Python @("$PSScriptRoot\release_check.py", 'manifest', $output, $stem)
    if ($ResultFile) { [IO.File]::WriteAllText($ResultFile, $output) }
    Write-Host "Installer: $output\$stem-Setup.exe"
    Write-Host "SHA-256: $((Get-ProjectHash -LiteralPath "$output\$stem-Setup.exe").Hash)"
} finally {
    Pop-Location
    $env:PATH = $previousPath
    $env:PYTHONPATH = $previousPythonPath
    Write-Host "Build diagnostics: $work"
}
