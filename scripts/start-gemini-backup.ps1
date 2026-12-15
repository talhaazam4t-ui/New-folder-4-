# Launch Official Google Gemini CLI inside the TaloxTech Repository
# Uses your separate free daily Google account quota (1,000 requests/day)
# and automatically reads GEMINI.md at the repository root.

$RepoPath = "D:\workspace\teloxtech_saas_environment_setup"
Set-Location $RepoPath
$env:NODE_OPTIONS = "--max-old-space-size=1024"

Write-Host "==========================================================" -ForegroundColor Cyan
Write-Host " TaloxTech Backup AI Engineer (Google Gemini CLI)" -ForegroundColor Green
Write-Host " Repo: $RepoPath" -ForegroundColor Gray
Write-Host " Auto-Deploy: Any 'git push origin master' updates live VPS" -ForegroundColor Yellow
Write-Host "==========================================================" -ForegroundColor Cyan

gemini
