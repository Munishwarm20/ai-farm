# AGRO AI — Smart Farming Intelligence

AGRO AI is a modular Flask web application for authenticated farm records, crop recommendations, yield estimates, irrigation guidance, weather forecasts, plant-image screening, and an AI farming assistant.

> **Model and service transparency:** Crop recommendations and yield estimates use scikit-learn models trained at runtime from the included **synthetic portfolio demonstration data**. They are not validated agronomic tools. Disease screening never invents results: it is disabled until a real trained Keras model and matching label list are configured. Live weather and chat require their respective provider API keys. Irrigation is a disclosed rule-based estimate, not an AI model or sensor integration.

## Requirements

- Python 3.10 or later
- MySQL 8+ for a MySQL deployment (SQLite is used by default for a quick local run)
- Optional: OpenWeather API key, an OpenAI-compatible chat API key, and a trained Keras image-classification model

## Install and run in VS Code

Open this project folder in VS Code, then use its integrated PowerShell terminal:

```powershell
py -3 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
Copy-Item .env.example .env
```

Set a unique `SECRET_KEY` in `.env`. To use MySQL, create a database and application user, then set:

```text
DATABASE_URL=mysql+pymysql://agro_user:your_password@localhost:3306/agro_ai?charset=utf8mb4
```

For local evaluation, leave `DATABASE_URL` blank; the app creates `instance/agro_ai.db` automatically. Set `SESSION_COOKIE_SECURE=true` when serving over HTTPS. Keep `.env`, uploaded images and production database backups private.

Start the app:

```powershell
python app.py
```

Open <http://127.0.0.1:5000>, create an account, and use the sidebar to try each module. The authenticated dashboard URL is `/aifarm`; `/dashboard` redirects to it for compatibility. Tables are created automatically on startup. For production schema changes, introduce Flask-Migrate/Alembic rather than relying on `create_all`.

Run the focused automated checks:

```powershell
pytest -q
```

## Deploy on Render

The included [render.yaml](./render.yaml) describes a public Python web service and its health check. Render's free web service filesystem is temporary, so configure an **external persistent MySQL database** before deploying; Render does not provide a managed MySQL database in this blueprint. Create a database with a MySQL provider, then use its TLS-enabled connection URL in the Render `DATABASE_URL` environment variable:

```text
mysql+pymysql://USER:PASSWORD@HOST:PORT/DATABASE?charset=utf8mb4
```

1. Create a **public** GitHub repository and push this project. `.env`, databases, virtual environments, caches and uploaded files are excluded by `.gitignore`.
2. In Render, choose **New → Blueprint**, connect the repository, and deploy the detected `render.yaml`.
3. Set the required `DATABASE_URL` to your MySQL provider's connection string. Render generates `SECRET_KEY`; optional weather/chat keys can be added in the service environment settings.
4. Wait for `/health` to pass, then open the Render service's `onrender.com` URL and register an account.

The Render free web service may sleep when idle and cold-start on the next visit. Uploaded leaf images on the included `/tmp` path are temporary and are not retained across restarts. Add a paid persistent disk or object storage before relying on image retention. Do not put database/API credentials in the public repository or chat.

## Optional integrations

### Weather

Create an OpenWeather API key and set `WEATHER_API_KEY` in `.env`. The weather page sends the entered city to the backend forecast API; no key is sent to the browser. Forecast requests use a bounded timeout.

### AI farming assistant

Set `AI_API_KEY`, and if needed `AI_API_URL` and `AI_MODEL`, for an OpenAI-compatible chat-completions API. The key is used only server-side. Chat content is stored against the signed-in user in `chat_history`. Without credentials the app reports the assistant as unavailable; it does not fabricate an AI answer.

### Disease model

Provide a trained TensorFlow/Keras classifier model and a JSON list of class labels in the exact model-output order, then set:

```text
DISEASE_MODEL_PATH=path/to/your/model.keras
DISEASE_LABELS_PATH=path/to/labels.json
```

Install a compatible TensorFlow build separately for your operating system/Python version. OpenCV reads and resizes the image; the current inference adapter expects RGB 224×224 inputs normalized to `[0,1]` and a one-dimensional probability output matching the labels list. Check the model's preprocessing and output contract before enabling it. An absent model, invalid model, or low-confidence result is reported explicitly. No pretrained weights or disease dataset are bundled.

## Data, privacy and limitations

- Crop/yield example CSVs live in `dataset/`; both are small synthetic examples for demonstrating an end-to-end sklearn workflow.
- Account password hashes, profile data and each farmer's soil, disease, irrigation, yield and chat records are stored in SQL tables. The CSV export is restricted to the signed-in user's records.
- Uploaded images are validated as images and stored in per-user folders under `uploads/`. Configure storage quotas, retention and access controls before public deployment.
- HTTPS, a production WSGI server, database backups, rate limiting, monitoring and reviewed database migrations are required before production use.
- Recommendations and estimates are educational decision support only; consult locally validated agricultural advice.

## Project map

```text
app.py                    Flask app factory, error handlers and extensions
config.py                 Environment and database configuration
database/models.py        SQLAlchemy account and farm-record tables
routes/auth.py            Account registration, login and logout
routes/main.py            Dashboard and authenticated JSON/report endpoints
services/ml_service.py    Trained scikit-learn demo recommendation/yield models
services/vision_service.py Optional real Keras inference adapter
services/weather_service.py OpenWeather forecast integration
services/assistant_service.py Backend-only AI chat integration
templates/                Responsive pages and authenticated dashboard modules
static/css/style.css      Responsive visual design
static/css/dashboard.css  Dashboard data visualization details
static/js/dashboard.js    Charts and dashboard interactions
static/images/            Original local agricultural illustration
dataset/                  Clearly identified synthetic demonstration records
tests/                    Focused application and model tests
uploads/                  Per-user image uploads (created on first run)
```
