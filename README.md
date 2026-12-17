# Team CTK Dashboard

Complete bundle containing:
- `index.html` — Standalone & Flask-served Team CTK Dashboard (login, reseller/user bot quotas 1-100, token adder, server & numbered VC dropdowns, 0-2000% volume boost & audio filters, live console).
- `app.py` — Flask API backend with role authentication (`HUKUM` / `HUKUM1` admin default) and FFmpeg filter builder.
- `requirements.txt` — Python dependencies.
- `Dockerfile` — Render / Docker container setup with FFmpeg preinstalled.

## Deploy on Render
1. Upload all files to a GitHub repository root.
2. Create a **Web Service** on Render using **Docker** runtime.
3. Add environment variables `ADMIN_USER=HUKUM` and `ADMIN_PASS=HUKUM1`.
4. Deploy and open your Render URL.
