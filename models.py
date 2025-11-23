from flask_sqlalchemy import SQLAlchemy
from flask_login import UserMixin
from datetime import datetime
from flask_bcrypt import Bcrypt

db = SQLAlchemy()
bcrypt = Bcrypt()

# User Model (Inheritance Base)
class User(UserMixin, db.Model):
    __tablename__ = 'users'
    
    id = db.Column(db.Integer, primary_key=True)
    roll_number = db.Column(db.String(20), unique=True, nullable=False)
    name = db.Column(db.String(100), nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)
    phone = db.Column(db.String(15), nullable=False)
    department = db.Column(db.String(50), nullable=False)
    year = db.Column(db.Integer, nullable=False)
    batch = db.Column(db.String(20), nullable=False)
    password_hash = db.Column(db.String(200), nullable=False)
    role = db.Column(db.String(20), default='student')
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    registrations = db.relationship('Registration', 
                                   foreign_keys='Registration.user_id',
                                   backref='user', 
                                   lazy=True)
    
    checked_registrations = db.relationship('Registration',
                                           foreign_keys='Registration.checked_in_by',
                                           backref='validator',
                                           lazy=True)
    
    def set_password(self, password):
        self.password_hash = bcrypt.generate_password_hash(password).decode('utf-8')
    
    def check_password(self, password):
        return bcrypt.check_password_hash(self.password_hash, password)


class Event(db.Model):
    __tablename__ = 'events'
    
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(200), nullable=False)
    description = db.Column(db.Text, nullable=False)
    event_type = db.Column(db.String(20), nullable=False)
    date = db.Column(db.DateTime, nullable=False)
    venue = db.Column(db.String(200), nullable=False)
    total_seats = db.Column(db.Integer, nullable=False)
    registration_deadline = db.Column(db.DateTime, nullable=False)
    is_active = db.Column(db.Boolean, default=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    batch_limits = db.relationship('BatchLimit', backref='event', lazy=True, cascade='all, delete-orphan')
    registrations = db.relationship('Registration', backref='event', lazy=True)
    validators = db.relationship('EventValidator', backref='event', lazy=True)


class BatchLimit(db.Model):
    __tablename__ = 'batch_limits'
    
    id = db.Column(db.Integer, primary_key=True)
    event_id = db.Column(db.Integer, db.ForeignKey('events.id'), nullable=False)
    batch = db.Column(db.String(20), nullable=False)
    seat_limit = db.Column(db.Integer, nullable=False)
    seats_filled = db.Column(db.Integer, default=0)


# Updated Registration Model with PIN
class Registration(db.Model):
    __tablename__ = 'registrations'
    
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    event_id = db.Column(db.Integer, db.ForeignKey('events.id'), nullable=False)
    registration_date = db.Column(db.DateTime, default=datetime.utcnow)
    qr_code = db.Column(db.String(500), unique=True, nullable=False)
    unique_pin = db.Column(db.String(6), unique=True, nullable=False)  # NEW: 6-digit PIN
    qr_image_path = db.Column(db.String(500))
    is_checked_in = db.Column(db.Boolean, default=False)
    checked_in_at = db.Column(db.DateTime)
    checked_in_by = db.Column(db.Integer, db.ForeignKey('users.id'))
    
    __table_args__ = (db.UniqueConstraint('user_id', 'event_id', name='unique_user_event'),)


class EventValidator(db.Model):
    __tablename__ = 'event_validators'
    
    id = db.Column(db.Integer, primary_key=True)
    event_id = db.Column(db.Integer, db.ForeignKey('events.id'), nullable=False)
    validator_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    assigned_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    __table_args__ = (db.UniqueConstraint('event_id', 'validator_id', name='unique_event_validator'),)


class ScanLog(db.Model):
    __tablename__ = 'scan_logs'
    
    id = db.Column(db.Integer, primary_key=True)
    registration_id = db.Column(db.Integer, db.ForeignKey('registrations.id'), nullable=False)
    validator_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    scan_time = db.Column(db.DateTime, default=datetime.utcnow)
    validation_method = db.Column(db.String(10))  # 'qr' or 'pin'
    status = db.Column(db.String(50))