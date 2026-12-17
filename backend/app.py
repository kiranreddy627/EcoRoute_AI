import os
from pathlib import Path

from flask import Flask, jsonify
from sqlalchemy import inspect, text
from werkzeug.exceptions import RequestEntityTooLarge

from backend.extensions import db


def create_app(test_config=None):
    project_root = Path(__file__).resolve().parent.parent
    backend_dir = Path(__file__).resolve().parent
    database_path = backend_dir / "ecoroute.db"
    app = Flask(
        __name__,
        template_folder=str(project_root / "frontend" / "templates"),
        static_folder=str(project_root / "frontend" / "static"),
    )
    app.config.from_mapping(
        SECRET_KEY=os.environ.get("ECOROUTE_SECRET_KEY") or os.urandom(32),
        SQLALCHEMY_DATABASE_URI=f"sqlite:///{database_path.as_posix()}",
        SQLALCHEMY_TRACK_MODIFICATIONS=False,
<<<<<<< HEAD
        MAX_CONTENT_LENGTH=10 * 1024 * 1024 + 64 * 1024,
=======
        MAX_CONTENT_LENGTH=10 * 1024 * 1024,
>>>>>>> origin/master
        OFFLINE_AFTER_MINUTES=60,
        GAS_ALERT_PPM=1000,
        SEED_DEMO_DATA=True,
        CNN_MODEL_HOOK=None,
        WASTE_MODEL_PATH=os.environ.get(
            "ECOROUTE_WASTE_MODEL",
            str(project_root / "models_store" / "waste_classifier.joblib"),
        ),
    )
    if test_config:
        app.config.update(test_config)
    if app.config["CNN_MODEL_HOOK"] is None:
<<<<<<< HEAD
        try:
            from backend.services.classification import load_kaggle_classifier

            app.config["CNN_MODEL_HOOK"] = load_kaggle_classifier(
                app.config["WASTE_MODEL_PATH"]
            )
        except Exception:
            app.logger.exception(
                "Could not load the waste classifier at %s; continuing without it. "
                "Waste scans will require manual review.",
                app.config["WASTE_MODEL_PATH"],
            )
            app.config["CNN_MODEL_HOOK"] = None
=======
        from backend.services.classification import load_kaggle_classifier

        app.config["CNN_MODEL_HOOK"] = load_kaggle_classifier(
            app.config["WASTE_MODEL_PATH"]
        )
>>>>>>> origin/master
    db.init_app(app)

    from backend.api import api, web

    app.register_blueprint(api)
    app.register_blueprint(web)

    @app.errorhandler(RequestEntityTooLarge)
    def too_large(_error):
        return jsonify({"error": "Request exceeds the 10 MB upload limit."}), 413

    with app.app_context():
        db.create_all()
        bin_columns = {column["name"] for column in inspect(db.engine).get_columns("bins")}
        if "city" not in bin_columns:
            with db.engine.begin() as connection:
                connection.execute(
                    text(
                        "ALTER TABLE bins ADD COLUMN city "
                        "VARCHAR(80) NOT NULL DEFAULT 'Hyderabad'"
                    )
                )
        if app.config["SEED_DEMO_DATA"]:
            from backend.demo_data import seed_demo_data

            seed_demo_data()

    return app
