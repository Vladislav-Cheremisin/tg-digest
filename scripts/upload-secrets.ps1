# Секреты: локальный файл → GitHub Secrets
#
#   powershell -ExecutionPolicy Bypass -File scripts\upload-secrets.ps1
#
# Читает secrets.local.txt (формат NAME=value), заливает через gh secret set,
# удаляет файл. Значения не печатаются в консоль.
#
# Если *_CHAT указан как AUTO (или пуст), скрипт сам достанет chat_id через
# getUpdates — достаточно один раз написать своему боту в Telegram.

param(
    [string]$Repo = "Vladislav-Cheremisin/tg-digest",
    [string]$File = "secrets.local.txt",
    [string]$ResumeFile = ""
)

$ErrorActionPreference = "Stop"

if (-not (Get-Command gh -ErrorAction SilentlyContinue)) {
    Write-Host "gh не найден в PATH. Перезапусти терминал." -ForegroundColor Red
    exit 1
}
if (-not (Test-Path $File)) {
    Write-Host "Нет файла $File" -ForegroundColor Red
    exit 1
}

$allowed = @(
    "DEEPSEEK_API_KEY",
    "SCHEDULE_TOKEN",
    "AI_BOT_TOKEN", "AI_BOT_CHAT",
    "DEV_BOT_TOKEN", "DEV_BOT_CHAT",
    "PRINT_BOT_TOKEN", "PRINT_BOT_CHAT"
)
$bots = @(
    @{ Token = "AI_BOT_TOKEN"; Chat = "AI_BOT_CHAT"; Label = "ИИ-модели" },
    @{ Token = "DEV_BOT_TOKEN"; Chat = "DEV_BOT_CHAT"; Label = "Развитие" },
    @{ Token = "PRINT_BOT_TOKEN"; Chat = "PRINT_BOT_CHAT"; Label = "3D-печать" }
)

# ------------------------------------------------------------------ parse file
$values = @{}
foreach ($line in Get-Content -Encoding UTF8 $File) {
    $trimmed = $line.Trim()
    if (-not $trimmed -or $trimmed.StartsWith("#")) { continue }
    $idx = $trimmed.IndexOf("=")
    if ($idx -lt 1) { continue }
    $name = $trimmed.Substring(0, $idx).Trim()
    $value = $trimmed.Substring($idx + 1).Trim()
    if ($allowed -notcontains $name) {
        Write-Host "  неизвестный ключ пропущен: $name" -ForegroundColor DarkYellow
        continue
    }
    if ($value -and $value -notlike "*ВСТАВЬ*") { $values[$name] = $value }
}

# ------------------------------------------------------------- resolve chat ids
function Resolve-ChatId {
    param([string]$Token)

    try {
        $resp = Invoke-RestMethod -Uri "https://api.telegram.org/bot$Token/getUpdates" `
            -TimeoutSec 25 -ErrorAction Stop
    }
    catch {
        return @{ Ok = $false; Reason = "getUpdates: $($_.Exception.Message)" }
    }

    if (-not $resp.ok) {
        return @{ Ok = $false; Reason = "$($resp.description)" }
    }
    if ($resp.result.Count -eq 0) {
        return @{ Ok = $false; Reason = "боту ещё никто не писал" }
    }

    $chats = @()
    foreach ($update in $resp.result) {
        $chat = $null
        if ($update.message) { $chat = $update.message.chat }
        elseif ($update.channel_post) { $chat = $update.channel_post.chat }
        elseif ($update.my_chat_member) { $chat = $update.my_chat_member.chat }
        if ($chat) {
            $chats += [pscustomobject]@{
                Id    = [string]$chat.id
                Title = ($chat.title, $chat.username, $chat.first_name -ne $null |
                          Where-Object { $_ } | Select-Object -First 1)
            }
        }
    }
    if ($chats.Count -eq 0) {
        return @{ Ok = $false; Reason = "в апдейтах нет chat_id" }
    }

    $last = $chats[-1]
    return @{ Ok = $true; Id = $last.Id; Title = $last.Title }
}

foreach ($bot in $bots) {
    $token = $values[$bot.Token]
    if (-not $token) { continue }

    $current = $values[$bot.Chat]
    if ($current -and $current -ne "AUTO") { continue }

    $resolved = Resolve-ChatId -Token $token
    if ($resolved.Ok) {
        $values[$bot.Chat] = $resolved.Id
        $who = if ($resolved.Title) { " ($($resolved.Title))" } else { "" }
        Write-Host "  $($bot.Label): chat_id = $($resolved.Id)$who" -ForegroundColor Green
    }
    else {
        Write-Host "  $($bot.Label): chat_id не определён — $($resolved.Reason)" -ForegroundColor DarkYellow
        Write-Host "    напиши боту /start в Telegram и запусти скрипт снова" -ForegroundColor DarkGray
    }
}

# -------------------------------------------------------------------- upload
Write-Host ""
$uploaded = 0
foreach ($key in $allowed) {
    if (-not $values.ContainsKey($key)) { continue }
    if ($key -like "*_CHAT" -and $values[$key] -eq "AUTO") {
        Write-Host "  $key — AUTO, определится при первом запуске бота" -ForegroundColor DarkGray
        continue
    }
    $values[$key] | gh secret set $key --repo $Repo
    Write-Host "  $key — OK" -ForegroundColor Green
    $uploaded++
}

# Многострочные секреты: персоны и резюме. Передаются через файл, без эха.
$personas = @{
    "PERSONA_AI"    = "personas\ai.txt"
    "PERSONA_DEV"   = "personas\dev.txt"
    "PERSONA_PRINT" = "personas\print.txt"
}
foreach ($name in $personas.Keys) {
    $path = $personas[$name]
    if (Test-Path $path) {
        cmd /c "gh secret set $name --repo $Repo < `"$path`""
        Write-Host "  $name — OK ($path)" -ForegroundColor Green
        $uploaded++
    }
}

if (-not $ResumeFile -and (Test-Path "resume.local.txt")) { $ResumeFile = "resume.local.txt" }
if ($ResumeFile -and (Test-Path $ResumeFile)) {
    cmd /c "gh secret set RESUME_TEXT --repo $Repo < `"$ResumeFile`""
    Write-Host "  RESUME_TEXT — OK ($ResumeFile)" -ForegroundColor Green
    $uploaded++
}

$values.Clear()
Remove-Item $File -Force

Write-Host ""
Write-Host "Загружено: $uploaded. Файл $File удалён." -ForegroundColor Cyan
Write-Host "Проверка: gh secret list --repo $Repo" -ForegroundColor DarkGray
