import json
from functools import lru_cache
from pathlib import Path

import numpy as np
import cv2


@lru_cache(maxsize=1)
def _load_model(model_path):
    try:
        from tensorflow.keras.models import load_model
    except ImportError as error:
        raise RuntimeError("TensorFlow is required to load the configured disease model.") from error
    return load_model(model_path, compile=False)


def _general_guidance(label):
    normalized = label.lower()
    if "healthy" in normalized:
        return {
            "symptoms": "The configured model classified this image as healthy; this does not rule out other plant stress.",
            "management": "Continue regular field scouting and compare new symptoms with nearby plants.",
        }
    if "fung" in normalized or "mold" in normalized or "mildew" in normalized:
        management = "Avoid handling wet foliage, improve airflow where practical, and ask a local extension service to confirm the cause."
    elif "bacter" in normalized:
        management = "Avoid moving water or tools between affected and healthy plants; seek local confirmation before treatment."
    elif "virus" in normalized or "viral" in normalized:
        management = "Check nearby plants for similar patterns and contact a local crop specialist for confirmation and next steps."
    elif "pest" in normalized or "mite" in normalized or "insect" in normalized:
        management = "Inspect the undersides of leaves and nearby plants; confirm the pest locally before choosing a control method."
    else:
        management = "Isolate the observation from a photo alone: inspect nearby plants and consult a local crop specialist before taking action."
    return {
        "symptoms": "Look for leaf spots, discoloration, curling, wilting, or similar changes on nearby plants; these signs are not specific to one cause.",
        "management": management,
    }


def predict_disease(image_path, model_path, labels_path, minimum_confidence=0.60):
    model_file = Path(model_path) if model_path else None
    labels_file = Path(labels_path) if labels_path else None
    if not model_file or not model_file.is_file() or not labels_file or not labels_file.is_file():
        return {
            "status": "model_unavailable",
            "prediction": "No trained model configured",
            "confidence": None,
            "message": "Image received, but no trained disease model and class-label file are configured. No prediction was generated.",
        }
    with labels_file.open("r", encoding="utf-8") as file:
        labels = json.load(file)
    if not isinstance(labels, list) or not labels or not all(isinstance(label, str) for label in labels):
        raise ValueError("The disease label file must contain a non-empty JSON list of class names.")
    model = _load_model(str(model_file))
    image = cv2.imread(str(image_path))
    if image is None:
        raise ValueError("OpenCV could not read the uploaded image.")
    image = cv2.cvtColor(image, cv2.COLOR_BGR2RGB)
    image = cv2.resize(image, (224, 224), interpolation=cv2.INTER_AREA)
    pixels = image.astype(np.float32) / 255.0
    predictions = np.asarray(model.predict(np.expand_dims(pixels, axis=0), verbose=0))[0]
    if predictions.ndim != 1 or len(predictions) != len(labels):
        raise ValueError("The model output size does not match the configured class labels.")
    index = int(np.argmax(predictions))
    confidence = float(predictions[index])
    if not np.isfinite(confidence) or not 0 <= confidence <= 1:
        raise ValueError("The disease model returned an invalid confidence score.")
    if confidence < minimum_confidence:
        return {
            "status": "low_confidence",
            "prediction": "Uncertain result",
            "confidence": round(confidence, 4),
            "message": "The model confidence is low. Retake the photo or consult a local crop specialist.",
        }
    result = {
        "status": "predicted",
        "prediction": labels[index],
        "confidence": round(confidence, 4),
        "message": "Automated screening only. Confirm with a qualified agronomist before treatment.",
    }
    result.update(_general_guidance(labels[index]))
    return result
