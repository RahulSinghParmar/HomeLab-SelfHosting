$ErrorActionPreference = 'Stop'
if ($env:GITHUB_ACTIONS -ne 'true' -or $env:RUNNER_ENVIRONMENT -ne 'github-hosted' -or $env:RUNNER_OS -ne 'Windows') {throw 'Requires disposable Windows runner'}
Get-CimInstance Win32_OperatingSystem | Select-Object Caption,Version
Get-PSDrive -PSProvider FileSystem | Select-Object Name,@{Name='FreeGiB';Expression={[int]($_.Free/1GB)}}
wsl.exe --version
$service=Get-Service docker -ErrorAction SilentlyContinue
if($service -and $service.Status -eq 'Running'){
    $old = docker ps -aq
    if($LASTEXITCODE -or $old){throw 'Not an empty runner'}
    Stop-Service -Name docker
}
$msi=Join-Path $env:RUNNER_TEMP 'rd.msi'
curl.exe -fsSL --retry 3 --max-time 260 https://github.com/rancher-sandbox/rancher-desktop/releases/download/v1.25.0/Rancher.Desktop.Setup.1.25.0.msi -o $msi
if ($LASTEXITCODE -or (Get-FileHash $msi).Hash -ne '8e8a703cafc101495bfc9aecc515a91f9c781e572c39d93698bfa96655ec21f8'){throw 'Unexpected MSI'}
$install = Start-Process msiexec.exe -ArgumentList "/i ""$msi"" /qn /norestart ALLUSERS=1" -WindowStyle Hidden -Wait -PassThru
if ($install.ExitCode -ne 0){throw "MSI failed $($install.ExitCode)"}
$paths = @("$env:ProgramFiles\Rancher Desktop","$env:LOCALAPPDATA\Programs\Rancher Desktop","$env:LOCALAPPDATA\Programs\RancherDesktop")
$bin = Get-ChildItem -LiteralPath $paths -Filter rdctl.exe -Recurse -ErrorAction SilentlyContinue | Select-Object -First 1 -ExpandProperty DirectoryName
if (!$bin){throw 'Missing rdctl'}
$env:PATH="$bin;$env:PATH"
$bin | Out-File $env:GITHUB_PATH -Append -Encoding utf8
rdctl.exe version
rdctl.exe start --no-modal-dialogs --application.updater.enabled=false --application.start-in-background --container-engine.name=moby --kubernetes.enabled=false
if($LASTEXITCODE){throw 'Failed to start Rancher Desktop'}
for($attempt=0;$attempt -lt 60;$attempt++){
    Start-Sleep -Seconds 4
    $server=docker.exe info --format '{{.OSType}}/{{.Architecture}}' 2>$null
    if($LASTEXITCODE -eq 0 -and $server -in @('linux/x86_64','linux/amd64')){
        docker.exe version --format '{{.Client.Version}} / {{.Server.Version}}'
        docker.exe context show
        docker.exe compose version
        if($LASTEXITCODE -ne 0){throw 'Compose unavailable'}
        $existing=docker.exe ps -aq
        if($existing -or $LASTEXITCODE){throw 'Engine must have no containers'}
        Write-Output "Clean $server engine available through the Windows CLI"
        exit 0
    }
    if(($attempt%5) -eq 0){
        $state=rdctl.exe api /v1/backend_state 2>$null
        if($LASTEXITCODE -eq 0){Write-Output ($state | ConvertFrom-Json).vmState}
    }
}
wsl.exe --list --verbose
throw 'No Linux Docker engine'
