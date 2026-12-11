# Gym Management System

A web-based Gym Management System built using Python and Flask to manage gym members, memberships, payments, and receipts.

## Features

- Admin login
- Add and edit gym members
- Renew memberships
- Track expired memberships
- Record member payments
- Generate payment receipts
- Print receipts
- Send payment receipts through Gmail

## Technologies Used

- Python
- Flask
- SQLite
- HTML and CSS
- Flask-Mail
- python-dotenv

## Installation and Setup

1. Clone this repository:

   ```bash
   git clone https://github.com/deepakdeepu0631/gym-management-system.git
   ```

2. Navigate to the project folder:

   ```bash
   cd gym-management-system
   ```

3. Install dependencies:

   ```bash
   pip3 install -r requirements.txt
   ```

4. Create a `.env` file in the project folder and configure the required environment variables:

   ```text
   FLASK_SECRET_KEY=your_secret_key
   ADMIN_USERNAME=your_admin_username
   ADMIN_PASSWORD=your_admin_password
   MAIL_USERNAME=your_gmail_address
   MAIL_PASSWORD=your_gmail_app_password
   ```

   Replace the example values with your own credentials. Never upload your `.env` file to GitHub.

5. Run the application:

   ```bash
   python3 app.py
   ```

6. Open your browser and visit:

   `http://127.0.0.1:5001`

## Project Purpose

This project was developed to practise Python programming, Flask web development, database management, authentication, and email integration.
## Screenshots

### Dashboard

![Gym Management Dashboard](screenshots/dashboard.png)
### Members

![Gym Members Page](screenshots/members.png)
### Payments

![Gym Payments Page](screenshots/payments.png)