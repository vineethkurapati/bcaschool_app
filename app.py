import base64
import hashlib
import hmac
import os
import re
import secrets
from datetime import date, datetime
from functools import wraps
from io import BytesIO

import click
from cryptography.fernet import Fernet
from flask import Flask, render_template, request, redirect, url_for, session, flash, jsonify, make_response
from flask_sqlalchemy import SQLAlchemy
from openpyxl import Workbook
from werkzeug.security import generate_password_hash, check_password_hash

app = Flask(__name__)
app.config['SECRET_KEY'] = os.environ.get('APP_SECRET_KEY', 'change-this-development-secret-before-deployment')
app.config['SQLALCHEMY_DATABASE_URI'] = os.environ.get('DATABASE_URL', 'sqlite:///school.db')
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
app.config['SESSION_COOKIE_HTTPONLY'] = True
app.config['SESSION_COOKIE_SAMESITE'] = 'Lax'
app.config['SESSION_COOKIE_SECURE'] = os.environ.get('APP_ENV') == 'production'
if app.config['SESSION_COOKIE_SECURE'] and not os.environ.get('APP_SECRET_KEY'):
    raise RuntimeError('APP_SECRET_KEY must be configured in production.')

db = SQLAlchemy(app)

# ─── Models ───────────────────────────────────────────────────────────────────

class Student(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    full_name = db.Column(db.String(120), nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password = db.Column(db.String(200), nullable=False)
    grade = db.Column(db.String(20), nullable=False)
    roll_number = db.Column(db.String(20), unique=True, nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

class Notice(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(200), nullable=False)
    content = db.Column(db.Text, nullable=False)
    category = db.Column(db.String(50), default='General')  # General, Exam, Event, Holiday
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

class ContactMessage(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), nullable=False)
    email = db.Column(db.String(120), nullable=False)
    subject = db.Column(db.String(200), nullable=False)
    message = db.Column(db.Text, nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

class GalleryImage(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(200), nullable=False)
    description = db.Column(db.String(300))
    emoji = db.Column(db.String(10), default='🏫')
    category = db.Column(db.String(50), default='General')
    created_at = db.Column(db.DateTime, default=datetime.utcnow)


class AdmissionAccount(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    mobile_hash = db.Column(db.String(64), unique=True, nullable=False)
    mobile_encrypted = db.Column(db.Text, nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)
    role = db.Column(db.String(10), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)


class AdmissionRecord(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    student_name = db.Column(db.String(120), nullable=False)
    father_name = db.Column(db.String(120), nullable=False)
    mother_name = db.Column(db.String(120), nullable=False)
    parent_mobile_encrypted = db.Column(db.Text, nullable=False)
    village = db.Column(db.String(120), nullable=False)
    aadhaar_encrypted = db.Column(db.Text)
    present_class = db.Column(db.String(40), nullable=False)
    campaign_day = db.Column(db.Date, nullable=False, index=True)
    created_by = db.Column(db.Integer, db.ForeignKey('admission_account.id'), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)


# ─── Auth Helper ──────────────────────────────────────────────────────────────

def login_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if 'student_id' not in session:
            flash('Please log in to access your portal.', 'error')
            return redirect(url_for('student_login'))
        return f(*args, **kwargs)
    return decorated


def admission_login_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if 'admission_account_id' not in session:
            flash('Please sign in to access the campaign workspace.', 'error')
            return redirect(url_for('admission_login'))
        return f(*args, **kwargs)
    return decorated


def role_required(role):
    def decorator(f):
        @wraps(f)
        @admission_login_required
        def decorated(*args, **kwargs):
            if session.get('admission_role') != role:
                flash('You do not have permission to view that page.', 'error')
                return redirect(url_for('admission_dashboard'))
            return f(*args, **kwargs)
        return decorated
    return decorator


def normalized_mobile(value):
    return re.sub(r'[\s()-]', '', value or '')


def mobile_is_valid(value):
    return bool(re.fullmatch(r'\+?\d{10,15}', value or ''))


def mobile_hash(value):
    key = app.config['SECRET_KEY'].encode('utf-8')
    return hmac.new(key, value.encode('utf-8'), hashlib.sha256).hexdigest()


def private_cipher():
    key = hashlib.sha256(app.config['SECRET_KEY'].encode('utf-8')).digest()
    return Fernet(base64.urlsafe_b64encode(key))


def encrypt_private(value):
    return private_cipher().encrypt(value.encode('utf-8')).decode('ascii')


def decrypt_private(value):
    return private_cipher().decrypt(value.encode('ascii')).decode('utf-8')


def excel_text(value):
    text = str(value or '')
    return "'" + text if text.startswith(('=', '+', '-', '@')) else text


def csrf_token():
    if 'csrf_token' not in session:
        session['csrf_token'] = secrets.token_urlsafe(32)
    return session['csrf_token']


def valid_csrf():
    submitted = request.form.get('csrf_token', '')
    expected = session.get('csrf_token', '')
    return bool(expected and hmac.compare_digest(submitted, expected))


app.jinja_env.globals['csrf_token'] = csrf_token


@app.context_processor
def admission_nav_context():
    return {
        'admission_user': session.get('admission_account_id'),
        'admission_role': session.get('admission_role'),
    }


def create_admission_account(mobile, password, role):
    account = AdmissionAccount(
        mobile_hash=mobile_hash(mobile),
        mobile_encrypted=encrypt_private(mobile),
        password_hash=generate_password_hash(password, method='pbkdf2:sha256'),
        role=role,
    )
    db.session.add(account)
    db.session.commit()
    return account


# ─── Seed Data ────────────────────────────────────────────────────────────────

def seed_data():
    if Notice.query.count() == 0:
        notices = [
            Notice(title='Annual Sports Day – Register Now!', content='Annual Sports Day will be held on July 15th. All students from Grade 1–12 are encouraged to participate. Registration forms available at the front office.', category='Event'),
            Notice(title='Mid-Term Exam Schedule Released', content='Mid-term examinations for all grades will commence from July 20th. Timetables have been shared on the student portal. Students must carry their ID cards.', category='Exam'),
            Notice(title='Summer Vacation Notice', content='The school will remain closed from May 25th to June 10th for summer vacation. Classes resume on June 11th. Have a safe and enjoyable break!', category='Holiday'),
            Notice(title='Parent-Teacher Meeting – June 28th', content='The quarterly Parent-Teacher Meeting is scheduled for June 28th from 9 AM to 1 PM. All parents are requested to attend and collect their ward\'s progress report.', category='General'),
            Notice(title='Science Fair 2026 – Entries Open', content='We invite all students from Grade 6–12 to submit their science project proposals by July 5th. Winning projects will be displayed at the district-level fair.', category='Event'),
            Notice(title='New Library Books Arrived', content='The school library has received over 500 new books across all subjects. Students can issue books starting Monday. Library hours: 8 AM – 4 PM on weekdays.', category='General'),
        ]
        db.session.add_all(notices)

    if GalleryImage.query.count() == 0:
        images = [
            GalleryImage(title='Annual Sports Day 2025', description='Students competing in track and field events on a sunny afternoon.', emoji='🏃', category='Sports'),
            GalleryImage(title='Science Exhibition', description='Award-winning science projects displayed by students of Grade 8–10.', emoji='🔬', category='Academics'),
            GalleryImage(title='Republic Day Celebration', description='Cultural programme and flag hoisting ceremony on Republic Day.', emoji='🇮🇳', category='Events'),
            GalleryImage(title='Art & Craft Workshop', description='Students showcasing their creativity at the annual art workshop.', emoji='🎨', category='Arts'),
            GalleryImage(title='Graduation Ceremony 2025', description='Grade 12 students receiving their certificates at the convocation hall.', emoji='🎓', category='Events'),
            GalleryImage(title='Football Tournament', description='Inter-house football tournament finals — Blue House vs Red House.', emoji='⚽', category='Sports'),
            GalleryImage(title='Computer Lab Session', description='Students learning programming fundamentals in the new computer lab.', emoji='💻', category='Academics'),
            GalleryImage(title='School Music Concert', description='Annual music concert featuring student performances across all grades.', emoji='🎵', category='Arts'),
            GalleryImage(title='Field Trip – Nature Reserve', description='Grade 6 students exploring the local nature reserve and bird sanctuary.', emoji='🌿', category='Events'),
        ]
        db.session.add_all(images)

    if Student.query.count() == 0:
        demo = Student(
            full_name='Demo Student',
            email='student@school.edu',
            password=generate_password_hash(
            'demo1234',
            method='pbkdf2:sha256'
            
            ),
            grade='Grade 10',
            roll_number='2026001'
        )
        db.session.add(demo)

    db.session.commit()

# ─── Routes ───────────────────────────────────────────────────────────────────

@app.route('/')
def index():
    if session.get('admission_account_id'):
        return redirect(url_for('admission_dashboard'))
    return render_template(
        'admission_home.html',
        admin_exists=AdmissionAccount.query.filter_by(role='admin').first() is not None,
    )


@app.route('/school')
def school_home():
    notices = Notice.query.order_by(Notice.created_at.desc()).limit(3).all()
    return render_template('index.html', notices=notices, user=session.get('student_name'))


@app.route('/login', methods=['GET', 'POST'])
def admission_login():
    role = request.args.get('role', request.form.get('role', 'staff'))
    if role not in ('admin', 'staff'):
        role = 'staff'
    if request.method == 'POST':
        if not valid_csrf():
            flash('Your session expired. Please try again.', 'error')
            return redirect(url_for('admission_login', role=role))
        mobile = normalized_mobile(request.form.get('mobile', ''))
        account = AdmissionAccount.query.filter_by(mobile_hash=mobile_hash(mobile)).first()
        if account and account.role == role and check_password_hash(
                account.password_hash, request.form.get('password', '')):
            session.clear()
            session['admission_account_id'] = account.id
            session['admission_role'] = account.role
            flash('Signed in successfully.', 'success')
            return redirect(url_for('admission_dashboard'))
        flash('The mobile number or password is incorrect for this account type.', 'error')
    return render_template('admission_login.html', role=role)


@app.route('/staff/register', methods=['GET', 'POST'])
def staff_register():
    if request.method == 'POST':
        if not valid_csrf():
            flash('Your session expired. Please try again.', 'error')
            return redirect(url_for('staff_register'))
        mobile = normalized_mobile(request.form.get('mobile', ''))
        password = request.form.get('password', '')
        if not mobile_is_valid(mobile):
            flash('Enter a valid mobile number, including country code if needed.', 'error')
        elif len(password) < 8:
            flash('Use a password with at least 8 characters.', 'error')
        elif AdmissionAccount.query.filter_by(mobile_hash=mobile_hash(mobile)).first():
            flash('An account already exists for that mobile number.', 'error')
        else:
            create_admission_account(mobile, password, 'staff')
            flash('Staff account created. You can now sign in.', 'success')
            return redirect(url_for('admission_login', role='staff'))
    return render_template('admission_register.html', role='staff')


@app.route('/admin/setup', methods=['GET', 'POST'])
def admin_setup():
    if AdmissionAccount.query.filter_by(role='admin').first():
        flash('An administrator account is already set up.', 'error')
        return redirect(url_for('admission_login', role='admin'))
    if request.method == 'POST':
        if not valid_csrf():
            flash('Your session expired. Please try again.', 'error')
            return redirect(url_for('admin_setup'))
        mobile = normalized_mobile(request.form.get('mobile', ''))
        password = request.form.get('password', '')
        if not mobile_is_valid(mobile):
            flash('Enter a valid mobile number, including country code if needed.', 'error')
        elif len(password) < 8:
            flash('Use a password with at least 8 characters.', 'error')
        elif AdmissionAccount.query.filter_by(mobile_hash=mobile_hash(mobile)).first():
            flash('An account already exists for that mobile number.', 'error')
        else:
            create_admission_account(mobile, password, 'admin')
            flash('Administrator account created. Sign in to get started.', 'success')
            return redirect(url_for('admission_login', role='admin'))
    return render_template('admission_register.html', role='admin')


@app.route('/forgot-password', methods=['GET', 'POST'])
def admission_forgot_password():
    role = request.args.get('role', request.form.get('role', 'staff'))
    if role not in ('admin', 'staff'):
        role = 'staff'
    if request.method == 'POST':
        if not valid_csrf():
            flash('Your session expired. Please try again.', 'error')
            return redirect(url_for('admission_forgot_password', role=role))
        # No SMS provider is configured; do not expose whether a number is registered.
        flash('For account safety, ask the school administrator to reset this account. See the recovery instructions below.', 'success')
    return render_template('admission_forgot.html', role=role)


@app.route('/dashboard')
@admission_login_required
def admission_dashboard():
    selected_day_text = request.args.get('day', date.today().isoformat())
    try:
        selected_day = date.fromisoformat(selected_day_text)
    except ValueError:
        flash('Choose a valid campaign date.', 'error')
        return redirect(url_for('admission_dashboard'))
    records = AdmissionRecord.query.filter_by(campaign_day=selected_day).order_by(
        AdmissionRecord.created_at.desc()
    ).all()
    admin = session.get('admission_role') == 'admin'
    rows = []
    for record in records:
        rows.append({
            'record': record,
            'parent_mobile': decrypt_private(record.parent_mobile_encrypted) if admin else None,
            'aadhaar': decrypt_private(record.aadhaar_encrypted)
            if admin and record.aadhaar_encrypted else None,
        })
    response = make_response(render_template(
        'admission_dashboard.html',
        records=rows,
        selected_day=selected_day.isoformat(),
        admin=admin,
        total=AdmissionRecord.query.count(),
        today_total=AdmissionRecord.query.filter_by(campaign_day=date.today()).count(),
    ))
    response.headers['Cache-Control'] = 'no-store'
    return response


@app.route('/admissions/new', methods=['GET', 'POST'])
@admission_login_required
def admission_new():
    if request.method == 'POST':
        if not valid_csrf():
            flash('Your session expired. Please try again.', 'error')
            return redirect(url_for('admission_new'))
        mobile = normalized_mobile(request.form.get('parent_mobile', ''))
        aadhaar = re.sub(r'\s', '', request.form.get('aadhaar', ''))
        try:
            campaign_day = date.fromisoformat(request.form.get('campaign_day', ''))
        except ValueError:
            campaign_day = None
        required = ('student_name', 'father_name', 'mother_name', 'village', 'present_class')
        if any(not request.form.get(field, '').strip() for field in required):
            flash('Complete all required student and parent fields.', 'error')
        elif any(
            len(request.form.get(field, '').strip()) > limit
            for field, limit in {
                'student_name': 120,
                'father_name': 120,
                'mother_name': 120,
                'village': 120,
                'present_class': 40,
            }.items()
        ):
            flash('One or more fields exceed the allowed length.', 'error')
        elif not mobile_is_valid(mobile):
            flash('Enter a valid parent mobile number.', 'error')
        elif aadhaar and not re.fullmatch(r'\d{12}', aadhaar):
            flash('Aadhaar must be 12 digits, or left blank.', 'error')
        elif not campaign_day:
            flash('Choose a valid campaign date.', 'error')
        else:
            record = AdmissionRecord(
                student_name=request.form['student_name'].strip(),
                father_name=request.form['father_name'].strip(),
                mother_name=request.form['mother_name'].strip(),
                parent_mobile_encrypted=encrypt_private(mobile),
                village=request.form['village'].strip(),
                aadhaar_encrypted=encrypt_private(aadhaar) if aadhaar else None,
                present_class=request.form['present_class'].strip(),
                campaign_day=campaign_day,
                created_by=session['admission_account_id'],
            )
            db.session.add(record)
            db.session.commit()
            flash('Admission entry saved. Parent mobile and Aadhaar are hidden from staff accounts.', 'success')
            return redirect(url_for('admission_dashboard', day=campaign_day.isoformat()))
    return render_template('admission_new.html', today=date.today().isoformat())


@app.route('/admin/export.xlsx')
@role_required('admin')
def admission_export():
    day_text = request.args.get('day', date.today().isoformat())
    try:
        selected_day = date.fromisoformat(day_text)
    except ValueError:
        flash('Choose a valid campaign date.', 'error')
        return redirect(url_for('admission_dashboard'))
    records = AdmissionRecord.query.filter_by(campaign_day=selected_day).order_by(
        AdmissionRecord.created_at.asc()
    ).all()
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = 'Admissions'
    sheet.append([
        'Student name', 'Father name', 'Mother name', 'Parent mobile',
        'Village', 'Aadhaar', 'Present class', 'Campaign date', 'Entered at',
    ])
    for record in records:
        sheet.append([
            excel_text(record.student_name),
            excel_text(record.father_name),
            excel_text(record.mother_name),
            excel_text(decrypt_private(record.parent_mobile_encrypted)),
            excel_text(record.village),
            excel_text(decrypt_private(record.aadhaar_encrypted) if record.aadhaar_encrypted else ''),
            excel_text(record.present_class),
            record.campaign_day.isoformat(),
            record.created_at.strftime('%Y-%m-%d %H:%M'),
        ])
    for column in sheet.columns:
        width = min(max(max(len(str(cell.value or '')) for cell in column) + 2, 12), 32)
        sheet.column_dimensions[column[0].column_letter].width = width
    output = BytesIO()
    workbook.save(output)
    response = make_response(output.getvalue())
    response.headers['Content-Type'] = 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
    response.headers['Content-Disposition'] = f'attachment; filename="admissions-{selected_day.isoformat()}.xlsx"'
    response.headers['Cache-Control'] = 'no-store'
    return response


@app.route('/logout', methods=['POST'])
@admission_login_required
def admission_logout():
    if not valid_csrf():
        flash('Your session expired. Please try again.', 'error')
        return redirect(url_for('admission_dashboard'))
    session.clear()
    flash('You have been signed out.', 'success')
    return redirect(url_for('index'))


@app.cli.command('reset-admission-password')
@click.option('--mobile', prompt='Account mobile number', help='Mobile number of the account to reset.')
def reset_admission_password(mobile):
    """Reset an admission account password from the trusted server console."""
    normalized = normalized_mobile(mobile)
    with app.app_context():
        db.create_all()
        account = AdmissionAccount.query.filter_by(mobile_hash=mobile_hash(normalized)).first()
        if account is None:
            raise click.ClickException('No admission account was found for that mobile number.')
        new_password = click.prompt('New password', hide_input=True, confirmation_prompt=True)
        if len(new_password) < 8:
            raise click.ClickException('Password must be at least 8 characters.')
        account.password_hash = generate_password_hash(new_password, method='pbkdf2:sha256')
        db.session.commit()
    click.echo('Password updated.')


@app.route('/admissions')
def admissions():
    return render_template('admissions.html', user=session.get('student_name'))

@app.route('/noticeboard')
def noticeboard():
    category = request.args.get('category', 'All')
    if category == 'All':
        notices = Notice.query.order_by(Notice.created_at.desc()).all()
    else:
        notices = Notice.query.filter_by(category=category).order_by(Notice.created_at.desc()).all()
    categories = ['All', 'General', 'Exam', 'Event', 'Holiday']
    return render_template('noticeboard.html', notices=notices,
                           categories=categories, active=category,
                           user=session.get('student_name'))

@app.route('/gallery')
def gallery():
    category = request.args.get('category', 'All')
    if category == 'All':
        images = GalleryImage.query.order_by(GalleryImage.created_at.desc()).all()
    else:
        images = GalleryImage.query.filter_by(category=category).order_by(GalleryImage.created_at.desc()).all()
    categories = ['All', 'Sports', 'Academics', 'Events', 'Arts']
    return render_template('gallery.html', images=images,
                           categories=categories, active=category,
                           user=session.get('student_name'))

@app.route('/contact', methods=['GET', 'POST'])
def contact():
    if request.method == 'POST':
        msg = ContactMessage(
            name=request.form['name'],
            email=request.form['email'],
            subject=request.form['subject'],
            message=request.form['message']
        )
        db.session.add(msg)
        db.session.commit()
        flash('Your message has been sent! We will get back to you within 2 working days.', 'success')
        return redirect(url_for('contact'))
    return render_template('contact.html', user=session.get('student_name'))

# ─── Student Portal ───────────────────────────────────────────────────────────

@app.route('/portal/login', methods=['GET', 'POST'])
def student_login():
    if 'student_id' in session:
        return redirect(url_for('student_portal'))
    if request.method == 'POST':
        email = request.form['email']
        password=generate_password_hash(
        request.form['password'],
        method='pbkdf2:sha256'
        ),
        student = Student.query.filter_by(email=email).first()
        if student and check_password_hash(student.password, password):
            session['student_id'] = student.id
            session['student_name'] = student.full_name
            flash(f'Welcome back, {student.full_name}!', 'success')
            return redirect(url_for('student_portal'))
        flash('Invalid email or password. Try student@school.edu / demo1234', 'error')
    return render_template('student_login.html')

@app.route('/portal/register', methods=['GET', 'POST'])
def student_register():
    if request.method == 'POST':
        existing = Student.query.filter_by(email=request.form['email']).first()
        if existing:
            flash('Email already registered.', 'error')
            return render_template('student_register.html')
        roll_exists = Student.query.filter_by(roll_number=request.form['roll_number']).first()
        if roll_exists:
            flash('Roll number already registered.', 'error')
            return render_template('student_register.html')
        student = Student(
            full_name=request.form['full_name'],
            email=request.form['email'],
            password=generate_password_hash(request.form['password']),
            grade=request.form['grade'],
            roll_number=request.form['roll_number']
        )
        db.session.add(student)
        db.session.commit()
        session['student_id'] = student.id
        session['student_name'] = student.full_name
        flash(f'Welcome, {student.full_name}! Your portal account is ready.', 'success')
        return redirect(url_for('student_portal'))
    return render_template('student_register.html')

@app.route('/portal')
@login_required
def student_portal():
    student = Student.query.get(session['student_id'])
    notices = Notice.query.order_by(Notice.created_at.desc()).limit(5).all()
    return render_template('student_portal.html', student=student, notices=notices)

@app.route('/portal/logout')
def student_logout():
    session.clear()
    flash('You have been logged out successfully.', 'success')
    return redirect(url_for('index'))

# ─── Run ──────────────────────────────────────────────────────────────────────

if __name__ == '__main__':
    with app.app_context():
        db.create_all()
        seed_data()
    app.run(debug=True)
