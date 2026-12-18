$ErrorActionPreference = 'Stop'
if($env:RUNNER_ENVIRONMENT -ne 'github-hosted' -or $env:RUNNER_OS -ne 'Windows' -or $env:GITHUB_ACTIONS -ne 'true'){throw 'Fresh Windows runner only'}
Get-CimInstance Win32_OperatingSystem | Select-Object Caption,Version
$volumes = Get-PSDrive -PSProvider FileSystem | Where-Object { $_.Name -in @('C','D') } | Sort-Object Free -Descending
foreach($v in $volumes){Write-Output "Disk $($v.Name) $([int]($v.Free/1GB)) GiB free"}
wsl.exe --version
$base=$env:RUNNER_TEMP
$file=Join-Path $base 'ubuntu.tar'
$local=Join-Path $base 'wsl-local'
if($env:APP_NAME -eq 'all'){
    # The imported distribution is discarded with the machine. Keep its virtual
    # disk on the larger drive and leave room for the Windows runner.
    $local = Join-Path $volumes[0].Root ('TrialUbuntu-' + [guid]::NewGuid().ToString('N'))
    if($volumes[0].Free -lt 32GB){throw 'Insufficient space for a simultaneous install'}
    $config = Join-Path $HOME '.wslconfig'
    if(!(Test-Path $config) -and (Get-CimInstance Win32_ComputerSystem).TotalPhysicalMemory -gt 14GB){
        @('[wsl2]','memory=11GB','swap=4GB') | Set-Content -LiteralPath $config -Encoding ascii
    }
}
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
