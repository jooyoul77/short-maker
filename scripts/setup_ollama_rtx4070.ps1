# RTX 4070 12GB Ollama setup.
# q8_0 KV cache requires flash attention
param([switch]$DryRun)
$ErrorActionPreference = "Stop"
$envVars = @(
    "OLLAMA_FLASH_ATTENTION=1",
    "OLLAMA_KV_CACHE_TYPE=q8_0",
    "OLLAMA_NUM_PARALLEL=1"
)
foreach ($entry in $envVars) {
    $parts = $entry -split "=", 2
    $name = $parts[0]
    $value = $parts[1]
    if ($DryRun) {
        Write-Output "DRYRUN set $name=$value"
    } else {
        [Environment]::SetEnvironmentVariable($name, $value, "User")
        Write-Output "set $name=$value"
    }
}
if (-not (Get-Command ollama -ErrorAction SilentlyContinue)) {
    Write-Output "ollama not found"
    exit 1
}
$list = (ollama list | Out-String)
$Base = $null
if ($list.Contains("qwen2.5-coder:14b")) {
    $Base = "qwen2.5-coder:14b"
} elseif ($list.Contains("qwen3:14b")) {
    $Base = "qwen3:14b"
} else {
    Write-Output "No base model. Run ollama pull qwen2.5-coder:14b yourself, then retry."
    exit 1
}
$src = Join-Path $PSScriptRoot "..\docs\specs\Modelfile.my-coder"
$text = Get-Content -Raw -Encoding UTF8 $src
$text = $text.Replace("{{BASE}}", $Base)
if ($text.Contains("{{")) {
    Write-Output "Unresolved placeholder in Modelfile template"
    exit 1
}
$tmp = Join-Path $env:TEMP "Modelfile.my-coder"
[System.IO.File]::WriteAllText($tmp, $text, (New-Object System.Text.UTF8Encoding $false))
if ($DryRun) {
    Write-Output "DRYRUN base=$Base"
    Write-Output "DRYRUN ollama create my-coder -f $tmp"
} else {
    & ollama create my-coder -f $tmp
}
Write-Output "1) Restart Ollama"
Write-Output "2) In a new cmd: echo %OLLAMA_FLASH_ATTENTION%"
Write-Output "3) ollama run my-coder"
