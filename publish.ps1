$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
$repo = 'MichaelZhuang521/NetOpsPilot'
function Run($exe, [string[]]$arguments) {
    & $exe @arguments
    if ($LASTEXITCODE -ne 0) { throw "$exe failed (exit $LASTEXITCODE)" }
}
foreach ($tool in @('git','gh','python')) { if (-not (Get-Command $tool -ErrorAction SilentlyContinue)) { throw "Install $tool first." } }
& gh auth status
if ($LASTEXITCODE -ne 0) { Run gh @('auth','login','--hostname','github.com','--git-protocol','https','--web') }
Run gh @('auth','setup-git')
Run python @('-m','venv','.venv')
$py = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
Run $py @('-m','pip','install','-r','requirements.txt')
Run $py @('-m','pytest','-q')
# Clone into a temporary directory to preserve remote history and avoid publishing local secrets.
$tmp = Join-Path ([System.IO.Path]::GetTempPath()) ('NetOpsPilot-' + [guid]::NewGuid())
Run gh @('repo','clone',$repo,$tmp)
$paths = @('app','frontend','ansible','examples','tests','.github','README.md','LICENSE','.gitignore','.env.example','requirements.txt','pyproject.toml','Dockerfile','docker-compose.yml','publish.ps1')
foreach ($p in $paths) { if (Test-Path -LiteralPath $p) { Copy-Item -LiteralPath $p -Destination $tmp -Recurse -Force } }
Push-Location $tmp
try {
    Run git @('add','--all')
    Run git @('diff','--cached','--stat')
    Run git @('diff','--cached','--check')
    Write-Host 'Review staged files for credentials, real device configurations and private data before publishing.'
    Run git @('diff','--cached')
    if ((Read-Host 'Publish these files publicly? Type YES') -cne 'YES') { throw 'Cancelled.' }
    & git diff --cached --quiet
    if ($LASTEXITCODE -eq 1) { Run git @('commit','-m','Publish NetOpsPilot MVP') } elseif ($LASTEXITCODE -ne 0) { throw 'Git diff failed.' }
    Run git @('push','origin','HEAD:main')
    $sha = (& git rev-parse HEAD).Trim()
    $runId = ''
    for ($i=0; $i -lt 24; $i++) {
        $runId = & gh run list --repo $repo --workflow tests.yml --commit $sha --event push --json databaseId --jq '.[0].databaseId // empty'
        if ($LASTEXITCODE -ne 0) { throw 'Cannot query CI.' }
        if ($runId) { break }; Start-Sleep -Seconds 5
    }
    if (-not $runId) { throw 'CI run not found; release not created. Check GitHub Actions.' }
    Run gh @('run','watch',"$runId",'--repo',$repo,'--exit-status')
    & gh release view v0.1.0 --repo $repo
    if ($LASTEXITCODE -ne 0) { Run gh @('release','create','v0.1.0','--repo',$repo,'--target',$sha,'--title','NetOpsPilot v0.1.0','--notes','Initial lab MVP. Not production validated.') }
    Run gh @('release','view','v0.1.0','--repo',$repo)
    Start-Process "https://github.com/$repo"
} finally { Pop-Location; Write-Host "Temporary checkout retained at $tmp" }
