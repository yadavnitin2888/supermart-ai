@echo off
rem The targets of the Makefile for Windows without make. Usage: .\make demo
setlocal
cd /d "%~dp0backend"
set PY=.venv\Scripts\python
for %%t in (db-up db-reset build-vectors backend frontend test eval all demo demo-reset) do if "%~1"=="%%t" goto %%t
echo Usage: .\make db-up ^| db-reset ^| build-vectors ^| backend ^| frontend ^| test ^| eval ^| all ^| demo ^| demo-reset
exit /b 1

:db-up
docker compose --project-directory .. -f ../docker-compose.yml up -d --wait
exit /b

:db-reset
call :db-up || exit /b 1
%PY% ../db/seed.py --reset
exit /b

:build-vectors
%PY% -m app.ai.router.build_vectors || exit /b 1
%PY% -m app.ai.agents.db_agent.build_example_vectors
exit /b

:backend
%PY% -m uvicorn app.main:app --reload --port 8010
exit /b

:frontend
cd ..\frontend
npm run dev
exit /b

:test
%PY% -m ruff check --config pyproject.toml . ../db || exit /b 1
%PY% -m pytest -q || exit /b 1
pushd ..\frontend
call npm run lint || exit /b 1
call npm run build || exit /b 1
popd
exit /b 0

:eval
%PY% -m evals.run_eval || exit /b 1
%PY% -m pytest -q evals/test_billing_then_ask.py
exit /b

:all
call :db-reset || exit /b 1
call :build-vectors || exit /b 1
call :test || exit /b 1
call :eval
exit /b

:demo
call :db-up || exit /b 1
call :build-vectors || exit /b 1
call :demo-reset || exit /b 1
echo Now run ".\make backend" and ".\make frontend" in two terminals and open http://127.0.0.1:5183
exit /b 0

:demo-reset
%PY% ../db/seed.py --reset --demo
exit /b
