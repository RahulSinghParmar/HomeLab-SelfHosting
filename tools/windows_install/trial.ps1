$ErrorActionPreference = 'Stop'
if($env:RUNNER_ENVIRONMENT -ne 'github-hosted' -or $env:RUNNER_OS -ne 'Windows' -or $env:GITHUB_ACTIONS -ne 'true'){throw 'Fresh Windows runner only'}
Get-CimInstance Win32_OperatingSystem | Select-Object Caption,Version
Get-PSDrive -PSProvider FileSystem | Select-Object Name,@{Name='FreeGiB';Expression={[int]($_.Free/1GB)}}
wsl.exe --version
$base=$env:RUNNER_TEMP
$file=Join-Path $base 'ubuntu.tar'
$local=Join-Path $base 'wsl-local'
if (Test-Path $local){throw 'Nonempty machine'}
curl.exe -fsSL --retry 3 --max-time 320 https://releases.ubuntu.com/24.04.5/ubuntu-24.04.5-wsl-amd64.wsl -o $file
if($LASTEXITCODE -or (Get-FileHash $file).Hash -ne 'bb415d824822c4b878125729af451a5d18fb13d1cf5cbed9a7393ad64ac6039e'){throw 'Expected the Ubuntu 24.04 image pinned in Microsoft WSL catalog'}
wsl.exe --import TrialUbuntu $local $file --version 2
if($LASTEXITCODE){throw 'WSL import'}
$converted=($base.Replace('\','/').Substring(2))
$guest='/mnt/'+$base.Substring(0,1).ToLower()+$converted
$build="$PSScriptRoot".Replace('\','/')
$harness='/mnt/'+$build.Substring(0,1).ToLower()+$build.Substring(2)
wsl.exe -d TrialUbuntu -u root -- bash "$harness/ubuntu.sh" "$guest" "$harness" "$env:RUNNER_ENVIRONMENT"
if($LASTEXITCODE){throw 'WSL test failed'}
python -I -B "$PSScriptRoot/install.py"
if ($LASTEXITCODE){throw 'Installation or functional checks failed'}
