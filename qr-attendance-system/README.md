# QR Code Student Attendance Management System

A modern, full-stack web application for college attendance management using QR code technology.

## Features

- **QR Code Attendance**: Generate and scan QR codes for instant attendance marking
- **Role-Based Access**: Admin, Teacher, and Student dashboards
- **Real-time Analytics**: Track attendance patterns and generate reports
- **Secure**: Encrypted passwords, session-based authentication, QR code expiry
- **Responsive Design**: Works on desktop, tablet, and mobile devices

## Tech Stack

- **Backend**: Flask (Python)
- **Database**: SQLite with SQLAlchemy ORM
- **Frontend**: HTML5, CSS3, JavaScript
- **QR Scanning**: html5-qrcode library
- **Charts**: Chart.js

## Installation

1. Install dependencies:
```bash
pip install -r requirements.txt
```

2. Run the application:
```bash
python app.py
```

3. Open your browser and go to `http://localhost:5000`

## Default Login Credentials

| Role | Username | Password |
|------|----------|----------|
| Admin | admin | admin123 |
| Teacher | teacher1 | teacher123 |
| Student | student1 | student1123 |
| Student | student2 | student2123 |
| Student | student3 | student3123 |
| Student | student4 | student4123 |
| Student | student5 | student5123 |

## Project Structure

```
qr-attendance-system/
├── app.py                 # Main Flask application
├── requirements.txt       # Python dependencies
├── templates/             # HTML templates
│   ├── landing.html
│   ├── login.html
│   ├── register.html
│   ├── admin_dashboard.html
│   ├── teacher_dashboard.html
│   ├── student_dashboard.html
│   ├── courses.html
│   ├── course_detail.html
│   ├── scan_qr.html
│   ├── attendance_report.html
│   └── profile.html
└── static/                # Static files
    └── qrcodes/           # Generated QR codes
```

## How It Works

1. **Teacher** creates a course and schedules sessions
2. **Teacher** generates a QR code for each session (with expiry time)
3. **Students** scan the QR code using their device camera
4. **System** validates the QR code and marks attendance
5. **Everyone** can view attendance reports and analytics

## API Endpoints

- `POST /courses/create` - Create a new course
- `POST /sessions/create` - Create a new session
- `GET /sessions/<id>/qr` - Get QR code for a session
- `POST /attendance/mark` - Mark attendance via QR scan
- `POST /attendance/manual` - Manual attendance marking
- `GET /api/analytics` - Get attendance analytics data
- `GET /api/students` - Get all students
- `POST /api/enroll` - Enroll student in course

## License

MIT License
