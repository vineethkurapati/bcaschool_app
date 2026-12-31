import unittest
from io import BytesIO
import os

from openpyxl import load_workbook

os.environ['DATABASE_URL'] = 'sqlite://'
from app import AdmissionAccount, AdmissionRecord, app, db


class AdmissionAppTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        app.config.update(
            TESTING=True,
            SECRET_KEY='test-only-secret-key',
            SQLALCHEMY_DATABASE_URI='sqlite://',
        )
        with app.app_context():
            db.create_all()

    @classmethod
    def tearDownClass(cls):
        with app.app_context():
            db.drop_all()

    def setUp(self):
        with app.app_context():
            db.drop_all()
            db.create_all()
        self.admin = app.test_client()

    def csrf(self, client):
        with client.session_transaction() as session:
            return session['csrf_token']

    def create_account(self, client, path, mobile, password):
        client.get(path)
        response = client.post(path, data={
            'csrf_token': self.csrf(client),
            'mobile': mobile,
            'password': password,
        })
        self.assertEqual(response.status_code, 302)

    def login(self, client, role, mobile, password):
        path = f'/login?role={role}'
        client.get(path)
        return client.post(path, data={
            'csrf_token': self.csrf(client),
            'role': role,
            'mobile': mobile,
            'password': password,
        })

    def test_staff_cannot_view_private_fields_and_admin_can_export_them(self):
        self.create_account(self.admin, '/admin/setup', '9491920982', 'admin-pass-123')
        self.assertEqual(self.login(self.admin, 'admin', '9491920982', 'admin-pass-123').status_code, 302)

        staff = app.test_client()
        self.create_account(staff, '/staff/register', '8888888888', 'staff-pass-123')
        self.assertEqual(self.login(staff, 'staff', '8888888888', 'staff-pass-123').status_code, 302)
        staff.get('/admissions/new')
        response = staff.post('/admissions/new', data={
            'csrf_token': self.csrf(staff),
            'student_name': 'Ananya Rao',
            'father_name': '=HYPERLINK("https://example.com")',
            'mother_name': 'Lakshmi Rao',
            'parent_mobile': '9876543210',
            'village': 'Kasumuru',
            'aadhaar': '123456789012',
            'present_class': 'Class 5',
            'campaign_day': '2026-12-31',
        })
        self.assertEqual(response.status_code, 302)
        staff_page = staff.get('/dashboard?day=2026-12-31')
        self.assertEqual(staff_page.headers['Cache-Control'], 'no-store')
        self.assertIn(b'Hidden from staff', staff_page.data)
        self.assertNotIn(b'9876543210', staff_page.data)
        self.assertNotIn(b'123456789012', staff_page.data)
        self.assertEqual(staff.get('/admin/export.xlsx?day=2026-12-31').status_code, 302)

        admin_page = self.admin.get('/dashboard?day=2026-12-31')
        self.assertEqual(admin_page.headers['Cache-Control'], 'no-store')
        self.assertIn(b'9876543210', admin_page.data)
        self.assertIn(b'123456789012', admin_page.data)
        export = self.admin.get('/admin/export.xlsx?day=2026-12-31')
        self.assertEqual(export.status_code, 200)
        self.assertIn('spreadsheetml', export.content_type)
        workbook = load_workbook(BytesIO(export.data), read_only=True)
        values = list(workbook.active.values)
        self.assertEqual(values[1][0], 'Ananya Rao')
        self.assertEqual(values[1][1], '\'=HYPERLINK("https://example.com")')
        self.assertEqual(workbook.active['B2'].data_type, 's')
        self.assertEqual(values[1][3], '9876543210')
        self.assertEqual(values[1][5], '123456789012')

        with app.app_context():
            record = AdmissionRecord.query.one()
            self.assertNotIn('9876543210', record.parent_mobile_encrypted)
            self.assertNotIn('123456789012', record.aadhaar_encrypted)
            self.assertEqual(AdmissionAccount.query.count(), 2)

    def test_admin_setup_is_one_time_and_role_login_is_enforced(self):
        self.create_account(self.admin, '/admin/setup', '9491920982', 'admin-pass-123')
        self.assertEqual(self.admin.get('/admin/setup').status_code, 302)
        response = self.login(self.admin, 'staff', '9491920982', 'admin-pass-123')
        self.assertEqual(response.status_code, 200)
        self.assertIn(b'incorrect', response.data)


if __name__ == '__main__':
    unittest.main()
