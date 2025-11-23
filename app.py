from flask import Flask, render_template, request, redirect, url_for, flash, jsonify, send_file
from flask_login import LoginManager, login_user, logout_user, login_required, current_user
from models import db, bcrypt, User, Event, BatchLimit, Registration, EventValidator, ScanLog
from config import Config
import qrcode
import io
import base64
from datetime import datetime
import secrets
import os
import random
import string

app = Flask(__name__)
app.config.from_object(Config)

# Initialize extensions
db.init_app(app)
bcrypt.init_app(app)
login_manager = LoginManager(app)
login_manager.login_view = 'login'

@login_manager.user_loader
def load_user(user_id):
    # Fixed: Using newer SQLAlchemy method
    return db.session.get(User, int(user_id))


# DO NOT create tables here - use reset_database.py instead
# Just check if admin exists when app starts
with app.app_context():
    try:
        # Check if database exists and has admin
        admin = User.query.filter_by(role='admin').first()
        if admin:
            print("✅ Database ready - Admin exists")
        else:
            print("⚠️ No admin found. Run: python reset_database.py")
    except Exception as e:
        print(f"❌ Database error: {e}")
        print("🔧 Please run: python reset_database.py")


# ==================== HELPER FUNCTIONS ====================

def generate_unique_pin():
    """Generate a unique 6-digit PIN"""
    while True:
        pin = ''.join(random.choices(string.digits, k=6))
        # Check if PIN already exists
        existing = Registration.query.filter_by(unique_pin=pin).first()
        if not existing:
            return pin


def generate_qr_code(data):
    """Generate QR code with embedded PIN and return image path"""
    qr = qrcode.QRCode(version=1, box_size=10, border=5)
    qr.add_data(data)
    qr.make(fit=True)
    
    img = qr.make_image(fill_color="black", back_color="white")
    
    # Save QR code
    filename = f"{secrets.token_hex(16)}.png"
    filepath = os.path.join(app.config['UPLOAD_FOLDER'], filename)
    
    # Create directory if not exists
    os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)
    
    img.save(filepath)
    
    return filepath


def check_batch_availability(event_id, batch):
    """Check if batch has available seats"""
    batch_limit = BatchLimit.query.filter_by(event_id=event_id, batch=batch).first()
    
    if not batch_limit:
        return True  # No limit set for this batch
    
    return batch_limit.seats_filled < batch_limit.seat_limit


# ==================== ROUTES ====================

@app.route('/')
def index():
    events = Event.query.filter_by(is_active=True).order_by(Event.date).all()
    return render_template('index.html', events=events)


@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        roll_number = request.form['roll_number']
        name = request.form['name']
        email = request.form['email']
        phone = request.form['phone']
        department = request.form['department']
        year = int(request.form['year'])
        password = request.form['password']
        
        batch = f"{department}-{2024 - year + 1}"
        
        if User.query.filter_by(email=email).first():
            flash('Email already registered!', 'danger')
            return redirect(url_for('register'))
        
        if User.query.filter_by(roll_number=roll_number).first():
            flash('Roll number already registered!', 'danger')
            return redirect(url_for('register'))
        
        user = User(
            roll_number=roll_number,
            name=name,
            email=email,
            phone=phone,
            department=department,
            year=year,
            batch=batch,
            role='student'
        )
        user.set_password(password)
        
        db.session.add(user)
        db.session.commit()
        
        flash('Registration successful! Please login.', 'success')
        return redirect(url_for('login'))
    
    return render_template('register.html')


@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        email = request.form['email']
        password = request.form['password']
        
        user = User.query.filter_by(email=email).first()
        
        if user and user.check_password(password):
            login_user(user)
            flash(f'Welcome {user.name}!', 'success')
            
            if user.role == 'admin':
                return redirect(url_for('admin_dashboard'))
            elif user.role == 'validator':
                return redirect(url_for('validator_dashboard'))
            else:
                return redirect(url_for('dashboard'))
        else:
            flash('Invalid email or password!', 'danger')
    
    return render_template('login.html')


@app.route('/logout')
@login_required
def logout():
    logout_user()
    flash('Logged out successfully!', 'info')
    return redirect(url_for('index'))


@app.route('/dashboard')
@login_required
def dashboard():
    if current_user.role != 'student':
        return redirect(url_for('index'))
    
    registrations = Registration.query.filter_by(user_id=current_user.id).all()
    available_events = Event.query.filter_by(is_active=True).all()
    
    return render_template('dashboard.html', registrations=registrations, events=available_events)


@app.route('/event/<int:event_id>')
@login_required
def event_detail(event_id):
    event = Event.query.get_or_404(event_id)
    
    existing_registration = Registration.query.filter_by(
        user_id=current_user.id,
        event_id=event_id
    ).first()
    
    batch_available = check_batch_availability(event_id, current_user.batch)
    batch_limit = BatchLimit.query.filter_by(event_id=event_id, batch=current_user.batch).first()
    
    return render_template('event_detail.html', 
                         event=event, 
                         registered=existing_registration is not None,
                         batch_available=batch_available,
                         batch_limit=batch_limit)


@app.route('/event/<int:event_id>/register', methods=['POST'])
@login_required
def register_event(event_id):
    event = Event.query.get_or_404(event_id)
    
    existing = Registration.query.filter_by(user_id=current_user.id, event_id=event_id).first()
    if existing:
        flash('You are already registered for this event!', 'warning')
        return redirect(url_for('event_detail', event_id=event_id))
    
    if not check_batch_availability(event_id, current_user.batch):
        flash('Sorry! Seats full for your batch.', 'danger')
        return redirect(url_for('event_detail', event_id=event_id))
    
    # Generate unique PIN
    unique_pin = generate_unique_pin()
    
    # Generate QR code with both event info and PIN
    qr_data = f"INVENTUM|{event_id}|{current_user.id}|{unique_pin}|{secrets.token_hex(4)}"
    qr_image_path = generate_qr_code(qr_data)
    
    # Create registration with PIN
    registration = Registration(
        user_id=current_user.id,
        event_id=event_id,
        qr_code=qr_data,
        unique_pin=unique_pin,
        qr_image_path=qr_image_path
    )
    
    db.session.add(registration)
    
    # Update batch limit
    batch_limit = BatchLimit.query.filter_by(event_id=event_id, batch=current_user.batch).first()
    if batch_limit:
        batch_limit.seats_filled += 1
    
    db.session.commit()
    
    flash(f'Registration successful! Your PIN: {unique_pin}', 'success')
    return redirect(url_for('my_tickets'))


@app.route('/my-tickets')
@login_required
def my_tickets():
    registrations = Registration.query.filter_by(user_id=current_user.id).all()
    return render_template('my_tickets.html', registrations=registrations)


@app.route('/ticket/<int:registration_id>/download')
@login_required
def download_ticket(registration_id):
    registration = Registration.query.get_or_404(registration_id)
    
    if registration.user_id != current_user.id and current_user.role != 'admin':
        flash('Unauthorized access!', 'danger')
        return redirect(url_for('my_tickets'))
    
    # Check if file exists
    if not os.path.exists(registration.qr_image_path):
        flash('QR code file not found!', 'danger')
        return redirect(url_for('my_tickets'))
    
    return send_file(registration.qr_image_path, as_attachment=True)


# ==================== ADMIN ROUTES ====================

@app.route('/admin/dashboard')
@login_required
def admin_dashboard():
    if current_user.role != 'admin':
        flash('Unauthorized access!', 'danger')
        return redirect(url_for('index'))
    
    events = Event.query.all()
    total_users = User.query.filter_by(role='student').count()
    total_registrations = Registration.query.count()
    
    return render_template('admin/dashboard.html', 
                         events=events,
                         total_users=total_users,
                         total_registrations=total_registrations)


@app.route('/admin/create-event', methods=['GET', 'POST'])
@login_required
def create_event():
    if current_user.role != 'admin':
        return redirect(url_for('index'))
    
    if request.method == 'POST':
        name = request.form['name']
        description = request.form['description']
        event_type = request.form['event_type']
        date = datetime.strptime(request.form['date'], '%Y-%m-%dT%H:%M')
        venue = request.form['venue']
        total_seats = int(request.form['total_seats'])
        deadline = datetime.strptime(request.form['deadline'], '%Y-%m-%dT%H:%M')
        
        event = Event(
            name=name,
            description=description,
            event_type=event_type,
            date=date,
            venue=venue,
            total_seats=total_seats,
            registration_deadline=deadline
        )
        
        db.session.add(event)
        db.session.flush()
        
        batches = request.form.getlist('batch[]')
        limits = request.form.getlist('limit[]')
        
        for batch, limit in zip(batches, limits):
            if batch and limit:
                batch_limit = BatchLimit(
                    event_id=event.id,
                    batch=batch,
                    seat_limit=int(limit)
                )
                db.session.add(batch_limit)
        
        db.session.commit()
        
        flash('Event created successfully!', 'success')
        return redirect(url_for('admin_dashboard'))
    
    return render_template('admin/create_event.html')


@app.route('/admin/manage-validators')
@login_required
def manage_validators():
    if current_user.role != 'admin':
        return redirect(url_for('index'))
    
    validators = User.query.filter_by(role='validator').all()
    events = Event.query.filter_by(is_active=True).all()
    event_validators = EventValidator.query.all()
    
    # Create a mapping of assigned validators
    assignments = {}
    for ev in event_validators:
        if ev.event_id not in assignments:
            assignments[ev.event_id] = []
        assignments[ev.event_id].append(ev.validator_id)
    
    return render_template('admin/manage_validators.html', 
                         validators=validators, 
                         events=events,
                         assignments=assignments)


@app.route('/admin/create-validator', methods=['POST'])
@login_required
def create_validator():
    if current_user.role != 'admin':
        return redirect(url_for('index'))
    
    email = request.form['email']
    name = request.form['name']
    password = request.form['password']
    
    if User.query.filter_by(email=email).first():
        flash('Email already exists!', 'danger')
        return redirect(url_for('manage_validators'))
    
    validator = User(
        roll_number=f"VAL{secrets.token_hex(4).upper()}",
        name=name,
        email=email,
        phone='0000000000',
        department='Validator',
        year=4,
        batch='VAL-2024',
        role='validator'
    )
    validator.set_password(password)
    
    db.session.add(validator)
    db.session.commit()
    
    flash('Validator created successfully!', 'success')
    return redirect(url_for('manage_validators'))


@app.route('/admin/assign-validator', methods=['POST'])
@login_required
def assign_validator():
    if current_user.role != 'admin':
        flash('Unauthorized!', 'danger')
        return redirect(url_for('index'))
    
    try:
        event_id = int(request.form['event_id'])
        validator_id = int(request.form['validator_id'])
        
        # Check if already assigned
        existing = EventValidator.query.filter_by(
            event_id=event_id, 
            validator_id=validator_id
        ).first()
        
        if existing:
            flash('Validator already assigned to this event!', 'warning')
        else:
            assignment = EventValidator(
                event_id=event_id, 
                validator_id=validator_id
            )
            db.session.add(assignment)
            db.session.commit()
            flash('Validator assigned successfully!', 'success')
    
    except Exception as e:
        flash(f'Error: {str(e)}', 'danger')
    
    return redirect(url_for('manage_validators'))


# ==================== VALIDATOR ROUTES ====================

@app.route('/validator/dashboard')
@login_required
def validator_dashboard():
    if current_user.role != 'validator':
        return redirect(url_for('index'))
    
    assignments = EventValidator.query.filter_by(validator_id=current_user.id).all()
    event_ids = [a.event_id for a in assignments]
    events = Event.query.filter(Event.id.in_(event_ids)).all() if event_ids else []
    
    return render_template('validator/dashboard.html', events=events)


@app.route('/validator/scan/<int:event_id>')
@login_required
def scan_qr(event_id):
    if current_user.role != 'validator':
        return redirect(url_for('index'))
    
    assignment = EventValidator.query.filter_by(
        event_id=event_id,
        validator_id=current_user.id
    ).first()
    
    if not assignment:
        flash('You are not authorized for this event!', 'danger')
        return redirect(url_for('validator_dashboard'))
    
    event = Event.query.get_or_404(event_id)
    return render_template('validator/scan.html', event=event)


@app.route('/validator/validate', methods=['POST'])
@login_required
def validate_qr():
    if current_user.role != 'validator':
        return jsonify({'success': False, 'message': 'Unauthorized'})
    
    input_data = request.json['input_data']  # Can be QR code or PIN
    event_id = request.json['event_id']
    
    # Check if input is PIN (6 digits) or QR code
    registration = None
    validation_method = 'pin' if input_data.isdigit() and len(input_data) == 6 else 'qr'
    
    if validation_method == 'pin':
        # Find by PIN
        registration = Registration.query.filter_by(unique_pin=input_data).first()
    else:
        # Find by QR code
        registration = Registration.query.filter_by(qr_code=input_data).first()
    
    if not registration:
        return jsonify({'success': False, 'message': 'Invalid QR Code or PIN'})
    
    if registration.event_id != event_id:
        return jsonify({'success': False, 'message': 'Wrong Event Ticket'})
    
    if registration.is_checked_in:
        return jsonify({'success': False, 'message': 'Already Checked In'})
    
    # Check validator authorization
    assignment = EventValidator.query.filter_by(
        event_id=event_id,
        validator_id=current_user.id
    ).first()
    
    if not assignment:
        return jsonify({'success': False, 'message': 'Unauthorized Validator'})
    
    # Mark as checked in
    registration.is_checked_in = True
    registration.checked_in_at = datetime.utcnow()
    registration.checked_in_by = current_user.id
    
    # Log the scan
    log = ScanLog(
        registration_id=registration.id,
        validator_id=current_user.id,
        validation_method=validation_method,
        status='success'
    )
    
    db.session.add(log)
    db.session.commit()
    
    user = db.session.get(User, registration.user_id)
    
    return jsonify({
        'success': True,
        'message': 'Entry Approved',
        'method': validation_method.upper(),
        'student': {
            'name': user.name,
            'roll_number': user.roll_number,
            'batch': user.batch,
            'pin': registration.unique_pin
        }
    })


if __name__ == '__main__':
    app.run(debug=True)