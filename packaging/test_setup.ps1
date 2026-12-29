# Run only on a disposable GitHub-hosted Windows runner with a fresh account.
$ErrorActionPreference = 'Stop'
if ($env:RUNNER_ENVIRONMENT -ne 'github-hosted' -or $env:RUNNER_OS -ne 'Windows') {
    throw 'This test installs software. Use a clean GitHub-hosted Windows runner.'
}

$dist = Join-Path $PSScriptRoot '..\dist'
$setup = @(Get-ChildItem -LiteralPath $dist -Filter 'BorrowSpace-*-windows-x64-setup.exe')
$zip = @(Get-ChildItem -LiteralPath $dist -Filter 'BorrowSpace-*-windows-x64.zip')
if ($setup.Count -ne 1 -or $zip.Count -ne 1) { throw 'Expected one installer and one ZIP.' }
$app = Join-Path $env:LOCALAPPDATA 'Programs\BorrowSpace'
$data = Join-Path $env:LOCALAPPDATA 'BorrowSpace'
$shortcut = Join-Path ([Environment]::GetFolderPath('Programs')) 'BorrowSpace.lnk'
$entry = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\io.github.techvoyager-varun.BorrowSpace_is1'
foreach ($path in @($app, $shortcut, $entry)) {
    if (Test-Path -LiteralPath $path) { throw "Refusing to replace existing installation $path" }
}

$unpack = Join-Path $env:RUNNER_TEMP ('test setup ' + [guid]::NewGuid())
Expand-Archive -LiteralPath $zip[0].FullName -DestinationPath $unpack
$payload = Join-Path $unpack 'BorrowSpace'
$files = @(Get-ChildItem -LiteralPath $payload -File -Recurse)
if ($files.Count -lt 2) { throw 'Missing portable files.' }
$exe = Join-Path $app 'BorrowSpace.exe'
if (!(Test-Path -LiteralPath $data)) {
    New-Item -ItemType Directory -Path $data | Out-Null
}
$sentinel = Join-Path $data ([guid]::NewGuid().ToString() + '.fixture')
Set-Content -LiteralPath $sentinel -Value 'keep' -NoNewline

function Invoke-BorrowSpaceCheck([string]$Program, [string[]]$Options) {
    $run = Start-Process -FilePath $Program -ArgumentList $Options -Wait -PassThru -WindowStyle Hidden
    if ($run.ExitCode -ne 0) { throw "$Program exited with $($run.ExitCode)" }
}

$quiet = @('/VERYSILENT', '/SUPPRESSMSGBOXES', '/NORESTART')
foreach ($step in @('Install', 'Reinstall')) {
    Invoke-BorrowSpaceCheck $setup[0].FullName $quiet
    $info = Get-ItemProperty -LiteralPath $entry
    $link = (New-Object -ComObject WScript.Shell).CreateShortcut($shortcut)
    if ($link.TargetPath -ne $exe -or $info.DisplayVersion -ne (Get-Item -LiteralPath $exe).VersionInfo.ProductVersion) {
        throw 'Incorrect shortcut or installed version.'
    }
    foreach ($file in $files) {
        $relative = [IO.Path]::GetRelativePath($payload, $file.FullName)
        $installed = Join-Path $app $relative
        if ((Get-FileHash -LiteralPath $file.FullName).Hash -ne (Get-FileHash -LiteralPath $installed).Hash) {
            throw "Installed file differs from portable build: $relative"
        }
    }
    $env:QT_QPA_PLATFORM = 'windows'
    Invoke-BorrowSpaceCheck $link.TargetPath @('--native-smoke-test')
    Invoke-BorrowSpaceCheck $link.TargetPath @('--wireless-smoke-test')
    Write-Host "$step verified $($files.Count) files, shortcut, version and native launch."
}

$uninstaller = @(Get-ChildItem -LiteralPath $app -Filter 'unins*.exe')
if ($uninstaller.Count -ne 1) { throw 'Expected one uninstaller.' }
Invoke-BorrowSpaceCheck $uninstaller[0].FullName $quiet
foreach ($path in @($shortcut, $entry, $exe, (Join-Path $app '_internal'))) {
    if (Test-Path -LiteralPath $path) { throw "Uninstall left $path in place." }
}
if ((Get-Content -Raw -LiteralPath $sentinel) -ne 'keep') {
    throw 'The installer or uninstaller changed app data.'
}
Write-Host 'Uninstall removed the app and kept the data folder fixture.'
