# BCA-admission-entry

A field-admissions workspace for Brilliant Children’s Academy’s village campaign. Staff can record admission enquiries by campaign date; administrators can review protected parent details and export a day’s entries to an Excel workbook.

## Run locally

```bash
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt

# Create a private key once; reuse it every time you start the app.
mkdir -p "$HOME/.config/bca-admission-entry"
chmod 700 "$HOME/.config/bca-admission-entry"
if [ ! -f "$HOME/.config/bca-admission-entry/app-secret" ]; then
  umask 077
  python -c 'import secrets; print(secrets.token_urlsafe(48))' > "$HOME/.config/bca-admission-entry/app-secret"
fi
export APP_SECRET_KEY="$(cat "$HOME/.config/bca-admission-entry/app-secret")"
python app.py
```

Open **http://localhost:5000**. The first administrator is created through **Create the initial administrator account** on the home page. Staff can create their own account using a mobile number and password. Admin and staff use separate sign-in modes.

The SQLite database is created in Flask’s `instance` directory. Keep `APP_SECRET_KEY` stable and private: it protects sessions and encrypts admission-account mobile numbers, parent mobile numbers, and Aadhaar values at rest. Changing or deleting the key without a planned key rotation makes existing encrypted values unreadable. Back up the database and the secret separately and securely.

## Campaign workflow

1. Sign in as staff or administrator and choose **New admission**.
2. Enter the student’s name, parent names, parent mobile, village, present class, and campaign date. Aadhaar is optional; collect it only when necessary.
3. Browse saved records by campaign date on the dashboard.
4. Administrators can view parent mobile and Aadhaar details and download the selected date as an `.xlsx` workbook. Staff never receive decrypted values from the server.

The workbook contains sensitive information; store and share it securely.

## Tests

```bash
python -m unittest discover -s tests -v
```

## Account recovery

SMS verification is not configured, so the forgot-password page directs users to a safe, administrator-managed reset rather than allowing an unverified password change. A trusted server operator can reset either account type:

```bash
flask --app app.py reset-admission-password --mobile 9876543210
```

The command prompts for a new password without echoing it. For production, configure HTTPS, set `APP_ENV=production` and a strong persistent `APP_SECRET_KEY`, restrict staff account creation as appropriate, and configure a verified SMS recovery provider before enabling self-service resets.

## Existing school website

The former school website home page is still available at `/school`; the root page now opens the admissions workspace.
