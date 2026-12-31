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
$programs = [Environment]::GetFolderPath('Programs')
$shortcut = Join-Path $programs 'Borrow Space.lnk'
$oldShortcut = Join-Path $programs 'BorrowSpace.lnk'
$entry = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\io.github.techvoyager-varun.BorrowSpace_is1'
foreach ($path in @($app, $shortcut, $oldShortcut, $entry)) {
    if (Test-Path -LiteralPath $path) { throw "Refusing to replace existing installation $path" }
}

$unpack = Join-Path $env:RUNNER_TEMP ('test setup ' + [guid]::NewGuid())
Expand-Archive -LiteralPath $zip[0].FullName -DestinationPath $unpack
$payload = Join-Path $unpack 'Borrow Space'
$files = @(Get-ChildItem -LiteralPath $payload -File -Recurse)
if ($files.Count -lt 2) { throw 'Missing portable files.' }
$exe = Join-Path $app 'Borrow Space.exe'
$oldExe = Join-Path $app 'BorrowSpace.exe'
$shell = New-Object -ComObject WScript.Shell
# Inno Setup pads fixed-width version resource strings with trailing spaces.
$product = $setup[0].VersionInfo.ProductName.TrimEnd(' ')
$description = $setup[0].VersionInfo.FileDescription.TrimEnd(' ')
if ($product -cne 'Borrow Space' -or $description -cne 'Borrow Space Setup') {
    throw "Unexpected installer product '$product' or description '$description'."
}
if (!(Test-Path -LiteralPath $data)) {
    New-Item -ItemType Directory -Path $data | Out-Null
}
$sentinel = Join-Path $data ([guid]::NewGuid().ToString() + '.fixture')
Set-Content -LiteralPath $sentinel -Value 'keep' -NoNewline

function Invoke-BorrowSpaceCheck([string]$Program, [string[]]$Options) {
    $run = Start-Process -FilePath $Program -ArgumentList $Options -Wait -PassThru -WindowStyle Hidden
    if ($run.ExitCode -ne 0) { throw "$Program exited with $($run.ExitCode)" }
}

function New-TestShortcut([string]$Path, [string]$Target) {
    $link = $shell.CreateShortcut($Path)
    $link.TargetPath = $Target
    $link.WorkingDirectory = Split-Path -Parent $Target
    $link.Save()
}

$quiet = @('/VERYSILENT', '/SUPPRESSMSGBOXES', '/NORESTART')
foreach ($step in @('Install', 'Upgrade', 'Reinstall', 'App update')) {
    if ($step -eq 'Upgrade') {
        # Recreate the old on-disk names and uninstall registration without a network download.
        Rename-Item -LiteralPath $exe -NewName 'BorrowSpace.exe'
        Remove-Item -LiteralPath $shortcut
        New-TestShortcut $oldShortcut $oldExe
        Set-ItemProperty -LiteralPath $entry -Name DisplayName -Value 'BorrowSpace'
        Set-ItemProperty -LiteralPath $entry -Name DisplayIcon -Value $oldExe
    }
    $options = $quiet
    if ($step -eq 'App update') {
        # Read the live registration produced by Setup. Exercise the same
        # switches as the updater while retaining the exit-code check.
        $probe = @'
import sys
from borrowspace import windows_update

sys.frozen = True
sys.executable = sys.argv[1]
if not windows_update.installed():
    raise SystemExit("Setup registration was not recognized.")
sys.executable = sys.argv[2]
if windows_update.installed():
    raise SystemExit("The portable ZIP was treated as a registered installation.")
print(*windows_update.UPDATE_ARGUMENTS, sep="\n")
'@
        $options = @(uv run --frozen python -c $probe $exe (Join-Path $payload 'Borrow Space.exe'))
        if ($LASTEXITCODE -ne 0 -or $options -notcontains '/SILENT' -or $options -notcontains '/NORESTART') {
            throw 'Could not verify app update mode.'
        }
    }
    Invoke-BorrowSpaceCheck $setup[0].FullName $options
    $info = Get-ItemProperty -LiteralPath $entry
    $link = $shell.CreateShortcut($shortcut)
    $version = (Get-Item -LiteralPath $exe).VersionInfo
    if ($link.TargetPath -ne $exe -or $info.DisplayVersion -ne $version.ProductVersion -or
        $info.DisplayName -cne 'Borrow Space' -or $version.ProductName -cne 'Borrow Space' -or
        ($info.DisplayIcon -replace ',0$', '').Trim('"') -ne $exe) {
        throw "$step failed. Target '$($link.TargetPath)', name '$($info.DisplayName)', icon '$($info.DisplayIcon)', version '$($info.DisplayVersion)', product '$($version.ProductName)'."
    }
    if ((Test-Path -LiteralPath $oldExe) -or (Test-Path -LiteralPath $oldShortcut)) {
        throw "Obsolete executable remains $(Test-Path -LiteralPath $oldExe). Obsolete shortcut remains $(Test-Path -LiteralPath $oldShortcut)."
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

# A matching name alone never establishes ownership of a file or Start menu entry.
New-Item -ItemType Directory -Path $app -Force | Out-Null
Set-Content -LiteralPath $oldExe -Value 'unrelated' -NoNewline
$other = Join-Path $env:WINDIR 'System32\notepad.exe'
New-TestShortcut $shortcut $other
New-TestShortcut $oldShortcut $other
Invoke-BorrowSpaceCheck $setup[0].FullName $quiet
if ($shell.CreateShortcut($shortcut).TargetPath -ne $other) {
    throw 'Install replaced a custom shortcut.'
}
Invoke-BorrowSpaceCheck $uninstaller[0].FullName $quiet
foreach ($path in @($shortcut, $oldShortcut)) {
    if ($shell.CreateShortcut($path).TargetPath -ne $other) {
        throw "Custom shortcut was changed: $path"
    }
}
if ((Get-Content -Raw -LiteralPath $oldExe) -ne 'unrelated') {
    throw 'An unrelated file with a legacy name was changed.'
}
Write-Host 'Installer and uninstaller preserved both custom shortcuts and unrelated file.'
