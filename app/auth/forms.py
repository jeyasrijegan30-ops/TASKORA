"""WTForms for user registration and login."""

from flask_wtf import FlaskForm
from wtforms import BooleanField, PasswordField, StringField, SubmitField
from wtforms.validators import DataRequired, EqualTo, Length, Regexp, ValidationError

from app.models import User

EMAIL_PATTERN = r"^[^@\s]+@[^@\s]+\.[^@\s]+$"


class RegisterForm(FlaskForm):
    """Form for creating a new TASKORA user account."""

    full_name = StringField(
        "Full name",
        validators=[
            DataRequired(message="Please enter your full name."),
            Length(min=2, max=120, message="Name must be between 2 and 120 characters."),
        ],
    )
    email = StringField(
        "Email address",
        validators=[
            DataRequired(message="Please enter your email address."),
            Length(max=255, message="Email address is too long."),
            Regexp(EMAIL_PATTERN, message="Please enter a valid email address."),
        ],
    )
    password = PasswordField(
        "Password",
        validators=[
            DataRequired(message="Please create a password."),
            Length(
                min=8,
                max=128,
                message="Password must be between 8 and 128 characters.",
            ),
        ],
    )
    confirm_password = PasswordField(
        "Confirm password",
        validators=[
            DataRequired(message="Please confirm your password."),
            EqualTo("password", message="Passwords do not match."),
        ],
    )
    submit = SubmitField("Create account")

    def validate_email(self, field):
        """Ensure the email address is not already registered."""
        normalized = User.normalize_email(field.data)
        if User.query.filter_by(email=normalized).first() is not None:
            raise ValidationError("An account with this email already exists.")


class LoginForm(FlaskForm):
    """Form for authenticating an existing user."""

    email = StringField(
        "Email address",
        validators=[
            DataRequired(message="Please enter your email address."),
            Length(max=255, message="Email address is too long."),
            Regexp(EMAIL_PATTERN, message="Please enter a valid email address."),
        ],
    )
    password = PasswordField(
        "Password",
        validators=[DataRequired(message="Please enter your password.")],
    )
    remember_me = BooleanField("Keep me signed in")
    submit = SubmitField("Sign in")
