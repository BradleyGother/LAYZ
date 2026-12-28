@echo off
setlocal
cd /d "%~dp0"
if not exist ".upgrade-test" mkdir ".upgrade-test"

echo Checking Python 3.14...
py -3.14 --version
if errorlevel 1 (
  echo Python 3.14 is not installed. Install the official x64 Python 3.14.11 runtime first.
  exit /b 1
)
if not exist ".upgrade-test\python314\Scripts\python.exe" py -3.14 -m venv ".upgrade-test\python314"
".upgrade-test\python314\Scripts\python.exe" -m pip install --upgrade pip
".upgrade-test\python314\Scripts\python.exe" -m pip install -r requirements-python314.txt
if errorlevel 1 goto failed
".upgrade-test\python314\Scripts\python.exe" -m compileall -q "..\v6.0"
if errorlevel 1 goto failed
pushd "..\v6.0"
"..\v6.0-upgrade-candidates\.upgrade-test\python314\Scripts\python.exe" -m pytest tests -q
if errorlevel 1 (popd & goto failed)
popd

echo Checking Python 3.15...
py -3.15 --version
if errorlevel 1 (
  echo Python 3.15 is not installed. Install the official x64 Python 3.15.3 runtime first.
  exit /b 1
)
if not exist ".upgrade-test\python315\Scripts\python.exe" py -3.15 -m venv ".upgrade-test\python315"
".upgrade-test\python315\Scripts\python.exe" -m pip install --upgrade pip
".upgrade-test\python315\Scripts\python.exe" -m pip install -r requirements-python315.txt
if errorlevel 1 goto failed
"..\.upgrade-test\python315\Scripts\python.exe" -m compileall -q "..\v6.0"
if errorlevel 1 goto failed
pushd "..\v6.0"
"..\v6.0-upgrade-candidates\.upgrade-test\python315\Scripts\python.exe" -m pytest tests -q
if errorlevel 1 (popd & goto failed)
popd
echo PASS: Both isolated Python profiles passed.
exit /b 0

:failed
echo BLOCKED: A candidate Python dependency or LAZY test failed.
exit /b 1
