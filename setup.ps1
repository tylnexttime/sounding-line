#Requires -Version 5.1
<#
.SYNOPSIS
    Sounding Line - a persistent memory for Claude Code. Setup for Windows.

.DESCRIPTION
    In the folder of this repository (sounding-line):
    powershell -ExecutionPolicy Bypass -File setup.ps1

    This only finds a Python 3.9 or later; install.py does the work, the same on every system.

.PARAMETER ClaudeTylHome
    Where the memory lives. Default: CLAUDETYL_HOME, or .claudetyl in your user folder.
.PARAMETER Hooks
    Also add the hooks to Claude Code's settings.json.
.PARAMETER NoModel
    Do not fetch the 91 MB language model now.
.PARAMETER NoPackages
    Do not install Python packages; recall then searches by words only.
.PARAMETER NoPath
    Do not add the memory home to your user PATH.
#>
param(
    [string]$ClaudeTylHome,
    [switch]$Hooks,
    [switch]$NoModel,
    [switch]$NoPackages,
    [switch]$NoPath
)

$options = @()
if ($ClaudeTylHome) { $options += @('--home', $ClaudeTylHome) }
if ($Hooks)         { $options += '--hooks' }
if ($NoModel)       { $options += '--no-model' }
if ($NoPackages)    { $options += '--no-packages' }
if ($NoPath)        { $options += '--no-path' }

# A fresh Windows has a "python" that only opens the Microsoft Store, so each candidate is tried before it is used.
foreach ($candidate in @(@('py', '-3'), @('python'), @('python3'))) {
    $exe = $candidate[0]
    if (-not (Get-Command $exe -ErrorAction SilentlyContinue)) { continue }
    $first = @($candidate | Select-Object -Skip 1)
    & $exe @first -c 'import sys; sys.exit(sys.version_info < (3, 9))' 2>&1 | Out-Null
    if ($LASTEXITCODE -eq 0) {
        & $exe @first (Join-Path $PSScriptRoot 'install.py') @options
        exit $LASTEXITCODE
    }
}
Write-Host 'Python 3.9 or later was not found. Install it, open a new terminal, and run this again:'
Write-Host '  winget install Python.Python.3.13'
exit 1
