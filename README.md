# Spendly

**Track every rupee. Own your finances.**

Spendly is a lightweight personal expense tracker built with Flask and SQLite. Register, log in, add expenses, set date filters, view category breakdowns, and edit or delete your expenses — all from a clean, responsive interface.

---

## Features

- **User authentication** — secure registration and login with hashed passwords
- **Add expenses** — log amount, category, date, and optional description
- **Edit & delete expenses** — modify or remove any expense you own
- **Date filters** — view expenses by preset period (this month, last 3/6 months) or custom date range
- **Category breakdown** — see spending distribution across categories with visual bar charts
- **Summary stats** — total spent, transaction count, and top category at a glance
- **Flash messages** — instant feedback on actions and validation errors

---

## Tech Stack

| Layer | Tech |
|-------|------|
| Backend | Flask 3.1.3 |
| Database | SQLite (`spendly.db`) |
| Testing | pytest 8.3.5, pytest-flask 1.3.0 |
| Templates | Jinja2 |
| Styling | Custom CSS (design tokens, responsive layout) |

---

## Project Structure

```
spendly/
├── app.py                 # Flask app — routes, DB init, request handling
├── requirements.txt       # Python dependencies
├── CLAUDE.md              # Project guidance for Claude Code
├── database/
│   ├── db.py              # SQLite connection, init_db, seed_db, get_db
│   └── queries.py         # DB helpers (users, categories, expenses)
├── static/
│   ├── css/style.css      # Design tokens, layout, components
│   └── js/main.js         # Placeholder for student JavaScript
├── templates/
│   ├── base.html          # Base layout with navbar, flash messages, footer
│   ├── landing.html       # Landing page
│   ├── login.html         # Login form
│   ├── register.html      # Registration form
│   ├── profile.html       # Dashboard: stats, transactions, filters, actions
│   ├── add_expense.html   # Add expense form
│   ├── edit_expense.html  # Edit expense form
│   ├── terms.html         # Terms and Conditions
│   └── privacy.html       # Privacy Policy
├── tests/
│   └── test_edit_delete_expenses.py  # Tests for add/edit/delete feature
├── spendly.db             # SQLite database (gitignored, created on startup)
└── README.md
```

---

## Getting Started

### 1. Clone the repository

```bash
git clone https://github.com/Raghav06-bit/spendly-new.git
cd spendly-new
```

### 2. Create a virtual environment (recommended)

```bash
python -m venv venv
venv\Scripts\activate      # Windows
# source venv/bin/activate  # macOS / Linux
```

### 3. Install dependencies

```bash
pip install -r requirements.txt
```

### 4. Initialize the database

```bash
python -c "from database.db import init_db, seed_db; init_db(); seed_db()"
# Or simply:
python database/db.py
```

### 5. Run the app

```bash
python app.py
```

Open your browser at **http://127.0.0.1:5001**

---

## Routes

| Route | Method | Description |
|-------|--------|-------------|
| `/` | GET | Landing page |
| `/register` | GET, POST | User registration |
| `/login` | GET, POST | User login |
| `/logout` | GET, POST | Sign out |
| `/profile` | GET | Dashboard with stats, filters, and transactions |
| `/expenses/add` | GET, POST | Add a new expense |
| `/expenses/<id>/edit` | GET, POST | Edit an existing expense |
| `/expenses/<id>/delete` | POST | Delete an expense |
| `/terms` | GET | Terms and Conditions |
| `/privacy` | GET | Privacy Policy |

---

## Running Tests

There is no dedicated test directory — place test files at the repo root with `test_*.py` naming.

```bash
pytest
```

---

## Database Lifecycle

`init_db()` creates the `users`, `categories`, and `expenses` tables.  
`seed_db()` inserts example data idempotently (`INSERT OR IGNORE`).  
Both run automatically on app startup via `app.py`.

The database file `database/spendly.db` is gitignored and generated on first run.

---

## Contributing

This is a student project. Feel free to open issues or submit pull requests with improvements, bug fixes, or new features.

---

**Built with Flask + SQLite.**  
Track every rupee. Own your finances.