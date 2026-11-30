param([string]$Python = 'python')
$ErrorActionPreference = 'Stop'
Push-Location $PSScriptRoot
try {
    $releaseVersion = & $Python -c 'from ueinstaller import __version__; print(__version__)'
    if ($LASTEXITCODE -ne 0) { throw 'Cannot read release version' }
    & $Python -m ruff check .
    if ($LASTEXITCODE -ne 0) { throw 'Python static analysis failed' }
    & $Python -m ruff format --check .
    if ($LASTEXITCODE -ne 0) { throw 'Python formatting check failed' }
    npm ci --ignore-scripts --no-audit --no-fund
    if ($LASTEXITCODE -ne 0) { throw 'Development dependency install failed' }
    npm run format:check
    if ($LASTEXITCODE -ne 0) { throw 'Frontend formatting check failed' }
    foreach ($suite in @('test_core.py','test_worker.py','test_properties.py')) {
        & $Python -X utf8 -m unittest discover -s tests -p $suite -v
        if ($LASTEXITCODE -ne 0) { throw "Tests failed: $suite" }
    }
    node --test desktop\frontend\state.test.mjs
    if ($LASTEXITCODE -ne 0) { throw 'Frontend state tests failed' }
    New-Item -ItemType Directory -Path build -Force | Out-Null
    & "$env:WINDIR\Microsoft.NET\Framework64\v4.0.30319\csc.exe" /nologo /out:build\Unity66SceneBridgeTests.exe assets\Unity66SceneBridge.cs tests\Unity66SceneBridgeTests.cs
    if ($LASTEXITCODE -ne 0) { throw 'Scene adapter test compilation failed' }
    & '.\build\Unity66SceneBridgeTests.exe'
    if ($LASTEXITCODE -ne 0) { throw 'Scene adapter invariant tests failed' }
    $common = @('--noconfirm','--clean','--onefile','--noupx','--console','--add-data','catalog.json;.','--add-data','assets/Unity63SceneCompat.cs;assets','--add-data','assets/Unity66SceneBridge.cs;assets','--add-data','assets/Unity66Patch.cs;assets','--add-data','assets/Unity66Launcher.cs;assets','--exclude-module','PySide6','--exclude-module','shiboken6','--exclude-module','tkinter')
    & $Python -m PyInstaller @common --name engine --distpath desktop\payload --workpath build\wails-engine worker_launcher.py
    if ($LASTEXITCODE -ne 0) { throw 'Embedded engine build failed' }
    & $Python tools\test_packaged_engine.py desktop\payload\engine.exe
    if ($LASTEXITCODE -ne 0) { throw 'Packaged transaction test failed' }
    Push-Location desktop
    try {
        $unformatted = gofmt -l .
        if ($LASTEXITCODE -ne 0 -or $unformatted) { throw "Go formatting check failed: $unformatted" }
        go mod download
        if ($LASTEXITCODE -ne 0) { throw 'Go dependency download failed' }
        go mod verify
        if ($LASTEXITCODE -ne 0) { throw 'Go module verification failed' }
        go run ./tools/resources $releaseVersion
        if ($LASTEXITCODE -ne 0) { throw 'Windows resources failed' }
    } finally { Pop-Location }
    & $Python tools\wails_release.py notices
    if ($LASTEXITCODE -ne 0) { throw 'License collection failed' }
    & $Python -m PyInstaller @common --name ueinstall --add-data 'LICENSE;.' --add-data 'NOTICE;.' --add-data 'THIRD_PARTY_NOTICES.md;.' --add-data 'desktop/frontend/notices.txt;.' launcher.py
    if ($LASTEXITCODE -ne 0) { throw 'CLI build failed' }
    Push-Location desktop
    try {
        go test ./...
        if ($LASTEXITCODE -ne 0) { throw 'Go tests failed' }
        go test -race ./internal/...
        if ($LASTEXITCODE -ne 0) { throw 'Go race tests failed' }
        go vet ./...
        if ($LASTEXITCODE -ne 0) { throw 'Go vet failed' }
        go build -trimpath -tags production -ldflags '-s -w -H windowsgui' -o ..\dist\Altiveil-UnityExplorer.exe .
        if ($LASTEXITCODE -ne 0) { throw 'Wails build failed' }
    } finally { Pop-Location }
    & '.\dist\ueinstall.exe' --version
    if ($LASTEXITCODE -ne 0) { throw 'Packaged CLI smoke test failed' }
    & '.\dist\ueinstall.exe' licenses | Out-File -LiteralPath 'build\cli-licenses.json' -Encoding utf8
    if ($LASTEXITCODE -ne 0) { throw 'Packaged CLI license export failed' }
    $licenses = (Get-Content -LiteralPath 'build\cli-licenses.json' -Raw -Encoding UTF8 | ConvertFrom-Json).licenses
    if (!$licenses.Contains('Apache License') -or !$licenses.Contains('Python')) { throw 'CLI notices missing' }
    & $Python tools\test_packaged_cli.py dist\ueinstall.exe
    if ($LASTEXITCODE -ne 0) { throw 'Packaged CLI transaction test failed' }
    $guiTest = Start-Process -FilePath (Join-Path $PSScriptRoot 'dist\Altiveil-UnityExplorer.exe') -ArgumentList '--self-test','build\wails-self-test.json' -WindowStyle Hidden -Wait -PassThru
    if ($guiTest.ExitCode -ne 0) { throw 'Packaged host/engine test failed' }
    $report = Get-Content -LiteralPath 'build\wails-self-test.json' -Raw -Encoding UTF8 | ConvertFrom-Json
    if ($report.protocol -ne 1 -or $report.brand -ne 'Altiveil' -or $report.version -ne $releaseVersion) { throw 'Invalid engine handshake' }
    & $Python tools\wails_release.py package
    if ($LASTEXITCODE -ne 0) { throw 'Release packaging failed' }
} finally {
    Pop-Location
}
