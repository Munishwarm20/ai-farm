import csv
import io
import logging
import math
import uuid
from datetime import date
from pathlib import Path

from flask import (
    Blueprint,
    Response,
    current_app,
    jsonify,
    redirect,
    render_template,
    request,
    url_for,
)
from flask_login import current_user, login_required
from PIL import Image, UnidentifiedImageError

from database import db
from database.models import (
    ChatMessage,
    Crop,
    DiseaseDetection,
    IrrigationRecord,
    SoilRecord,
    User,
    YieldPrediction,
)
from services.assistant_service import get_assistant_reply
from services.ml_service import (
    get_crop_recommendations,
    predict_yield,
)
from services.weather_service import get_weather
from services.vision_service import predict_disease

main_bp = Blueprint("main", __name__)
logger = logging.getLogger(__name__)


def _number(data, key, minimum, maximum):
    try:
        value = float(data[key])
    except (KeyError, TypeError, ValueError):
        raise ValueError(f"{key.replace('_', ' ').capitalize()} must be a number.")
    if not math.isfinite(value) or not minimum <= value <= maximum:
        raise ValueError(f"{key.replace('_', ' ').capitalize()} must be between {minimum} and {maximum}.")
    return value


@main_bp.get("/")
def home():
    if current_user.is_authenticated:
        return dashboard()
    return render_template("landing.html")


@main_bp.get("/aifarm")
@login_required
def dashboard():
    return render_template("dashboard.html", profile=current_user.profile)


@main_bp.get("/dashboard")
def legacy_dashboard_url():
    return redirect(url_for("main.dashboard"))


@main_bp.get("/api/dashboard")
@login_required
def dashboard_data():
    user_id = current_user.id
    latest_soil = (
        SoilRecord.query.filter_by(user_id=user_id)
        .order_by(SoilRecord.recorded_at.desc())
        .first()
    )
    return jsonify(
        farmers=User.query.count(),
        crops=Crop.query.filter_by(user_id=user_id).count(),
        detections=DiseaseDetection.query.filter_by(user_id=user_id).count(),
        soil_records=SoilRecord.query.filter_by(user_id=user_id).count(),
        irrigation_records=IrrigationRecord.query.filter_by(user_id=user_id).count(),
        yield_predictions=YieldPrediction.query.filter_by(user_id=user_id).count(),
        latest_soil=(
            {
                "nitrogen": latest_soil.nitrogen,
                "phosphorus": latest_soil.phosphorus,
                "potassium": latest_soil.potassium,
                "ph": latest_soil.ph,
                "recorded_at": latest_soil.recorded_at.strftime("%b %d"),
            }
            if latest_soil
            else None
        ),
        crops_list=[
            {
                "name": item.name,
                "area": item.area_hectares,
                "planted_at": item.planted_at.isoformat() if item.planted_at else None,
            }
            for item in Crop.query.filter_by(user_id=user_id)
            .order_by(Crop.created_at.desc())
            .limit(10)
            .all()
        ],
        recent_irrigation=[
            {
                "date": row.created_at.strftime("%b %d"),
                "moisture": row.soil_moisture_pct,
                "water": row.water_recommended_mm,
            }
            for row in IrrigationRecord.query.filter_by(user_id=user_id)
            .order_by(IrrigationRecord.created_at.desc())
            .limit(7)
            .all()[::-1]
        ],
        recent_yield=[
            {
                "crop": row.crop_name,
                "estimated": row.estimated_yield_tons,
                "historical": row.historical_yield_tons,
            }
            for row in YieldPrediction.query.filter_by(user_id=user_id)
            .order_by(YieldPrediction.created_at.desc())
            .limit(5)
            .all()[::-1]
        ],
        activity=[
            {"type": "Disease scan", "detail": item.prediction, "date": item.created_at.strftime("%b %d")}
            for item in DiseaseDetection.query.filter_by(user_id=user_id)
            .order_by(DiseaseDetection.created_at.desc())
            .limit(3)
            .all()
        ]
        + [
            {"type": "Yield estimate", "detail": f"{item.crop_name}: {item.estimated_yield_tons:.1f} t", "date": item.created_at.strftime("%b %d")}
            for item in YieldPrediction.query.filter_by(user_id=user_id)
            .order_by(YieldPrediction.created_at.desc())
            .limit(3)
            .all()
        ]
        + [
            {"type": "Irrigation check", "detail": f"{item.water_recommended_mm:.1f} mm advised", "date": item.created_at.strftime("%b %d")}
            for item in IrrigationRecord.query.filter_by(user_id=user_id)
            .order_by(IrrigationRecord.created_at.desc())
            .limit(3)
            .all()
        ],
    )


@main_bp.get("/api/crops")
@login_required
def crop_list():
    items = Crop.query.filter_by(user_id=current_user.id).order_by(Crop.created_at.desc()).all()
    return jsonify(
        crops=[
            {
                "id": item.id,
                "name": item.name,
                "area": item.area_hectares,
                "planted_at": item.planted_at.isoformat() if item.planted_at else None,
            }
            for item in items
        ]
    )


@main_bp.post("/api/crops")
@login_required
def add_crop():
    data = request.get_json(silent=True) or {}
    name = str(data.get("name", "")).strip()
    if not name or len(name) > 80:
        return jsonify(error="Enter a crop name up to 80 characters."), 400
    try:
        area = _number(data, "area", 0.01, 100000)
        planted_at = date.fromisoformat(data["planted_at"]) if data.get("planted_at") else None
    except (ValueError, TypeError):
        return jsonify(error="Enter a valid planting date and area."), 400
    crop = Crop(user_id=current_user.id, name=name, area_hectares=area, planted_at=planted_at)
    db.session.add(crop)
    db.session.commit()
    return jsonify(
        id=crop.id,
        name=crop.name,
        area=crop.area_hectares,
        planted_at=crop.planted_at.isoformat() if crop.planted_at else None,
    ), 201


@main_bp.post("/api/recommend")
@login_required
def recommend():
    data = request.get_json(silent=True) or {}
    try:
        features = {
            "N": _number(data, "nitrogen", 0, 300),
            "P": _number(data, "phosphorus", 0, 300),
            "K": _number(data, "potassium", 0, 300),
            "temperature": _number(data, "temperature", -10, 60),
            "humidity": _number(data, "humidity", 0, 100),
            "ph": _number(data, "ph", 0, 14),
            "rainfall": _number(data, "rainfall", 0, 5000),
        }
        recommendations = get_crop_recommendations(features)
        db.session.add(
            SoilRecord(
                user_id=current_user.id,
                nitrogen=features["N"],
                phosphorus=features["P"],
                potassium=features["K"],
                ph=features["ph"],
                temperature_c=features["temperature"],
                humidity_pct=features["humidity"],
                rainfall_mm=features["rainfall"],
            )
        )
        db.session.commit()
        return jsonify(recommendations=recommendations, model_note="Trained on the included synthetic demonstration dataset.")
    except ValueError as error:
        return jsonify(error=str(error)), 400
    except (OSError, RuntimeError) as error:
        logger.exception("Crop recommendation model failed")
        return jsonify(error="The recommendation model could not run. See the server log for details."), 503


@main_bp.post("/api/yield")
@login_required
def yield_estimate():
    data = request.get_json(silent=True) or {}
    try:
        area = _number(data, "area", 0.01, 100000)
        features = {
            "crop": str(data.get("crop", "")).strip().lower(),
            "area": area,
            "nitrogen": _number(data, "nitrogen", 0, 300),
            "phosphorus": _number(data, "phosphorus", 0, 300),
            "potassium": _number(data, "potassium", 0, 300),
            "ph": _number(data, "ph", 0, 14),
            "rainfall": _number(data, "rainfall", 0, 5000),
            "temperature": _number(data, "temperature", -10, 60),
            "historical_yield": _number(data, "historical_yield", 0, 100),
        }
        if not features["crop"] or len(features["crop"]) > 80:
            raise ValueError("Choose a crop name up to 80 characters.")
        result = predict_yield(features)
        db.session.add(
            YieldPrediction(
                user_id=current_user.id,
                crop_name=features["crop"].title(),
                area_hectares=area,
                estimated_yield_tons=result["estimated_yield_tons"],
                historical_yield_tons=result["historical_yield_tons"],
            )
        )
        db.session.commit()
        return jsonify(result)
    except ValueError as error:
        return jsonify(error=str(error)), 400
    except (OSError, RuntimeError) as error:
        logger.exception("Yield prediction model failed")
        return jsonify(error="The yield model could not run. See the server log for details."), 503


@main_bp.post("/api/irrigation")
@login_required
def irrigation():
    data = request.get_json(silent=True) or {}
    try:
        moisture = _number(data, "moisture", 0, 100)
        temperature = _number(data, "temperature", -10, 60)
        humidity = _number(data, "humidity", 0, 100)
    except ValueError as error:
        return jsonify(error=str(error)), 400
    deficit = max(0, 60 - moisture)
    heat_factor = 1 + max(0, temperature - 25) * 0.015
    humidity_factor = 1 - humidity * 0.003
    water_mm = round(min(40, max(0, deficit * 0.35 * heat_factor * humidity_factor)), 1)
    if moisture >= 60:
        advice = "Soil moisture is adequate. Recheck before watering."
    elif water_mm == 0:
        advice = "No irrigation is required right now."
    else:
        advice = f"Apply about {water_mm} mm of water gradually, then recheck soil moisture."
    db.session.add(
        IrrigationRecord(
            user_id=current_user.id,
            soil_moisture_pct=moisture,
            temperature_c=temperature,
            humidity_pct=humidity,
            water_recommended_mm=water_mm,
        )
    )
    db.session.commit()
    return jsonify(water_mm=water_mm, advice=advice, method="Rule-based estimate; verify with field conditions.")


@main_bp.post("/api/weather")
@login_required
def weather():
    data = request.get_json(silent=True) or {}
    city = str(data.get("city", "")).strip()
    if not city or len(city) > 100:
        return jsonify(error="Enter a location up to 100 characters."), 400
    try:
        return jsonify(get_weather(city, current_app.config["WEATHER_API_KEY"]))
    except RuntimeError as error:
        return jsonify(error=str(error)), 503
    except ValueError as error:
        return jsonify(error=str(error)), 404


@main_bp.post("/api/disease")
@login_required
def disease():
    upload = request.files.get("image")
    if not upload or not upload.filename:
        return jsonify(error="Choose a leaf image to analyze."), 400
    if Path(upload.filename).suffix.lower() not in {".jpg", ".jpeg", ".png", ".webp"}:
        return jsonify(error="Upload a JPG, PNG, or WebP image."), 400
    try:
        image = Image.open(upload.stream)
        image.verify()
        upload.stream.seek(0)
    except (UnidentifiedImageError, OSError):
        return jsonify(error="The uploaded file is not a valid image."), 400

    user_folder = Path(current_app.config["UPLOAD_FOLDER"]) / str(current_user.id)
    user_folder.mkdir(parents=True, exist_ok=True)
    image_name = f"{uuid.uuid4().hex}{Path(upload.filename).suffix.lower()}"
    saved_path = user_folder / image_name
    upload.save(saved_path)
    try:
        result = predict_disease(
            saved_path,
            current_app.config["DISEASE_MODEL_PATH"],
            current_app.config["DISEASE_LABELS_PATH"],
        )
    except (OSError, ValueError, RuntimeError) as error:
        logger.exception("Disease model inference failed")
        result = {
            "status": "model_error",
            "prediction": "Prediction unavailable",
            "confidence": None,
            "message": str(error),
        }
    db.session.add(
        DiseaseDetection(
            user_id=current_user.id,
            image_name=image_name,
            prediction=result["prediction"],
            confidence=result.get("confidence"),
            status=result["status"],
        )
    )
    db.session.commit()
    return jsonify(result)


@main_bp.post("/api/assistant")
@login_required
def assistant():
    data = request.get_json(silent=True) or {}
    message = str(data.get("message", "")).strip()
    if not message or len(message) > 2000:
        return jsonify(error="Enter a question up to 2,000 characters."), 400
    history = (
        ChatMessage.query.filter_by(user_id=current_user.id)
        .order_by(ChatMessage.created_at.desc())
        .limit(8)
        .all()
    )
    try:
        reply = get_assistant_reply(
            message,
            list(reversed(history)),
            current_app.config["AI_API_KEY"],
            current_app.config["AI_API_URL"],
            current_app.config["AI_MODEL"],
        )
    except RuntimeError as error:
        return jsonify(error=str(error)), 503
    db.session.add(ChatMessage(user_id=current_user.id, role="user", content=message))
    db.session.add(ChatMessage(user_id=current_user.id, role="assistant", content=reply))
    db.session.commit()
    return jsonify(reply=reply)


@main_bp.get("/api/assistant/history")
@login_required
def assistant_history():
    messages = (
        ChatMessage.query.filter_by(user_id=current_user.id)
        .order_by(ChatMessage.created_at.desc())
        .limit(20)
        .all()[::-1]
    )
    return jsonify(messages=[{"role": item.role, "content": item.content} for item in messages])


@main_bp.get("/reports.csv")
@login_required
def download_report():
    def safe_cell(value):
        if isinstance(value, str) and value.startswith(("=", "+", "-", "@", "\t", "\r")):
            return "'" + value
        return value

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["record_type", "date", "name", "area_hectares", "estimated_tons", "historical_tons", "details"])
    for row in YieldPrediction.query.filter_by(user_id=current_user.id).order_by(YieldPrediction.created_at.desc()):
        writer.writerow(["yield", row.created_at.isoformat(), safe_cell(row.crop_name), row.area_hectares, row.estimated_yield_tons, row.historical_yield_tons, ""])
    for row in DiseaseDetection.query.filter_by(user_id=current_user.id).order_by(DiseaseDetection.created_at.desc()):
        writer.writerow(["disease", row.created_at.isoformat(), safe_cell(row.prediction), "", "", "", safe_cell(row.status)])
    for row in IrrigationRecord.query.filter_by(user_id=current_user.id).order_by(IrrigationRecord.created_at.desc()):
        writer.writerow(["irrigation", row.created_at.isoformat(), "", "", "", "", f"moisture={row.soil_moisture_pct}%; water={row.water_recommended_mm} mm"])
    return Response(
        output.getvalue(),
        mimetype="text/csv",
        headers={"Content-Disposition": "attachment; filename=agro-ai-report.csv"},
    )
