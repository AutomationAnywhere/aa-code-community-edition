# One-command install of the AA Code CE plugin from THIS folder (no GitHub needed). Windows PowerShell.
# Unzip into your home folder first (and leave it there) (e.g. C:\Users\you\automation-anywhere). Re-run with a newer version to update.
$ErrorActionPreference = "Stop"
$Dir = Split-Path -Parent $MyInvocation.MyCommand.Path

# Find Claude Code. The Claude DESKTOP app does not install the `claude` command, and a terminal opened before installing it
# may not see it yet.
$Claude = $null
$cmd = Get-Command claude -ErrorAction SilentlyContinue
if ($cmd) { $Claude = $cmd.Source }
if (-not $Claude) {
  foreach ($c in @("$HOME\.local\bin\claude.exe", "$HOME\.local\bin\claude", "$HOME\.claude\local\claude.exe", "$env:APPDATA\npm\claude.cmd", "$env:LOCALAPPDATA\Programs\claude\claude.exe", "$env:LOCALAPPDATA\AnthropicClaude\claude.exe")) {
    if (Test-Path $c) { $Claude = $c; break }
  }
}
if (-not $Claude) {
  Write-Host "I can't find the Claude Code command-line tool (claude)."
  Write-Host "  * The Claude DESKTOP app is separate and does not include it. Install Claude Code by following:"
  Write-Host "        https://code.claude.com/docs/en/setup"
  Write-Host "    then close this window, open a NEW PowerShell window, check  claude --version , and run this script again."
  Write-Host "  * If you already installed it, open a NEW PowerShell window and run:  claude --version"
  Write-Host "    If that says it is not recognized, add the install folder to PATH (Settings > System > About > Advanced system settings > Environment Variables) and re-run this script."
  exit 1
}
if (-not $cmd) { Write-Host "Note: found Claude Code at $Claude, but it is not on your PATH, so typing 'claude' won't work yet." }
Write-Host "==> Using Claude Code at $Claude"
# Find a working Python 3.9+ (the Microsoft Store "python" stub and old installs can shadow a good one).
$Py = $null
foreach ($cand in @(@("py","-3"), @("python"), @("python3"))) {
  $cmd = Get-Command $cand[0] -ErrorAction SilentlyContinue
  if (-not $cmd) { continue }
  $extra = @(); if ($cand.Count -gt 1) { $extra = $cand[1..($cand.Count-1)] }
  & $cmd.Source @extra -c "import sys; sys.exit(0 if sys.version_info >= (3,9) else 1)" 2>$null
  if ($LASTEXITCODE -eq 0) { $Py = @{ Source = $cmd.Source; Extra = $extra }; break }
}
if (-not $Py) { Write-Host "Python 3.9 or newer wasn't found. Install it from https://www.python.org/downloads/ (tick 'Add python.exe to PATH'), open a NEW PowerShell window, and re-run."; exit 1 }
Write-Host ("==> Using " + (& $Py.Source @($Py.Extra) -V 2>&1) + " at " + $Py.Source)

Write-Host "==> Installing Python dependency (requests)"
& $Py.Source @($Py.Extra) "$Dir\scripts\setup.py" install-deps
if ($LASTEXITCODE -ne 0) { Write-Host "Could not install the Python dependency; see the message above."; exit 1 }

$Market = (Get-Content "$Dir\.claude-plugin\marketplace.json" | ConvertFrom-Json).name
$Plugin = (Get-Content "$Dir\.claude-plugin\plugin.json" | ConvertFrom-Json).name

Write-Host "==> Registering this folder with Claude Code"
& $Claude plugin marketplace add "$Dir" 2>&1 | Out-Null
& $Claude plugin marketplace update $Market 2>&1 | Out-Null
Write-Host "==> Installing / updating the plugin"
& $Claude plugin install "$Plugin@$Market" 2>&1 | Select-Object -Last 2
& $Claude plugin update "$Plugin@$Market" 2>&1 | Select-Object -Last 2
Write-Host ""
& $Claude plugin list
Write-Host ""
$OldPlugin = "aa-automation-builder"   # the name before the rename
if ((& $Claude plugin list 2>$null | Out-String) -match $OldPlugin) {
  Write-Host "NOTE: the old plugin ($OldPlugin) is still installed. Remove it so the two do not both run:"
  Write-Host "  claude plugin uninstall $OldPlugin@$OldPlugin-marketplace"
  Write-Host ""
}
if ((& $Claude plugin list 2>$null | Out-String) -match "aa-code-ce@") {   # the name before 3.0.0
  Write-Host "NOTE: the plugin's previous name (aa-code-ce) is still installed. Remove it so the two do not both run:"
  Write-Host "  claude plugin uninstall aa-code-ce@aa-code-ce-marketplace"
  Write-Host "  claude plugin marketplace remove aa-code-ce-marketplace"
  Write-Host "  (then you can delete the old $HOME\aa-code-ce folder; your settings in $HOME\.aa-code-ce are kept)"
  Write-Host ""
}
if ((Test-Path "$HOME\.aa-code-ce\config.json") -or (Test-Path "$HOME\.$OldPlugin\config.json")) {
  Write-Host "Done. This was an UPDATE/re-install: your Control Room connection, settings and learnings were kept"
  Write-Host "($HOME\.aa-code-ce; anything saved under the old name is copied over the first time the plugin runs). Just restart Claude Code -- no need to onboard again."
} else {
  Write-Host "Done. Restart Claude Code, then type:  /automation-anywhere:onboarding   (one-time setup)"
}
