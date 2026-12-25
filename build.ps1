$ErrorActionPreference = 'Stop'
$root = $PSScriptRoot
python -m PyInstaller --noconfirm --clean --onefile --windowed `
  --name 'Fortune Wheel' `
  --icon (Join-Path $root 'fortune-wheel.ico') `
  --add-data "$(Join-Path $root 'fortune-wheel.ico');." `
  --distpath (Join-Path $root 'dist') `
  --workpath (Join-Path $root 'build') `
  --specpath (Join-Path $root 'build') `
  (Join-Path $root 'fortune_wheel.py')
