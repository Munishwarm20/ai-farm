from flask import Blueprint, flash, redirect, render_template, request, url_for
from email_validator import EmailNotValidError, validate_email
from flask_login import current_user, login_user, logout_user
from sqlalchemy.exc import IntegrityError

from database import db
from database.models import FarmerProfile, User

auth_bp = Blueprint("auth", __name__)


@auth_bp.route("/register", methods=["GET", "POST"])
def register():
    if current_user.is_authenticated:
        return redirect(url_for("main.dashboard"))
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        if not name or len(name) > 120 or len(password) < 10 or len(password) > 128:
            flash("Enter your name and a password between 10 and 128 characters.", "error")
            return render_template("register.html"), 400
        try:
            email = validate_email(email, check_deliverability=False).normalized
        except EmailNotValidError:
            flash("Enter a valid email address.", "error")
            return render_template("register.html"), 400
        user = User(email=email)
        user.set_password(password)
        db.session.add(user)
        db.session.flush()
        db.session.add(FarmerProfile(user_id=user.id, full_name=name))
        try:
            db.session.commit()
        except IntegrityError:
            db.session.rollback()
            flash("An account with that email already exists.", "error")
            return render_template("register.html"), 409
        login_user(user)
        return redirect(url_for("main.dashboard"))
    return render_template("register.html")


@auth_bp.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        return redirect(url_for("main.dashboard"))
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        user = User.query.filter_by(email=email).first()
        if not user or not user.check_password(password):
            flash("Email or password is incorrect.", "error")
            return render_template("login.html"), 401
        login_user(user, remember=False, fresh=True)
        return redirect(url_for("main.dashboard"))
    return render_template("login.html")


@auth_bp.post("/logout")
def logout():
    logout_user()
    return redirect(url_for("auth.login"))
