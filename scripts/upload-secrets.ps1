# Секреты: локальный файл → GitHub Secrets
#
# Запускать из корня репозитория:
#   powershell -ExecutionPolicy Bypass -File scripts\upload-secrets.ps1
#
# Скрипт читает secrets.local.txt (формат NAME=value, по одному на строку),
# заливает значения через gh secret set и удаляет файл. Значения НИКОГДА не
# печатаются в консоль. Файл добавлен в .gitignore и в репозиторий не попадает.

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
    "AI_BOT_TOKEN", "AI_BOT_CHAT",
    "DEV_BOT_TOKEN", "DEV_BOT_CHAT",
    "PRINT_BOT_TOKEN", "PRINT_BOT_CHAT"
)

$uploaded = 0
foreach ($line in Get-Content -Encoding UTF8 $File) {
    $trimmed = $line.Trim()
    if (-not $trimmed -or $trimmed.StartsWith("#")) { continue }

    $idx = $trimmed.IndexOf("=")
    if ($idx -lt 1) { continue }

    $name = $trimmed.Substring(0, $idx).Trim()
    $value = $trimmed.Substring($idx + 1).Trim()

    if ($allowed -notcontains $name) {
        Write-Host "  пропуск неизвестного ключа: $name" -ForegroundColor DarkYellow
        continue
    }
    if ([string]::IsNullOrWhiteSpace($value) -or $value -like "*ВСТАВЬ*") {
        Write-Host "  $name — пусто, пропущено" -ForegroundColor DarkGray
        continue
    }

    $value | gh secret set $name --repo $Repo
    Write-Host "  $name — OK" -ForegroundColor Green
    $uploaded++
    $value = $null
}

if ($ResumeFile -and (Test-Path $ResumeFile)) {
    Get-Content -Raw -Encoding UTF8 $ResumeFile | gh secret set RESUME_TEXT --repo $Repo
    Write-Host "  RESUME_TEXT — OK" -ForegroundColor Green
    $uploaded++
}

Remove-Item $File -Force
Write-Host ""
Write-Host "Загружено секретов: $uploaded. Файл $File удалён." -ForegroundColor Cyan
Write-Host "Проверка: gh secret list --repo $Repo" -ForegroundColor DarkGray
