$ErrorActionPreference='Stop'
$url='https://www.python.org/ftp/python/3.11.7/python-3.11.7-amd64.exe'
$out=Join-Path $env:TEMP 'python-installer.exe'
Write-Host "Downloading Python installer to $out"
Invoke-WebRequest -Uri $url -OutFile $out
Write-Host 'Running installer...'
Start-Process -FilePath $out -ArgumentList '/quiet','InstallAllUsers=1','PrependPath=1' -Wait
Start-Sleep -Seconds 2
$pyCmd = Get-Command python -ErrorAction SilentlyContinue
if(-not $pyCmd){
  if(Test-Path 'C:\Program Files\Python311\python.exe'){ $py='C:\Program Files\Python311\python.exe' }
  elseif(Test-Path 'C:\Program Files\Python311-32\python.exe'){ $py='C:\Program Files\Python311-32\python.exe' }
  else{ Write-Host 'Python not found after install'; exit 2 }
}else{ $py=$pyCmd.Source }
Write-Host "Using python at $py"
& $py -V
Write-Host 'Creating venv in backend\.venv'
& $py -m venv backend\.venv
$venvpy = Join-Path (Resolve-Path backend\.venv).Path 'Scripts\python.exe'
Write-Host 'Installing backend requirements'
& $venvpy -m pip install --upgrade pip
& $venvpy -m pip install -r backend\requirements.txt
Write-Host 'Starting backend with uvicorn'
Start-Process -FilePath $venvpy -ArgumentList '-m','uvicorn','main:app','--reload','--port','8000' -WorkingDirectory (Resolve-Path backend).Path
Start-Sleep -Seconds 2
Write-Host 'Starting frontend (npm run dev)'
Start-Process -FilePath 'cmd.exe' -ArgumentList '/c','cd frontend && npm run dev' -WorkingDirectory (Resolve-Path frontend).Path
Write-Host 'Done. Backend should be on http://localhost:8000 and frontend on http://localhost:3000'
