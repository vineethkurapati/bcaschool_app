from flask import Flask, render_template, request, redirect, url_for, session, flash, jsonify
from flask_sqlalchemy import SQLAlchemy
from werkzeug.security import generate_password_hash, check_password_hash
from datetime import datetime
from functools import wraps

app = Flask(__name__)
app.config['SECRET_KEY'] = 'school-secret-change-in-production'
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///school.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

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

# ─── Auth Helper ──────────────────────────────────────────────────────────────

def login_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if 'student_id' not in session:
            flash('Please log in to access your portal.', 'error')
            return redirect(url_for('student_login'))
        return f(*args, **kwargs)
    return decorated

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
    notices = Notice.query.order_by(Notice.created_at.desc()).limit(3).all()
    return render_template('index.html', notices=notices, user=session.get('student_name'))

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
