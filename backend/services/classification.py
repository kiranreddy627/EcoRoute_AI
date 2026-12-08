from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

import joblib
import numpy as np
from PIL import Image

CONFIDENCE_THRESHOLD = 0.65
WASTE_CLASSES = {
    "Plastic": "Dry-Recyclable",
    "Paper": "Dry-Recyclable",
    "Cardboard": "Dry-Recyclable",
    "Metal": "Dry-Recyclable",
    "Glass": "Dry-Recyclable",
    "Organic": "Wet-Organic",
    "Hazardous / E-waste": "Hazardous",
}


class CNNModelHook(Protocol):
    def predict(self, image: Image.Image) -> tuple[str, float]:
        """Return a known waste class and a confidence between zero and one."""


class KaggleWasteClassifier:
    """Image-feature classifier trained from a labeled Kaggle folder dataset."""

    def __init__(self, classifier):
        self.classifier = classifier

    def predict(self, image: Image.Image) -> tuple[str, float]:
        probabilities = self.classifier.predict_proba([image_features(image)])[0]
        best_index = int(np.argmax(probabilities))
        return str(self.classifier.classes_[best_index]), float(probabilities[best_index])


def image_features(image: Image.Image) -> np.ndarray:
    gray = np.asarray(image.convert("L").resize((64, 64)), dtype=np.float32) / 255.0
    rgb = np.asarray(image.convert("RGB").resize((32, 32)), dtype=np.float32) / 255.0
    gradient_y, gradient_x = np.gradient(gray)
    magnitude = np.hypot(gradient_x, gradient_y)
    angle = np.mod(np.arctan2(gradient_y, gradient_x), np.pi)
    bins = np.floor(angle * (9 / np.pi)).astype(np.int32) % 9
    hog = np.zeros((8, 8, 9), dtype=np.float32)
    for row in range(8):
        for column in range(8):
            cell_bins = bins[row * 8 : (row + 1) * 8, column * 8 : (column + 1) * 8]
            cell_magnitude = magnitude[
                row * 8 : (row + 1) * 8, column * 8 : (column + 1) * 8
            ]
            hog[row, column] = np.bincount(
                cell_bins.ravel(), weights=cell_magnitude.ravel(), minlength=9
            )
    hog = hog.ravel()
    hog /= np.linalg.norm(hog) + 1e-8
    color_histograms = np.concatenate(
        [
            np.histogram(rgb[:, :, channel], bins=16, range=(0, 1), density=True)[0]
            for channel in range(3)
        ]
    )
    return np.concatenate((hog, color_histograms)).astype(np.float32)


def load_kaggle_classifier(model_path):
    path = Path(model_path)
    if not path.is_file():
        return None
    artifact = joblib.load(path)
    if not isinstance(artifact, dict) or artifact.get("version") != 1:
        raise ValueError(f"Unsupported waste model artifact: {path}")
    classifier = artifact.get("classifier")
    if classifier is None or not hasattr(classifier, "predict_proba"):
        raise ValueError(f"Invalid waste model artifact: {path}")
    return KaggleWasteClassifier(classifier)


@dataclass(frozen=True)
class Classification:
    waste_class: str
    confidence: float
    compartment: str
    auto_sorted: bool
    model_name: str

    def to_dict(self):
        if self.waste_class == "Uncertain":
            message = "No supported material was recognized confidently. Try a clear photo of one item."
        elif not self.auto_sorted:
            message = "The predicted class is below the 65% confidence threshold. Review it manually."
        else:
            message = "Prediction passed the confidence threshold. Physical sorting hardware is not connected."
        return {
            "waste_class": self.waste_class,
            "confidence": round(self.confidence, 3),
            "compartment": self.compartment,
            "auto_sorted": self.auto_sorted,
            "model_name": self.model_name,
            "manual_sort_required": not self.auto_sorted,
            "message": message,
        }


def classify_image(image, model_hook=None):
    if model_hook is None:
        # Without trained weights, avoid guesses that could trigger a sorter.
        waste_class = "Uncertain"
        confidence = 0.0
        compartment = "Manual Sort"
        model_name = "untrained-fallback"
        auto_sorted = False
    else:
        waste_class, confidence = model_hook.predict(image)
        if waste_class != "Uncertain" and waste_class not in WASTE_CLASSES:
            raise ValueError("The classifier returned an unsupported waste class.")
        if not 0 <= confidence <= 1:
            raise ValueError("The classifier confidence must be between 0 and 1.")
        auto_sorted = (
            waste_class in WASTE_CLASSES and confidence >= CONFIDENCE_THRESHOLD
        )
        compartment = (
            WASTE_CLASSES[waste_class] if auto_sorted else "Manual Sort"
        )
        model_name = model_hook.__class__.__name__
    return Classification(
        waste_class=waste_class,
        confidence=confidence,
        compartment=compartment,
        auto_sorted=auto_sorted,
        model_name=model_name,
    )
