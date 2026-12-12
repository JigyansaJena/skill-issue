# Start backend (:8000) in a new window and the frontend (:5173) here.
Set-Location (Join-Path $PSScriptRoot "..")
Start-Process -FilePath "backend\.venv\Scripts\python.exe" -ArgumentList "-m","uvicorn","app.main:app","--app-dir","backend","--host","127.0.0.1","--port","8000"
Push-Location frontend; npx vite --host 127.0.0.1 --port 5173; Pop-Location
