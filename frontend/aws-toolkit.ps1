param(
    [ValidateSet('Install', 'Verify')]
    [string]$Action = 'Verify',
    [string]$ProfileName = 'ktssc'
)

$ErrorActionPreference = 'Stop'
$aws = (Get-Command aws.exe -ErrorAction SilentlyContinue).Source
if (!$aws) { $aws = "$HOME\AppData\Local\Programs\Amazon\AWSCLIV2\aws.exe" }
if (!(Test-Path $aws)) { throw 'Install AWS CLI v2 first.' }
if ($ProfileName -notmatch '^[a-zA-Z0-9_-]+$') { throw 'Invalid profile name' }
$tools = Join-Path $PSScriptRoot '.aws-tools'
$skill = "$tools\.agents\skills\aws-amplify"
$dest = "$PSScriptRoot\.agents\skills\aws-amplify"
$config = "$tools\.codex\config.toml"
$saved = @{}
foreach ($name in 'USERPROFILE','HOME','CODEX_HOME','AWS_PROFILE','AWS_CONFIG_FILE','AWS_SHARED_CREDENTIALS_FILE','AWS_LOGIN_CACHE_DIRECTORY') {
    $saved[$name] = [Environment]::GetEnvironmentVariable($name)
}
try {
    # Keep AWS authentication separate from the Toolkit installation.
    if (!$env:AWS_CONFIG_FILE) { $env:AWS_CONFIG_FILE = "$env:USERPROFILE\.aws\config" }
    if (!$env:AWS_SHARED_CREDENTIALS_FILE) { $env:AWS_SHARED_CREDENTIALS_FILE = "$env:USERPROFILE\.aws\credentials" }
    if (!$env:AWS_LOGIN_CACHE_DIRECTORY) { $env:AWS_LOGIN_CACHE_DIRECTORY = "$env:USERPROFILE\.aws\login\cache" }
    $env:AWS_PROFILE = $ProfileName
    $env:USERPROFILE = $env:HOME = $tools
    $env:CODEX_HOME = "$tools\.codex"
    if ($Action -eq 'Install') {
        New-Item -ItemType Directory -Force $env:CODEX_HOME | Out-Null
        if (!(Test-Path $config)) {
            & $aws configure agent-toolkit --yes --no-auto-update
            if ($LASTEXITCODE) { throw 'Toolkit setup failed' }
        }
        if (!(Test-Path "$skill\SKILL.md")) {
            & $aws agent-toolkit add-skill --skill-name aws-amplify --agent codex
            if ($LASTEXITCODE) { throw 'Amplify installation failed' }
        }
        if (!(Test-Path $dest)) {
            New-Item -ItemType Directory -Force (Split-Path $dest) | Out-Null
            Copy-Item -LiteralPath $skill -Destination $dest -Recurse
        }
        if ((Test-Path $config) -and !(Select-String -Path $config -SimpleMatch '[mcp_servers.aws-mcp.env]' -Quiet)) {
            Add-Content -Path $config -Value "`n[mcp_servers.aws-mcp.env]`nAWS_MCP_PROXY_PROFILES = `"$ProfileName`"" -Encoding utf8
        }
    }
    $result = & $aws agent-toolkit list-installed-skills --agent codex --output json | ConvertFrom-Json
    $installed = $result.skills | Where-Object name -eq 'aws-amplify'
    if (!$installed -or !(Test-Path "$dest\SKILL.md")) { throw 'Run Install first.' }
    $hash = (Get-FileHash "$skill\SKILL.md").Hash
    if ($hash -ne (Get-FileHash "$dest\SKILL.md").Hash) { throw 'Project skill differs from installed skill.' }
    $version = (Get-Content "$skill\.aws-skill-metadata" -Raw | ConvertFrom-Json).version
    & $aws --version
    Write-Output "AWS Agent Toolkit / Codex / aws-amplify $version"
    Write-Output "SKILL.md SHA256 $hash"
} finally {
    foreach ($name in $saved.Keys) { [Environment]::SetEnvironmentVariable($name, $saved[$name]) }
}
