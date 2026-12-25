$ErrorActionPreference = 'Stop'
$root = $PSScriptRoot
python -m PyInstaller --noconfirm --clean --onefile --windowed `
  --name 'Fortuna Wheel' `
  --icon (Join-Path $root 'fortuna.ico') `
  --add-data "$(Join-Path $root 'fortuna.ico');." `
  --distpath (Join-Path $root 'dist') `
  --workpath (Join-Path $root 'build') `
  --specpath (Join-Path $root 'build') `
  (Join-Path $root 'fortune_wheel.py')
