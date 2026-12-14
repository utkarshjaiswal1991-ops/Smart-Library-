from datetime import datetime, timezone
import hashlib
import secrets
import sqlite3
from sqlalchemy import event
from sqlalchemy.engine import Engine
from werkzeug.security import generate_password_hash, check_password_hash
from app.extensions import db


def utc_now():
    """Return naive UTC datetime for cross-database compatibility (SQLite & PostgreSQL)."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


@event.listens_for(Engine, "connect")
def _enable_sqlite_fks(dbapi_connection, connection_record):
    if isinstance(dbapi_connection, sqlite3.Connection):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON;")
        cursor.close()


class User(db.Model):
    __tablename__ = 'users'

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.String(32), unique=True, nullable=False, index=True)
    full_name = db.Column(db.String(100), nullable=False)
    contact = db.Column(db.String(120), nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)
    role = db.Column(db.String(20), default='student', nullable=False)  # 'student' | 'admin'
    must_change_password = db.Column(db.Boolean, default=True, nullable=False)
    is_active = db.Column(db.Boolean, default=True, nullable=False)
    created_at = db.Column(db.DateTime, default=utc_now, nullable=False)

    reservations = db.relationship('Reservation', backref='user', lazy='dynamic', cascade='all, delete-orphan')
    notifications = db.relationship('Notification', backref='user', lazy='dynamic', cascade='all, delete-orphan')
    reset_tokens = db.relationship('PasswordResetToken', backref='user', lazy='dynamic', cascade='all, delete-orphan')

    def set_password(self, password: str):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password: str) -> bool:
        return check_password_hash(self.password_hash, password)

    def to_dict(self):
        return {
            'id': self.id,
            'user_id': self.user_id,
            'full_name': self.full_name,
            'contact': self.contact,
            'role': self.role,
            'must_change_password': self.must_change_password,
            'is_active': self.is_active,
            'created_at': self.created_at.isoformat() + 'Z' if self.created_at else None,
        }


class PasswordResetToken(db.Model):
    __tablename__ = 'password_reset_tokens'

    id = db.Column(db.Integer, primary_key=True)
    user_db_id = db.Column(db.Integer, db.ForeignKey('users.id', ondelete='CASCADE'), nullable=False, index=True)
    token_hash = db.Column(db.String(64), unique=True, nullable=False, index=True)
    expires_at = db.Column(db.DateTime, nullable=False)
    used_at = db.Column(db.DateTime, nullable=True)
    created_at = db.Column(db.DateTime, default=utc_now, nullable=False)

    @staticmethod
    def hash_token(raw_token: str) -> str:
        return hashlib.sha256(raw_token.encode('utf-8')).hexdigest()

    @classmethod
    def issue_for_user(cls, user_db_id: int, raw_token: str, expires_at: datetime):
        entry = cls(
            user_db_id=user_db_id,
            token_hash=cls.hash_token(raw_token),
            expires_at=expires_at,
        )
        db.session.add(entry)
        return entry


class Seat(db.Model):
    __tablename__ = 'seats'

    id = db.Column(db.Integer, primary_key=True)
    seat_number = db.Column(db.String(10), unique=True, nullable=False, index=True)
    section = db.Column(db.String(50), default='Section A', nullable=False)
    status = db.Column(db.String(20), default='available', nullable=False)  # available, reserved, occupied, maintenance
    has_power = db.Column(db.Boolean, default=False, nullable=False)
    is_quiet_zone = db.Column(db.Boolean, default=False, nullable=False)
    is_active = db.Column(db.Boolean, default=True, nullable=False)

    reservations = db.relationship('Reservation', backref='seat', lazy='dynamic', cascade='all, delete-orphan')

    def to_dict(self):
        return {
            'id': self.id,
            'seat_number': self.seat_number,
            'section': self.section,
            'status': self.status,
            'has_power': self.has_power,
            'is_quiet_zone': self.is_quiet_zone,
            'is_active': self.is_active,
        }


class Reservation(db.Model):
    __tablename__ = 'reservations'

    id = db.Column(db.Integer, primary_key=True)
    user_db_id = db.Column(db.Integer, db.ForeignKey('users.id', ondelete='CASCADE'), nullable=False, index=True)
    seat_id = db.Column(db.Integer, db.ForeignKey('seats.id', ondelete='CASCADE'), nullable=False, index=True)
    status = db.Column(db.String(20), default='active', nullable=False, index=True)  # active, checked_in, completed, cancelled, expired
    start_time = db.Column(db.DateTime, default=utc_now, nullable=False)
    end_time = db.Column(db.DateTime, nullable=False)
    check_in_deadline = db.Column(db.DateTime, nullable=False)
    checked_in_at = db.Column(db.DateTime, nullable=True)
    checked_out_at = db.Column(db.DateTime, nullable=True)
    qr_token = db.Column(db.String(64), unique=True, nullable=False, index=True)
    created_at = db.Column(db.DateTime, default=utc_now, nullable=False)

    def generate_qr_token(self):
        self.qr_token = secrets.token_urlsafe(24)

    def to_dict(self):
        return {
            'id': self.id,
            'user_id': self.user.user_id if self.user else None,
            'full_name': self.user.full_name if self.user else None,
            'seat_number': self.seat.seat_number if self.seat else None,
            'section': self.seat.section if self.seat else None,
            'status': self.status,
            'start_time': self.start_time.isoformat() + 'Z' if self.start_time else None,
            'end_time': self.end_time.isoformat() + 'Z' if self.end_time else None,
            'check_in_deadline': self.check_in_deadline.isoformat() + 'Z' if self.check_in_deadline else None,
            'checked_in_at': self.checked_in_at.isoformat() + 'Z' if self.checked_in_at else None,
            'checked_out_at': self.checked_out_at.isoformat() + 'Z' if self.checked_out_at else None,
            'qr_token': self.qr_token,
        }


class Notification(db.Model):
    __tablename__ = 'notifications'

    id = db.Column(db.Integer, primary_key=True)
    user_db_id = db.Column(db.Integer, db.ForeignKey('users.id', ondelete='CASCADE'), nullable=False, index=True)
    title = db.Column(db.String(120), nullable=False)
    message = db.Column(db.String(400), nullable=False)
    is_read = db.Column(db.Boolean, default=False, nullable=False)
    created_at = db.Column(db.DateTime, default=utc_now, nullable=False)

    def to_dict(self):
        return {
            'id': self.id,
            'title': self.title,
            'message': self.message,
            'is_read': self.is_read,
            'created_at': self.created_at.isoformat() + 'Z' if self.created_at else None,
        }


class AuditLog(db.Model):
    __tablename__ = 'audit_logs'

    id = db.Column(db.Integer, primary_key=True)
    actor_db_id = db.Column(db.Integer, db.ForeignKey('users.id', ondelete='SET NULL'), nullable=True)
    action = db.Column(db.String(60), nullable=False, index=True)
    details = db.Column(db.String(300), nullable=False)
    created_at = db.Column(db.DateTime, default=utc_now, nullable=False)

    actor = db.relationship('User', foreign_keys=[actor_db_id])

    def to_dict(self):
        return {
            'id': self.id,
            'actor': self.actor.user_id if self.actor else 'SYSTEM',
            'action': self.action,
            'details': self.details,
            'created_at': self.created_at.isoformat() + 'Z' if self.created_at else None,
        }
