
from flask import Flask, render_template, request, jsonify, redirect, url_for, flash, session, send_file
from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager, UserMixin, login_user, logout_user, login_required, current_user
from werkzeug.security import generate_password_hash, check_password_hash
from datetime import datetime, date, timedelta
import qrcode
import io
import base64
import json
import os
from functools import wraps

app = Flask(__name__)
app.config['SECRET_KEY'] = 'your-secret-key-change-in-production'
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///attendance.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
app.config['UPLOAD_FOLDER'] = 'static/qrcodes'

db = SQLAlchemy(app)
login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = 'login'

# Database Models
class User(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password_hash = db.Column(db.String(120), nullable=False)
    role = db.Column(db.String(20), nullable=False)  # admin, teacher, student
    full_name = db.Column(db.String(100), nullable=False)
    phone = db.Column(db.String(20))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    is_active = db.Column(db.Boolean, default=True)

    # Student specific fields
    student_id = db.Column(db.String(50), unique=True)
    department = db.Column(db.String(50))
    year = db.Column(db.Integer)
    semester = db.Column(db.Integer)

    # Teacher specific fields
    teacher_id = db.Column(db.String(50), unique=True)
    designation = db.Column(db.String(50))

    attendances = db.relationship('Attendance', backref='student', lazy=True, foreign_keys='Attendance.student_id')
    courses_teaching = db.relationship('Course', backref='teacher', lazy=True)

class Course(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    code = db.Column(db.String(20), unique=True, nullable=False)
    name = db.Column(db.String(100), nullable=False)
    department = db.Column(db.String(50), nullable=False)
    year = db.Column(db.Integer, nullable=False)
    semester = db.Column(db.Integer, nullable=False)
    teacher_id = db.Column(db.Integer, db.ForeignKey('user.id'))
    schedule = db.Column(db.String(200))
    room = db.Column(db.String(50))
    is_active = db.Column(db.Boolean, default=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    sessions = db.relationship('Session', backref='course', lazy=True, cascade='all, delete-orphan')
    enrollments = db.relationship('Enrollment', backref='course', lazy=True, cascade='all, delete-orphan')

class Enrollment(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(db.Integer, db.ForeignKey('user.id'))
    course_id = db.Column(db.Integer, db.ForeignKey('course.id'))
    enrolled_at = db.Column(db.DateTime, default=datetime.utcnow)

    student = db.relationship('User', backref='enrollments')

class Session(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    course_id = db.Column(db.Integer, db.ForeignKey('course.id'))
    date = db.Column(db.Date, nullable=False)
    start_time = db.Column(db.Time, nullable=False)
    end_time = db.Column(db.Time, nullable=False)
    qr_code = db.Column(db.String(500))
    qr_expiry = db.Column(db.DateTime)
    status = db.Column(db.String(20), default='active')  # active, completed, cancelled
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    attendances = db.relationship('Attendance', backref='session', lazy=True, cascade='all, delete-orphan')

class Attendance(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(db.Integer, db.ForeignKey('user.id'))
    session_id = db.Column(db.Integer, db.ForeignKey('session.id'))
    status = db.Column(db.String(20), default='present')  # present, absent, late, excused
    marked_at = db.Column(db.DateTime, default=datetime.utcnow)
    marked_by = db.Column(db.String(20), default='qr')  # qr, manual, system
    location = db.Column(db.String(100))
    device_info = db.Column(db.String(200))
    notes = db.Column(db.Text)

class AttendanceLog(db.Model):
    id = db.Column(db.Column(db.Integer, primary_key=True))
    action = db.Column(db.String(50), nullable=False)
    details = db.Column(db.Text)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'))
    timestamp = db.Column(db.DateTime, default=datetime.utcnow)
    ip_address = db.Column(db.String(50))

# Role-based access control
def role_required(*roles):
    def decorator(f):
        @wraps(f)
        def decorated_function(*args, **kwargs):
            if not current_user.is_authenticated or current_user.role not in roles:
                flash('Access denied!', 'error')
                return redirect(url_for('dashboard'))
            return f(*args, **kwargs)
        return decorated_function
    return decorator

@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))

# Routes
@app.route('/')
def index():
    if current_user.is_authenticated:
        return redirect(url_for('dashboard'))
    return render_template('landing.html')

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form.get('username')
        password = request.form.get('password')
        user = User.query.filter_by(username=username).first()

        if user and check_password_hash(user.password_hash, password):
            if not user.is_active:
                flash('Account is deactivated!', 'error')
                return redirect(url_for('login'))
            login_user(user)
            log_action('login', f'User {username} logged in', user.id)
            return redirect(url_for('dashboard'))
        flash('Invalid username or password!', 'error')
    return render_template('login.html')

@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        username = request.form.get('username')
        email = request.form.get('email')
        password = request.form.get('password')
        full_name = request.form.get('full_name')
        role = request.form.get('role', 'student')

        if User.query.filter_by(username=username).first():
            flash('Username already exists!', 'error')
            return redirect(url_for('register'))

        user = User(
            username=username,
            email=email,
            password_hash=generate_password_hash(password),
            role=role,
            full_name=full_name,
            student_id=request.form.get('student_id') if role == 'student' else None,
            teacher_id=request.form.get('teacher_id') if role == 'teacher' else None,
            department=request.form.get('department'),
            year=int(request.form.get('year', 1)) if role == 'student' else None,
            semester=int(request.form.get('semester', 1)) if role == 'student' else None,
            designation=request.form.get('designation') if role == 'teacher' else None
        )

        db.session.add(user)
        db.session.commit()
        flash('Registration successful! Please login.', 'success')
        return redirect(url_for('login'))

    return render_template('register.html')

@app.route('/logout')
@login_required
def logout():
    log_action('logout', f'User {current_user.username} logged out', current_user.id)
    logout_user()
    flash('Logged out successfully!', 'success')
    return redirect(url_for('login'))

@app.route('/dashboard')
@login_required
def dashboard():
    if current_user.role == 'admin':
        stats = get_admin_stats()
        return render_template('admin_dashboard.html', stats=stats)
    elif current_user.role == 'teacher':
        stats = get_teacher_stats(current_user.id)
        return render_template('teacher_dashboard.html', stats=stats)
    else:
        stats = get_student_stats(current_user.id)
        return render_template('student_dashboard.html', stats=stats)

@app.route('/courses')
@login_required
def courses():
    if current_user.role == 'admin':
        all_courses = Course.query.all()
    elif current_user.role == 'teacher':
        all_courses = Course.query.filter_by(teacher_id=current_user.id).all()
    else:
        enrolled = Enrollment.query.filter_by(student_id=current_user.id).all()
        all_courses = [e.course for e in enrolled]
    return render_template('courses.html', courses=all_courses)

@app.route('/courses/create', methods=['POST'])
@login_required
@role_required('admin', 'teacher')
def create_course():
    data = request.get_json() or request.form
    course = Course(
        code=data.get('code'),
        name=data.get('name'),
        department=data.get('department'),
        year=int(data.get('year', 1)),
        semester=int(data.get('semester', 1)),
        teacher_id=current_user.id if current_user.role == 'teacher' else data.get('teacher_id'),
        schedule=data.get('schedule'),
        room=data.get('room')
    )
    db.session.add(course)
    db.session.commit()
    log_action('create_course', f'Created course {course.code}', current_user.id)
    return jsonify({'success': True, 'message': 'Course created!', 'id': course.id})

@app.route('/courses/<int:course_id>')
@login_required
def course_detail(course_id):
    course = Course.query.get_or_404(course_id)
    sessions = Session.query.filter_by(course_id=course_id).order_by(Session.date.desc()).all()

    if current_user.role == 'student':
        enrollment = Enrollment.query.filter_by(student_id=current_user.id, course_id=course_id).first()
        if not enrollment:
            flash('You are not enrolled in this course!', 'error')
            return redirect(url_for('courses'))

    return render_template('course_detail.html', course=course, sessions=sessions)

@app.route('/sessions/create', methods=['POST'])
@login_required
@role_required('admin', 'teacher')
def create_session():
    data = request.get_json() or request.form
    course_id = data.get('course_id')
    course = Course.query.get_or_404(course_id)

    if current_user.role == 'teacher' and course.teacher_id != current_user.id:
        return jsonify({'success': False, 'message': 'Unauthorized!'}), 403

    # Generate unique QR code data
    qr_data = json.dumps({
        'session_id': None,  # Will be set after creation
        'course_id': course_id,
        'timestamp': datetime.now().isoformat(),
        'expiry': (datetime.now() + timedelta(minutes=int(data.get('duration', 15)))).isoformat()
    })

    session_obj = Session(
        course_id=course_id,
        date=datetime.strptime(data.get('date'), '%Y-%m-%d').date(),
        start_time=datetime.strptime(data.get('start_time'), '%H:%M').time(),
        end_time=datetime.strptime(data.get('end_time'), '%H:%M').time(),
        qr_code=qr_data,
        qr_expiry=datetime.now() + timedelta(minutes=int(data.get('duration', 15)))
    )

    db.session.add(session_obj)
    db.session.commit()

    # Update QR code with actual session ID
    qr_data_dict = json.loads(qr_data)
    qr_data_dict['session_id'] = session_obj.id
    session_obj.qr_code = json.dumps(qr_data_dict)
    db.session.commit()

    log_action('create_session', f'Created session for course {course.code}', current_user.id)
    return jsonify({'success': True, 'session_id': session_obj.id})

@app.route('/sessions/<int:session_id>/qr')
@login_required
@role_required('admin', 'teacher')
def get_session_qr(session_id):
    session_obj = Session.query.get_or_404(session_id)
    course = Course.query.get(session_obj.course_id)

    if current_user.role == 'teacher' and course.teacher_id != current_user.id:
        return jsonify({'success': False}), 403

    # Generate QR code image
    qr = qrcode.QRCode(version=1, box_size=10, border=5)
    qr.add_data(session_obj.qr_code)
    qr.make(fit=True)

    img = qr.make_image(fill_color="black", back_color="white")
    img_io = io.BytesIO()
    img.save(img_io, 'PNG')
    img_io.seek(0)

    img_base64 = base64.b64encode(img_io.getvalue()).decode()

    return jsonify({
        'success': True,
        'qr_image': f'data:image/png;base64,{img_base64}',
        'qr_data': session_obj.qr_code,
        'expiry': session_obj.qr_expiry.isoformat() if session_obj.qr_expiry else None
    })

@app.route('/attendance/mark', methods=['POST'])
@login_required
def mark_attendance():
    if current_user.role != 'student':
        return jsonify({'success': False, 'message': 'Only students can mark attendance!'}), 403

    data = request.get_json() or request.form
    qr_data_str = data.get('qr_data')

    try:
        qr_data = json.loads(qr_data_str)
    except:
        return jsonify({'success': False, 'message': 'Invalid QR code!'}), 400

    session_id = qr_data.get('session_id')
    session_obj = Session.query.get(session_id)

    if not session_obj:
        return jsonify({'success': False, 'message': 'Session not found!'}), 404

    if session_obj.status != 'active':
        return jsonify({'success': False, 'message': 'Session is not active!'}), 400

    if session_obj.qr_expiry and datetime.now() > session_obj.qr_expiry:
        return jsonify({'success': False, 'message': 'QR code has expired!'}), 400

    # Check if already marked
    existing = Attendance.query.filter_by(student_id=current_user.id, session_id=session_id).first()
    if existing:
        return jsonify({'success': False, 'message': 'Attendance already marked!'}), 400

    # Check enrollment
    enrollment = Enrollment.query.filter_by(student_id=current_user.id, course_id=session_obj.course_id).first()
    if not enrollment:
        return jsonify({'success': False, 'message': 'Not enrolled in this course!'}), 403

    # Determine status based on time
    now = datetime.now().time()
    status = 'present'
    if now > session_obj.start_time:
        # If more than 15 minutes late
        start_dt = datetime.combine(date.today(), session_obj.start_time)
        current_dt = datetime.combine(date.today(), now)
        if (current_dt - start_dt).total_seconds() > 900:
            status = 'late'

    attendance = Attendance(
        student_id=current_user.id,
        session_id=session_id,
        status=status,
        marked_by='qr',
        location=data.get('location'),
        device_info=request.headers.get('User-Agent')
    )

    db.session.add(attendance)
    db.session.commit()

    log_action('mark_attendance', f'Marked attendance for session {session_id}', current_user.id)
    return jsonify({'success': True, 'message': f'Attendance marked as {status}!', 'status': status})

@app.route('/attendance/manual', methods=['POST'])
@login_required
@role_required('admin', 'teacher')
def mark_manual_attendance():
    data = request.get_json() or request.form
    attendance = Attendance(
        student_id=data.get('student_id'),
        session_id=data.get('session_id'),
        status=data.get('status', 'present'),
        marked_by='manual',
        notes=data.get('notes')
    )
    db.session.add(attendance)
    db.session.commit()
    log_action('manual_attendance', f'Manual attendance marked for student {data.get("student_id")}', current_user.id)
    return jsonify({'success': True})

@app.route('/attendance/report/<int:course_id>')
@login_required
def attendance_report(course_id):
    course = Course.query.get_or_404(course_id)
    sessions = Session.query.filter_by(course_id=course_id).order_by(Session.date.desc()).all()

    if current_user.role == 'teacher' and course.teacher_id != current_user.id:
        return redirect(url_for('dashboard'))

    # Get all students enrolled
    enrollments = Enrollment.query.filter_by(course_id=course_id).all()
    students = [e.student for e in enrollments]

    report_data = []
    for student in students:
        student_data = {'student': student, 'sessions': []}
        total_present = 0
        total_sessions = len(sessions)

        for sess in sessions:
            att = Attendance.query.filter_by(student_id=student.id, session_id=sess.id).first()
            if att:
                student_data['sessions'].append(att.status)
                if att.status in ['present', 'late']:
                    total_present += 1
            else:
                student_data['sessions'].append('absent')

        student_data['attendance_rate'] = (total_present / total_sessions * 100) if total_sessions > 0 else 0
        report_data.append(student_data)

    return render_template('attendance_report.html', course=course, sessions=sessions, report_data=report_data)

@app.route('/api/students')
@login_required
@role_required('admin', 'teacher')
def get_students():
    students = User.query.filter_by(role='student').all()
    return jsonify([{
        'id': s.id,
        'full_name': s.full_name,
        'student_id': s.student_id,
        'department': s.department,
        'year': s.year,
        'email': s.email
    } for s in students])

@app.route('/api/enroll', methods=['POST'])
@login_required
@role_required('admin', 'teacher')
def enroll_student():
    data = request.get_json() or request.form
    enrollment = Enrollment(
        student_id=data.get('student_id'),
        course_id=data.get('course_id')
    )
    db.session.add(enrollment)
    db.session.commit()
    return jsonify({'success': True})

@app.route('/scan')
@login_required
def scan_qr():
    if current_user.role != 'student':
        flash('Only students can scan QR codes!', 'error')
        return redirect(url_for('dashboard'))
    return render_template('scan_qr.html')

@app.route('/profile')
@login_required
def profile():
    return render_template('profile.html', user=current_user)

@app.route('/profile/update', methods=['POST'])
@login_required
def update_profile():
    data = request.get_json() or request.form
    current_user.full_name = data.get('full_name', current_user.full_name)
    current_user.email = data.get('email', current_user.email)
    current_user.phone = data.get('phone', current_user.phone)
    if data.get('password'):
        current_user.password_hash = generate_password_hash(data.get('password'))
    db.session.commit()
    return jsonify({'success': True})

# Helper functions
def get_admin_stats():
    return {
        'total_students': User.query.filter_by(role='student').count(),
        'total_teachers': User.query.filter_by(role='teacher').count(),
        'total_courses': Course.query.count(),
        'today_sessions': Session.query.filter_by(date=date.today()).count(),
        'today_attendance': Attendance.query.filter(
            Attendance.marked_at >= datetime.combine(date.today(), datetime.min.time())
        ).count()
    }

def get_teacher_stats(teacher_id):
    courses = Course.query.filter_by(teacher_id=teacher_id).all()
    course_ids = [c.id for c in courses]
    today_sessions = Session.query.filter(
        Session.course_id.in_(course_ids),
        Session.date == date.today()
    ).count()
    return {
        'total_courses': len(courses),
        'today_sessions': today_sessions,
        'total_students': sum([c.enrollments.count() for c in courses])
    }

def get_student_stats(student_id):
    enrollments = Enrollment.query.filter_by(student_id=student_id).all()
    course_ids = [e.course_id for e in enrollments]
    sessions = Session.query.filter(Session.course_id.in_(course_ids)).all()

    total_sessions = len(sessions)
    attended = Attendance.query.filter(
        Attendance.student_id == student_id,
        Attendance.status.in_(['present', 'late'])
    ).count()

    return {
        'total_courses': len(enrollments),
        'total_sessions': total_sessions,
        'attended': attended,
        'attendance_rate': (attended / total_sessions * 100) if total_sessions > 0 else 0
    }

def log_action(action, details, user_id=None):
    log = AttendanceLog(action=action, details=details, user_id=user_id)
    db.session.add(log)
    db.session.commit()

@app.route('/api/analytics')
@login_required
@role_required('admin', 'teacher')
def get_analytics():
    course_id = request.args.get('course_id', type=int)

    if course_id:
        sessions = Session.query.filter_by(course_id=course_id).order_by(Session.date).all()
    else:
        sessions = Session.query.order_by(Session.date).all()

    data = {
        'labels': [s.date.strftime('%Y-%m-%d') for s in sessions],
        'present': [],
        'absent': [],
        'late': []
    }

    for s in sessions:
        present = Attendance.query.filter_by(session_id=s.id, status='present').count()
        late = Attendance.query.filter_by(session_id=s.id, status='late').count()
        absent = Attendance.query.filter_by(session_id=s.id, status='absent').count()
        data['present'].append(present)
        data['absent'].append(absent)
        data['late'].append(late)

    return jsonify(data)

# Initialize database with sample data
def init_db():
    with app.app_context():
        db.create_all()

        # Create admin if not exists
        if not User.query.filter_by(username='admin').first():
            admin = User(
                username='admin',
                email='admin@college.edu',
                password_hash=generate_password_hash('admin123'),
                role='admin',
                full_name='System Administrator'
            )
            db.session.add(admin)

            # Create sample teacher
            teacher = User(
                username='teacher1',
                email='teacher@college.edu',
                password_hash=generate_password_hash('teacher123'),
                role='teacher',
                full_name='Dr. John Smith',
                teacher_id='T001',
                designation='Professor',
                department='Computer Science'
            )
            db.session.add(teacher)

            # Create sample students
            for i in range(1, 6):
                student = User(
                    username=f'student{i}',
                    email=f'student{i}@college.edu',
                    password_hash=generate_password_hash(f'student{i}123'),
                    role='student',
                    full_name=f'Student {i}',
                    student_id=f'S2024{i:03d}',
                    department='Computer Science',
                    year=2,
                    semester=4
                )
                db.session.add(student)

            db.session.commit()

            # Create sample course
            course = Course(
                code='CS301',
                name='Database Management Systems',
                department='Computer Science',
                year=2,
                semester=4,
                teacher_id=teacher.id,
                schedule='Mon, Wed 10:00-11:30',
                room='Room 301'
            )
            db.session.add(course)
            db.session.commit()

            # Enroll students
            for i in range(1, 6):
                student = User.query.filter_by(username=f'student{i}').first()
                enrollment = Enrollment(student_id=student.id, course_id=course.id)
                db.session.add(enrollment)

            db.session.commit()
            print('Database initialized with sample data!')

if __name__ == '__main__':
    init_db()
    app.run(debug=True, host='0.0.0.0', port=5000)
