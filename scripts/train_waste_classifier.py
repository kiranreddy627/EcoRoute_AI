import argparse
import random
import sys
from pathlib import Path

import joblib
import numpy as np
from PIL import Image, UnidentifiedImageError
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.metrics import accuracy_score
from sklearn.model_selection import train_test_split

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from backend.services.classification import image_features

IMAGE_SUFFIXES = {".jpg", ".jpeg", ".png", ".webp"}
CLASS_MAPPING = {
    "battery": "Hazardous / E-waste",
    "batteries": "Hazardous / E-waste",
    "e-waste": "Hazardous / E-waste",
    "ewaste": "Hazardous / E-waste",
    "e waste": "Hazardous / E-waste",
    "electronic waste": "Hazardous / E-waste",
    "biological": "Organic",
    "organic": "Organic",
    "cardboard": "Cardboard",
    "glass": "Glass",
    "metal": "Metal",
    "paper": "Paper",
    "plastic": "Plastic",
    "clothes": "Uncertain",
    "shoes": "Uncertain",
    "textile": "Uncertain",
    "trash": "Uncertain",
}


def _label_for_path(path, root):
    for parent in path.parents:
        if parent == root.parent:
            break
        label = CLASS_MAPPING.get(parent.name.casefold().replace("_", " ").strip())
        if label:
            return label
    return None


def _collect_images(dataset_root, max_per_class, seed):
    candidates = {}
    for path in dataset_root.rglob("*"):
        if not path.is_file() or path.suffix.casefold() not in IMAGE_SUFFIXES:
            continue
        label = _label_for_path(path, dataset_root)
        if label:
            candidates.setdefault(label, []).append(path)
    if not candidates:
        raise ValueError(
            "No labeled images found. Expected class folders such as "
            "'cardboard', 'biological', and 'battery'."
        )
    rng = random.Random(seed)
    selected = []
    for label, paths in sorted(candidates.items()):
        rng.shuffle(paths)
        selected.extend((path, label) for path in paths[:max_per_class])
    return selected


def train(dataset_root, model_path, *, max_per_class=1200, seed=42):
    dataset_root = Path(dataset_root).resolve()
    if not dataset_root.is_dir():
        raise ValueError(f"Dataset directory does not exist: {dataset_root}")
    selected = _collect_images(dataset_root, max_per_class, seed)
    feature_rows = []
    labels = []
    skipped = 0
    for path, label in selected:
        try:
            with Image.open(path) as image:
                feature_rows.append(image_features(image.convert("RGB")))
            labels.append(label)
        except (OSError, UnidentifiedImageError):
            skipped += 1

    unique_labels, counts = np.unique(labels, return_counts=True)
    if len(unique_labels) < 2 or np.any(counts < 2):
        raise ValueError("At least two image classes with two valid images each are required.")
    features = np.asarray(feature_rows, dtype=np.float32)
    x_train, x_test, y_train, y_test = train_test_split(
        features,
        np.asarray(labels),
        test_size=0.2,
        random_state=seed,
        stratify=labels,
    )
    classifier = HistGradientBoostingClassifier(
        max_iter=160,
        learning_rate=0.08,
        max_leaf_nodes=31,
        l2_regularization=1.0,
        random_state=seed,
    )
    classifier.fit(x_train, y_train)
    accuracy = float(accuracy_score(y_test, classifier.predict(x_test)))

    model_path = Path(model_path).resolve()
    model_path.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(
        {
            "version": 1,
            "classifier": classifier,
            "feature_extractor": "hog-rgb-hist-v1",
            "validation_accuracy": accuracy,
            "training_images": len(labels),
            "skipped_images": skipped,
            "classes": classifier.classes_.tolist(),
        },
        model_path,
        compress=3,
    )
    return {
        "model_path": str(model_path),
        "training_images": len(labels),
        "skipped_images": skipped,
        "classes": classifier.classes_.tolist(),
        "validation_accuracy": round(accuracy, 4),
    }


def main():
    parser = argparse.ArgumentParser(
        description="Train the EcoRoute image classifier from labeled Kaggle folders."
    )
    parser.add_argument("--dataset", required=True, help="Extracted dataset root folder")
    parser.add_argument(
        "--model",
        default="models_store/waste_classifier.joblib",
        help="Output model file (default: models_store/waste_classifier.joblib)",
    )
    parser.add_argument("--max-per-class", type=int, default=1200)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()
    if args.max_per_class < 2:
        parser.error("--max-per-class must be at least 2")
    print(train(args.dataset, args.model, max_per_class=args.max_per_class, seed=args.seed))


if __name__ == "__main__":
    main()
