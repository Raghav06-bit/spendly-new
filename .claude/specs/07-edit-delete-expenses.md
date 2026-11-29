# Spec: Add, Edit, and Delete Expenses

## Overview
Step 7 implements the complete expense CRUD operations for logged-in users. Users can add new expenses via a form, edit existing expenses inline from the profile page, and delete expenses with confirmation. This feature builds on the existing `/profile` page which already displays recent transactions with their database IDs, making it the natural place to expose edit/delete actions.

## Depends on
- Step 1: Database setup (`expenses` table with `id`, `user_id`, `amount`, `category`, `date`, `description`)
- Step 3: Login/session handling (`session["user_id"]` available)
- Step 4: Profile page UI (template exists with transaction table)
- Step 5: Backend connection (`get_recent_transactions` returns expense `id`)
- Step 6: Date filter on profile page (filter must also apply to edit/delete eligibility)

## Routes
- `GET /expenses/add` — display the add expense form — logged-in
- `POST /expenses/add` — create a new expense — logged-in
- `GET /expenses/<int:id>/edit` — display pre-filled edit form for an expense — logged-in (owner only)
- `POST /expenses/<int:id>/edit` — update an existing expense — logged-in (owner only)
- `POST /expenses/<int:id>/delete` — delete an expense — logged-in (owner only)

## Database changes
No database changes. The existing `expenses` table already has all required columns:
- `id` (PK)
- `user_id` (FK → users.id)
- `amount` (REAL)
- `category` (TEXT)
- `date` (TEXT, YYYY-MM-DD)
- `description` (TEXT, nullable)
- `created_at` (TEXT, default now)

## Templates
- **Create:** `templates/add_expense.html` — form for adding a new expense
- **Create:** `templates/edit_expense.html` — form for editing an existing expense (pre-filled)
- **Modify:** `templates/profile.html` — add "Edit" and "Delete" buttons/links to each transaction row in the Recent Transactions table
- **Modify:** `templates/base.html` — ensure flash messages render (already present)

## Files to change
- `app.py`
  - Implement `add_expense()` route (GET and POST)
  - Implement `edit_expense(id)` route (GET and POST)
  - Implement `delete_expense(id)` route (POST only)
  - Add ownership validation helper (verify expense belongs to current user)
  - Add form validation for amount (positive number), category (required), date (valid ISO), description (optional)
  - Flash success/error messages appropriately
  - Redirect to `/profile` (preserving any active date filter) after create/update/delete
- `database/queries.py`
  - Add `create_expense(user_id, amount, category, date, description)` — INSERT returning new id
  - Add `get_expense_by_id(expense_id, user_id)` — SELECT with ownership check
  - Add `update_expense(expense_id, user_id, amount, category, date, description)` — UPDATE with ownership check
  - Add `delete_expense(expense_id, user_id)` — DELETE with ownership check, return boolean success
- `templates/profile.html`
  - Add "Edit" link (→ `/expenses/<id>/edit`) and "Delete" button (POST form to `/expenses/<id>/delete`) to each transaction row
  - Delete button must use a form with `method="POST"` and CSRF-like protection (hidden field with session token or similar)
- `static/css/profile.css` (or inline in `profile.html` head block)
  - Style the new action buttons in the transaction table
- `static/css/style.css`
  - Add shared form styles for add/edit expense pages (or add to inline head blocks)

## Files to create
- `templates/add_expense.html`
- `templates/edit_expense.html`

## New dependencies
No new dependencies.

## Rules for implementation
- No SQLAlchemy or ORMs — raw `sqlite3` only via `get_db()`
- Parameterised queries only — never string-format values into SQL; use `?` placeholders
- Passwords hashed with werkzeug (no changes to auth in this step)
- Use CSS variables — never hardcode hex values
- All templates extend `base.html`
- No inline styles in templates (use `<style>` in `{% block head %}` or static CSS)
- Form validation in `app.py`:
  - Amount: required, positive float, max 2 decimal places
  - Category: required, must be one of: Food, Transport, Bills, Health, Entertainment, Shopping, Other
  - Date: required, valid ISO date (YYYY-MM-DD), not in future
  - Description: optional, max 200 characters
- On validation failure, re-render form with error message and preserve user input
- Ownership check: every query for a specific expense must include `AND user_id = ?` with the session user_id
- If expense not found or not owned by user: flash "Expense not found" and redirect to `/profile`
- After successful create/update/delete: flash success message and redirect to `/profile` (preserving `date_from`, `date_to`, `preset` query params)
- Category list should match the seeded categories in `database/db.py`
- Date input defaults to today on add form; pre-filled with existing value on edit form
- Delete action must be POST (not GET) with a confirmation step (can be browser `confirm()` or a separate confirmation page — browser confirm is acceptable for this scope)

## Definition of done
- [ ] Visiting `/expenses/add` while logged in shows a form with fields: Amount, Category (dropdown), Date (date picker), Description (textarea)
- [ ] Submitting valid data on `/expenses/add` creates the expense, shows success flash, and redirects to `/profile` (new expense appears in recent transactions)
- [ ] Submitting invalid data on `/expenses/add` re-shows form with error and preserves input
- [ ] Visiting `/expenses/<id>/edit` while logged in as the owner shows a pre-filled form with the expense's current data
- [ ] Visiting `/expenses/<id>/edit` while logged in as a different user (or not logged in) shows "Expense not found" and redirects to `/profile`
- [ ] Submitting valid data on `/expenses/<id>/edit` updates the expense, shows success flash, and redirects to `/profile` (updated values reflected)
- [ ] Submitting invalid data on `/expenses/<id>/edit` re-shows form with error and preserves input
- [ ] Clicking "Delete" on a transaction row in `/profile` shows a browser confirmation dialog; confirming sends POST to `/expenses/<id>/delete`
- [ ] Successful delete shows success flash and redirects to `/profile` (expense removed from list)
- [ ] Attempting to delete another user's expense shows "Expense not found" and redirects to `/profile`
- [ ] All forms include the category dropdown with exactly the 7 seeded categories
- [ ] Date picker defaults to today on add form; cannot select future dates (max=today)
- [ ] Amount input accepts decimal with step="0.01" and min="0.01"
- [ ] After any create/update/delete, the active date filter on `/profile` is preserved (redirect includes same query params)
- [ ] Flash messages appear on `/profile` after redirect (success for create/update/delete, error for validation/ownership)