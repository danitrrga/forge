# install.ps1: forge on Windows, for the agent a person already has (Claude Code) to run.
#
#   powershell -ExecutionPolicy Bypass -File install.ps1 [-From STACK_REPO]
#
# It checks git and Python (and says the `winget install` line when one is missing and winget is there, the download page when it is
# not: it installs neither), checks Developer Mode (the one setting forge needs), fetches mise at the pinned version from its release
# archive and checks the archive's SHA-256 before it unpacks anything (not while Smart App Control is on, which blocks mise as an unsigned
# program: forge and its plugins do not need mise, only a tool pinned in config/toolchain.json does), clones the engine's default branch into ~/.forge/engine, makes `forge` resolve from
# ~/.local/bin (forge.cmd for cmd and PowerShell, an `sh` wrapper named forge for Git Bash, which does not run .cmd files and
# whose Windows has no python3), puts that folder on the user PATH, runs `forge --help` once in Git Bash and once in PowerShell and
# `forge init`, which makes the stack at ~/stack (-From clones your own stack repository there). It does not install Claude Code.
# A second run changes nothing and says so.
#
# The mise version and its SHA-256 below are the pin of .github/workflows/checks.yml: tests/test_install_scripts.py fails when the
# three readers (this file, install.sh, checks.yml) differ. FORGE_INSTALL_REPO names another repository to clone the engine from (a
# fork, a mirror, a test's toy remote). `-Source` only defines the functions, for the test, which replaces the ones that write to the
# registry or the network.
param([string]$From = '', [switch]$Source)

$MiseVersion = 'v2026.12.6'
$MiseSha256 = 'fb7f1e496c64343c94170e21a21a2d8ec944df98930c3b608d043ed4281a85b2'
$Repo = if ($env:FORGE_INSTALL_REPO) { $env:FORGE_INSTALL_REPO } else { 'https://github.com/danitrrga/forge' }

function Stop-Install([string]$Message) {
    [Console]::Error.WriteLine("install.ps1: $Message")
    exit 1
}

function Say([string]$Message) { Write-Host "install.ps1: $Message" }

function Get-Download([string]$Url, [string]$Out) {
    $ProgressPreference = 'SilentlyContinue'
    Invoke-WebRequest -Uri $Url -OutFile $Out -UseBasicParsing
}

function Get-UserPath { return [Environment]::GetEnvironmentVariable('Path', 'User') }

function Save-UserPath([string]$Dir) {
    $current = Get-UserPath
    $new = if ($current) { "$Dir;$current" } else { $Dir }
    [Environment]::SetEnvironmentVariable('Path', $new, 'User')
}

# Whether this process may make a symbolic link, which forge needs and a stock Windows refuses without Developer Mode.
function Test-DeveloperMode {
    $dir = Join-Path ([IO.Path]::GetTempPath()) ('forge-devmode-' + [guid]::NewGuid().ToString('N'))
    New-Item -ItemType Directory -Path $dir -ErrorAction Stop | Out-Null
    try {
        $target = Join-Path $dir 'target.txt'
        Set-Content -Path $target -Value 'x'
        # cmd's mklink, not New-Item: Windows PowerShell 5.1 asks for the administrator privilege even with Developer Mode on.
        & $env:ComSpec /c mklink "`"$(Join-Path $dir 'link.txt')`"" "`"$target`"" *> $null
        return ($LASTEXITCODE -eq 0)
    } catch {
        return $false
    } finally {
        Remove-Item -Recurse -Force $dir -ErrorAction SilentlyContinue
    }
}

function Test-Python311 {
    foreach ($c in @(@('python'), @('py', '-3'))) {
        if (-not (Get-Command $c[0] -ErrorAction SilentlyContinue)) { continue }
        $rest = @($c | Select-Object -Skip 1)
        # tarfile.data_filter (3.11.4 and newer): forge unpacks a plugin's archive with it; a Python without it raises AttributeError here
        & $c[0] @rest -c 'import sys, tarfile; tarfile.data_filter; sys.exit(sys.version_info < (3, 11))' *> $null
        if ($LASTEXITCODE -eq 0) { return $true }
    }
    return $false
}

# The text of a file as written, or $null when it is not there.
function Read-Exact([string]$Path) {
    if (Test-Path -LiteralPath $Path -PathType Leaf) { return [IO.File]::ReadAllText($Path) }
    return $null
}

# Writes `$Text` as UTF-8 with no byte-order mark when the file does not already hold it; true when it wrote.
function Write-Exact([string]$Path, [string]$Text) {
    if ((Read-Exact $Path) -ceq $Text) { return $false }
    [IO.File]::WriteAllText($Path, $Text, (New-Object Text.UTF8Encoding $false))
    return $true
}

# Windows' Smart App Control: 1 on (it blocks a program that is not signed, mise.exe among them), 2 evaluation, 0 off; $null unknown.
function Get-SmartAppControl {
    try {
        return (Get-ItemProperty -Path 'HKLM:\SYSTEM\CurrentControlSet\Control\CI\Policy' -Name VerifiedAndReputablePolicyState -ErrorAction Stop).VerifiedAndReputablePolicyState
    } catch {
        return $null
    }
}

function Find-GitBash {
    $dir = Split-Path -Parent (Get-Command git).Source
    for ($i = 0; $i -lt 4; $i++) {
        foreach ($rel in @('bin\bash.exe', 'usr\bin\bash.exe')) {
            $bash = Join-Path $dir $rel
            if (Test-Path -LiteralPath $bash) { return $bash }
        }
        $dir = Split-Path -Parent $dir
        if (-not $dir) { break }
    }
    return $null
}

function Install-Forge {
    param([string]$From = '')
    $homeDir = $env:USERPROFILE
    $engine = Join-Path $homeDir '.forge\engine'
    $bin = Join-Path $homeDir '.local\bin'
    $stack = Join-Path $homeDir 'stack'
    $changed = $false
    $winget = [bool](Get-Command winget -ErrorAction SilentlyContinue)

    $arch = if ($env:PROCESSOR_ARCHITEW6432) { $env:PROCESSOR_ARCHITEW6432 } else { $env:PROCESSOR_ARCHITECTURE }
    if ($arch -ne 'AMD64') { Stop-Install "forge installs on x64 only; this machine is $arch" }
    if (-not (Get-Command git -ErrorAction SilentlyContinue)) {
        if ($winget) { Stop-Install 'git is missing: run `winget install --id Git.Git -e`, then open a new PowerShell and run install.ps1 again' }
        Stop-Install 'git is missing: install Git for Windows from https://git-scm.com/download/win, then open a new PowerShell and run install.ps1 again'
    }
    if (-not (Test-Python311)) {
        if ($winget) { Stop-Install 'Python 3.11.4 or newer is missing: run `winget install --id Python.Python.3.12 -e`, then open a new PowerShell and run install.ps1 again' }
        Stop-Install 'Python 3.11.4 or newer is missing: install it from https://www.python.org/downloads/, then open a new PowerShell and run install.ps1 again'
    }
    if (-not (Test-DeveloperMode)) {
        Stop-Install 'Windows refused to make a symbolic link: forge needs Developer Mode. Turn it on in Settings > System > For developers > Developer Mode, then run install.ps1 again.'
    }

    # mise, at the pinned version: the archive is checked before anything is unpacked, and nothing is run from the download. forge and its
    # plugins do not need it (forge downloads a plugin itself); only a tool pinned in config/toolchain.json does. Smart App Control blocks it,
    # since it is not signed, so with Smart App Control on it is left out and the install goes on: turning that off cannot be undone.
    $sac = Get-SmartAppControl
    if ((Get-Command mise -ErrorAction SilentlyContinue) -or (Test-Path -LiteralPath (Join-Path $bin 'mise.exe'))) {
        Say 'mise is already installed, kept'
    } elseif ($sac -eq 1) {
        Say 'Smart App Control is on and blocks programs that are not signed, mise among them, so mise was not installed. forge and its plugins do not need it; only a tool you pin in config/toolchain.json does (forge doctor says so then). Leave Smart App Control on: Windows cannot turn it back on without a reset.'
    } else {
        $work = Join-Path ([IO.Path]::GetTempPath()) ('forge-install-' + [guid]::NewGuid().ToString('N'))
        New-Item -ItemType Directory -Path $work | Out-Null
        try {
            $url = "https://github.com/jdx/mise/releases/download/$MiseVersion/mise-$MiseVersion-windows-x64.zip"
            $zip = Join-Path $work 'mise.zip'
            try { Get-Download $url $zip } catch { Stop-Install "could not download $url" }
            $got = (Get-FileHash -LiteralPath $zip -Algorithm SHA256).Hash.ToLower()
            if ($got -ne $MiseSha256) { Stop-Install "mise archive: SHA-256 is $got, want $MiseSha256 (the pin of this script): nothing installed" }
            Expand-Archive -LiteralPath $zip -DestinationPath (Join-Path $work 'out')
            $exe = Join-Path $work 'out\mise\bin\mise.exe'
            if (-not (Test-Path -LiteralPath $exe)) { Stop-Install 'the mise archive holds no mise\bin\mise.exe: nothing installed' }
            New-Item -ItemType Directory -Path $bin -Force | Out-Null
            Copy-Item -LiteralPath $exe -Destination (Join-Path $bin 'mise.exe') -Force
            Say "installed mise $MiseVersion into $bin"
            if ($sac -eq 2) { Say 'Smart App Control is in evaluation mode: if Windows turns it on, it blocks mise (not signed). forge and its plugins do not need mise; only a tool pinned in config/toolchain.json does.' }
            $changed = $true
        } finally {
            Remove-Item -Recurse -Force $work -ErrorAction SilentlyContinue
        }
    }

    # The engine: its default branch. `forge update` moves it from here on.
    if (Test-Path -LiteralPath (Join-Path $engine '.git')) {
        Say "the engine is already at $engine, kept (forge update moves it)"
    } else {
        if (Test-Path -LiteralPath $engine) { Stop-Install "$engine exists and is not a git checkout: move it away and run install.ps1 again" }
        New-Item -ItemType Directory -Path (Join-Path $homeDir '.forge') -Force | Out-Null
        & git clone -q -- $Repo $engine
        if ($LASTEXITCODE -ne 0) { Stop-Install "git clone $Repo failed" }
        Say "cloned the engine into $engine"
        $changed = $true
    }

    # `forge` resolves from ~/.local/bin, the folder `forge plugin add` puts plugin commands in: forge.cmd for cmd and PowerShell,
    # and an sh script named forge for Git Bash, which tries python3 and python and then the py launcher, each with -P, as bin\forge.cmd does.
    New-Item -ItemType Directory -Path $bin -Force | Out-Null
    $cmd = "@`"%~dp0..\..\.forge\engine\bin\forge.cmd`" %*`r`n"
    $wrapper = @'
#!/bin/sh
# forge for Git Bash, written by install.ps1: bin/forge of the engine through the first Python 3.11.4+ (tarfile's data filter) that runs.
here=$(cd "$(dirname "$0")" && pwd)
forge="$here/../../.forge/engine/bin/forge"
for c in python3 python; do
    if command -v "$c" >/dev/null 2>&1 && "$c" -P -c "import sys, tarfile; tarfile.data_filter; sys.exit(sys.version_info < (3, 11))" >/dev/null 2>&1; then exec "$c" -P "$forge" "$@"; fi
done
if command -v py >/dev/null 2>&1 && py -3 -P -c "import sys, tarfile; tarfile.data_filter; sys.exit(sys.version_info < (3, 11))" >/dev/null 2>&1; then exec py -3 -P "$forge" "$@"; fi
echo "forge: neither python3, python nor the py launcher runs Python 3.11.4 or newer; install it from https://www.python.org/downloads/" >&2
exit 1
'@
    $wrapper = ($wrapper -replace "`r`n", "`n") + "`n"
    $cmdPath = Join-Path $bin 'forge.cmd'
    $shPath = Join-Path $bin 'forge'
    if ((Test-Path -LiteralPath $cmdPath) -and ((Read-Exact $cmdPath) -cne $cmd) -and ((Read-Exact $cmdPath) -notmatch '\.forge\\engine\\bin\\forge\.cmd')) {
        Stop-Install "$cmdPath exists and is not the engine's: move it away and run install.ps1 again"
    }
    if ((Test-Path -LiteralPath $shPath) -and ((Read-Exact $shPath) -cne $wrapper) -and ((Read-Exact $shPath) -notmatch '# forge for Git Bash, written by install\.ps1')) {
        Stop-Install "$shPath exists and is not the engine's: move it away and run install.ps1 again"
    }
    $wroteCmd = Write-Exact $cmdPath $cmd
    $wroteSh = Write-Exact $shPath $wrapper
    if ($wroteCmd -or $wroteSh) { Say "wrote $bin\forge.cmd and $bin\forge"; $changed = $true } else { Say "$bin\forge.cmd and $bin\forge are in place, kept" }

    # ~/.local/bin on the user PATH for every later shell, and on this session's.
    $onUser = @(((Get-UserPath) -split ';') | Where-Object { $_ -and ($_.TrimEnd('\') -ieq $bin.TrimEnd('\')) }).Count -gt 0
    if ($onUser) {
        Say "$bin is already on the user PATH, kept"
    } else {
        Save-UserPath $bin
        Say "put $bin on the user PATH (a new shell reads it)"
        $changed = $true
    }
    # A program started before this run (the agent that runs it, and every shell that agent opens) keeps the PATH it started with.
    $sessionHad = @(($env:Path -split ';') | Where-Object { $_ -and ($_.TrimEnd('\') -ieq $bin.TrimEnd('\')) }).Count -gt 0
    if (-not $sessionHad) { $env:Path = "$bin;$env:Path" }

    # The proof, in each shell an agent types in.
    $bash = Find-GitBash
    if (-not $bash) { Stop-Install 'Git Bash (bin\bash.exe of Git for Windows) is not beside git: install Git for Windows from https://git-scm.com/download/win and run install.ps1 again' }
    & $bash -c 'forge --help' *> $null
    if ($LASTEXITCODE -ne 0) { Stop-Install "forge --help fails in Git Bash (exit $LASTEXITCODE): run `"$bash`" -c 'forge --help' to see why" }
    Say 'forge --help runs in Git Bash'
    $shell = (Get-Process -Id $PID).Path
    & $shell -NoProfile -NonInteractive -Command 'forge --help' *> $null
    if ($LASTEXITCODE -ne 0) { Stop-Install "forge --help fails in PowerShell (exit $LASTEXITCODE): run $bin\forge.cmd --help to see why" }
    Say 'forge --help runs in PowerShell'

    # The stack: forge init makes ~/stack (or clones your own).
    if (Test-Path -LiteralPath (Join-Path $stack 'config\forge.json')) {
        Say "the stack is already at $stack, kept"
    } else {
        if ($From) { & (Join-Path $bin 'forge.cmd') init --yes --from $From } else { & (Join-Path $bin 'forge.cmd') init --yes }
        if ($LASTEXITCODE -ne 0) { Stop-Install "forge init failed (exit $LASTEXITCODE): its output is above; run forge doctor" }
        Say "forge init made the stack at $stack"
        $changed = $true
    }

    if (-not $changed) { Say 'nothing changed: forge is already installed' }
    if (-not $sessionHad) {
        Say "this session started before $bin was on PATH, so its shells do not find forge yet: a new terminal does, and so does the agent once restarted. Until then run it by its path: ~/.local/bin/forge in Git Bash, $bin\forge.cmd in PowerShell."
    }
    Write-Host @'
install.ps1: next steps for the agent, each a run of forge (none writes into ~/stack or ~/.forge by the shell):
  forge plugin add danitrrga/fwx
  forge project add <dir>
  forge doctor
A session profile comes from `forge new @NAME`; `forge start @NAME` needs one, so it is not a step here.
Any other change in ~/stack or ~/.forge is made with your file tools from a session of the forge project (~/.forge/engine): the guard refuses shell writes there.
'@
}

if (-not $Source) { Install-Forge -From $From }
