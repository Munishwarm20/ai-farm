from functools import lru_cache
from pathlib import Path

import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import RandomForestClassifier, RandomForestRegressor
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder

DATA_DIR = Path(__file__).resolve().parents[1] / "dataset"
RECOMMENDATION_FEATURES = ["N", "P", "K", "temperature", "humidity", "ph", "rainfall"]


@lru_cache(maxsize=1)
def _recommendation_model():
    data = pd.read_csv(DATA_DIR / "crop_recommendation_samples.csv")
    if data.empty or not set(RECOMMENDATION_FEATURES + ["crop"]).issubset(data.columns):
        raise RuntimeError("Crop recommendation sample data is missing required columns.")
    model = RandomForestClassifier(n_estimators=180, random_state=27, class_weight="balanced")
    model.fit(data[RECOMMENDATION_FEATURES], data["crop"])
    return model, data


def get_crop_recommendations(features):
    model, data = _recommendation_model()
    sample = pd.DataFrame([{key: features[key] for key in RECOMMENDATION_FEATURES}])
    probabilities = model.predict_proba(sample)[0]
    ranked = sorted(zip(model.classes_, probabilities), key=lambda item: item[1], reverse=True)[:3]
    results = []
    for crop, probability in ranked:
        profile = data[data["crop"] == crop][RECOMMENDATION_FEATURES].mean()
        reasons = []
        for key, label, unit in [
            ("N", "nitrogen", "mg/kg"),
            ("P", "phosphorus", "mg/kg"),
            ("K", "potassium", "mg/kg"),
            ("ph", "pH", ""),
            ("temperature", "temperature", "°C"),
            ("humidity", "humidity", "%"),
            ("rainfall", "rainfall", "mm"),
        ]:
            delta = abs(float(features[key]) - float(profile[key]))
            tolerance = max(float(data[data["crop"] == crop][key].std() or 1), 1)
            if delta <= tolerance * 1.5:
                shown = f"{float(profile[key]):.1f}" if key != "ph" else f"{float(profile[key]):.1f}"
                reasons.append(f"{label.capitalize()} is close to this crop's sample profile ({shown}{unit}).")
        if not reasons:
            reasons.append("This is a best-match classification from the included demonstration dataset.")
        results.append(
            {
                "crop": str(crop).replace("_", " ").title(),
                "score": round(float(probability) * 100, 1),
                "reasons": reasons[:3],
            }
        )
    return results


@lru_cache(maxsize=1)
def _yield_model():
    data = pd.read_csv(DATA_DIR / "yield_samples.csv")
    feature_columns = [
        "crop", "nitrogen", "phosphorus", "potassium", "ph",
        "rainfall", "temperature", "historical_yield",
    ]
    if data.empty or not set(feature_columns + ["yield_tons_per_hectare"]).issubset(data.columns):
        raise RuntimeError("Yield sample data is missing required columns.")
    preprocessor = ColumnTransformer(
        [("crop", OneHotEncoder(handle_unknown="ignore"), ["crop"])],
        remainder="passthrough",
    )
    model = Pipeline(
        [
            ("features", preprocessor),
            ("regressor", RandomForestRegressor(n_estimators=180, random_state=27, min_samples_leaf=2)),
        ]
    )
    model.fit(data[feature_columns], data["yield_tons_per_hectare"])
    return model, data, feature_columns


def predict_yield(features):
    model, data, feature_columns = _yield_model()
    model_input = {
        "crop": features["crop"],
        "nitrogen": features["nitrogen"],
        "phosphorus": features["phosphorus"],
        "potassium": features["potassium"],
        "ph": features["ph"],
        "rainfall": features["rainfall"],
        "temperature": features["temperature"],
        "historical_yield": features["historical_yield"],
    }
    per_hectare = max(
        0,
        float(model.predict(pd.DataFrame([model_input], columns=feature_columns))[0]),
    )
    historical_total = features["historical_yield"] * features["area"]
    estimated_total = per_hectare * features["area"]
    matching = data[data["crop"] == features["crop"]]["yield_tons_per_hectare"]
    explanation = (
        "Crop matched the training examples."
        if not matching.empty
        else "Crop was not in the sample set; the model used its general feature patterns."
    )
    return {
        "estimated_yield_tons": round(estimated_total, 2),
        "estimated_tons_per_hectare": round(per_hectare, 2),
        "historical_yield_tons": round(historical_total, 2),
        "explanation": explanation + " This portfolio model uses a small synthetic demonstration dataset; validate locally before operational use.",
    }
