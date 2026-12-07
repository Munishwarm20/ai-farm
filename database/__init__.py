from flask_sqlalchemy import SQLAlchemy

db = SQLAlchemy()

from database import models  # noqa: E402,F401
