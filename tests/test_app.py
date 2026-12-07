import csv
import io

import pytest

from app import create_app
from database import db
from database.models import User
from services.ml_service import get_crop_recommendations, predict_yield
from services.vision_service import predict_disease


@pytest.fixture()
def client(tmp_path):
    app = create_app(
        {
            "TESTING": True,
            "WTF_CSRF_ENABLED": False,
            "SQLALCHEMY_DATABASE_URI": f"sqlite:///{tmp_path / 'test.db'}",
            "UPLOAD_FOLDER": str(tmp_path / "uploads"),
            "SECRET_KEY": "test-key",
        }
    )
    with app.test_client() as test_client, app.app_context():
        db.drop_all()
        db.create_all()
        yield test_client
        db.session.remove()
        db.drop_all()


def register_and_login(client):
    response = client.post(
        "/register",
        data={"name": "Test Farmer", "email": "farmer@example.com", "password": "secure-test-password"},
        follow_redirects=True,
    )
    assert response.status_code == 200


def test_registration_and_dashboard_are_real_and_private(client):
    assert client.get("/health").status_code == 200
    assert client.get("/api/dashboard").status_code == 401
    invalid_email = client.post(
        "/register",
        data={"name": "Invalid Email", "email": "not-an-email", "password": "secure-test-password"},
    )
    assert invalid_email.status_code == 400
    register_and_login(client)
    assert client.get("/aifarm").status_code == 200
    legacy_url = client.get("/dashboard")
    assert legacy_url.status_code == 302
    assert legacy_url.headers["Location"].endswith("/aifarm")
    assert client.get("/api/dashboard").json["crops"] == 0
    with client.application.app_context():
        user = User.query.filter_by(email="farmer@example.com").one()
        assert user.password_hash != "secure-test-password"
        assert user.check_password("secure-test-password")


def test_recommendation_and_yield_endpoints_save_results(client):
    register_and_login(client)
    recommendation = client.post(
        "/api/recommend",
        json={"nitrogen": 88, "phosphorus": 42, "potassium": 40, "ph": 6.4, "temperature": 23, "humidity": 64, "rainfall": 820},
    )
    assert recommendation.status_code == 200
    assert recommendation.json["recommendations"][0]["crop"] == "Maize"
    assert client.get("/api/dashboard").json["latest_soil"]["ph"] == 6.4

    estimate = client.post(
        "/api/yield",
        json={"crop": "maize", "area": 2, "nitrogen": 88, "phosphorus": 42, "potassium": 40, "ph": 6.4, "rainfall": 820, "temperature": 23, "historical_yield": 3},
    )
    assert estimate.status_code == 200
    assert estimate.json["estimated_yield_tons"] > 0
    formula_like_crop = client.post(
        "/api/yield",
        json={"crop": "=1+1", "area": 1, "nitrogen": 88, "phosphorus": 42, "potassium": 40, "ph": 6.4, "rainfall": 820, "temperature": 23, "historical_yield": 3},
    )
    assert formula_like_crop.status_code == 200
    report = client.get("/reports.csv")
    assert report.status_code == 200
    rows = list(csv.reader(io.StringIO(report.get_data(as_text=True))))
    assert any(row[2] == "'=1+1" for row in rows[1:])


def test_irrigation_validates_and_persists(client):
    register_and_login(client)
    response = client.post("/api/irrigation", json={"moisture": 30, "temperature": 28, "humidity": 55})
    assert response.status_code == 200
    assert response.json["water_mm"] > 0
    assert client.get("/api/dashboard").json["irrigation_records"] == 1
    invalid = client.post("/api/irrigation", json={"moisture": 150, "temperature": 28, "humidity": 55})
    assert invalid.status_code == 400


def test_crop_records_are_validated_and_user_scoped(client):
    register_and_login(client)
    created = client.post(
        "/api/crops",
        json={"name": "Sweet corn", "area": 1.25, "planted_at": "2026-03-10"},
    )
    assert created.status_code == 201
    assert client.get("/api/crops").json["crops"][0]["name"] == "Sweet corn"
    assert client.get("/api/dashboard").json["crops"] == 1
    assert client.post("/api/crops", json={"name": "", "area": 0}).status_code == 400


def test_image_upload_reports_missing_model_without_fake_prediction(client):
    register_and_login(client)
    image = io.BytesIO()
    from PIL import Image

    Image.new("RGB", (40, 40), color="green").save(image, format="PNG")
    image.seek(0)
    response = client.post(
        "/api/disease",
        data={"image": (image, "leaf.png")},
        content_type="multipart/form-data",
    )
    assert response.status_code == 200
    assert response.json["status"] == "model_unavailable"
    assert response.json["confidence"] is None


def test_optional_integrations_report_unconfigured_state(client):
    register_and_login(client)
    weather = client.post("/api/weather", json={"city": "Nairobi"})
    assert weather.status_code == 503
    assert "WEATHER_API_KEY" in weather.json["error"]
    assistant = client.post("/api/assistant", json={"message": "How do I care for maize?"})
    assert assistant.status_code == 503
    assert "AI_API_KEY" in assistant.json["error"]


def test_disease_path_does_not_make_up_prediction_without_model(tmp_path):
    image = tmp_path / "leaf.jpg"
    from PIL import Image

    Image.new("RGB", (40, 40), color="green").save(image)
    result = predict_disease(image, "", "")
    assert result["status"] == "model_unavailable"
    assert result["confidence"] is None


def test_crop_and_yield_models_produce_bounded_results():
    recommendations = get_crop_recommendations(
        {"N": 88, "P": 42, "K": 40, "temperature": 23, "humidity": 64, "ph": 6.4, "rainfall": 820}
    )
    assert 1 <= len(recommendations) <= 3
    assert 0 <= recommendations[0]["score"] <= 100
    result = predict_yield(
        {"crop": "maize", "area": 1, "nitrogen": 88, "phosphorus": 42, "potassium": 40, "ph": 6.4, "rainfall": 820, "temperature": 23, "historical_yield": 3}
    )
    assert result["estimated_yield_tons"] > 0
