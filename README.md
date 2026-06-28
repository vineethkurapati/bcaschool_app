# Greenfield Academy — Flask School Website

A full-featured school website for Primary, Middle, and High School (Grade 1–12).

## Pages Included

| Page | URL | Description |
|---|---|---|
| Home | `/` | Hero, features, notice preview, grades, CTA |
| Admissions | `/admissions` | Process, dates, fees, documents, enquiry form |
| Notice Board | `/noticeboard` | Filterable announcements (General/Exam/Event/Holiday) |
| Gallery | `/gallery` | Filterable photo gallery (Sports/Academics/Events/Arts) |
| Contact | `/contact` | Contact form + school info |
| Student Login | `/portal/login` | Secure login |
| Student Register | `/portal/register` | New student account |
| Student Portal | `/portal` | Dashboard with notices, timetable, quick links |

## Setup & Run

```bash
# 1. Create and activate virtual environment
python -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate

# 2. Install dependencies
pip install -r requirements.txt

# 3. Run the server
python app.py
```

Open **http://localhost:5000**

The database is created automatically with sample notices, gallery images, and a demo student account.

## Demo Login (Student Portal)
- **Email:** student@school.edu  
- **Password:** demo1234

## Project Structure

```
school_app/
├── app.py
├── requirements.txt
├── static/
│   ├── css/style.css
│   └── js/main.js
└── templates/
    ├── base.html
    ├── index.html
    ├── admissions.html
    ├── noticeboard.html
    ├── gallery.html
    ├── contact.html
    ├── student_login.html
    ├── student_register.html
    └── student_portal.html
```

## Customisation Tips
- Change school name/details in `base.html` and `app.py`
- Add notices via the database or build an admin panel
- Replace gallery emoji placeholders with real images using `<img>` tags
- Set `SECRET_KEY` to a long random string before deploying
