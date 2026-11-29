import pytest
import sqlite3
from app import app
from database.db import init_db, seed_db
import database.db as db_module
import os
import tempfile


@pytest.fixture
def app_fixture():
    """Create a Flask app configured for testing with isolated file-based database."""
    app.config.update({
        'TESTING': True,
        'SECRET_KEY': 'test-secret-key',
        'WTF_CSRF_ENABLED': False,
    })

    # Use a temporary file so the same DB persists across get_db() calls
    db_fd, db_path = tempfile.mkstemp(suffix='.db')

    import app as app_module
    import database.db as db_module
    import database.queries as queries_module

    original_db_get_db = db_module.get_db
    original_app_get_db = app_module.get_db
    original_queries_get_db = queries_module.get_db

    def test_get_db():
        conn = sqlite3.connect(db_path)
        conn.row_factory = sqlite3.Row
        conn.execute('PRAGMA foreign_keys = ON')
        return conn

    with app.app_context():
        db_module.get_db = test_get_db
        app_module.get_db = test_get_db
        queries_module.get_db = test_get_db
        init_db()
        seed_db()

    yield app

    os.close(db_fd)
    os.unlink(db_path)
    db_module.get_db = original_db_get_db
    app_module.get_db = original_app_get_db
    queries_module.get_db = original_queries_get_db


@pytest.fixture
def client(app_fixture):
    """Create a test client."""
    return app_fixture.test_client()


@pytest.fixture
def auth_client(client):
    """A test client that is already logged in as the demo user."""
    client.post('/login', data={
        'email': 'demo@spendly.com',
        'password': 'demo123'
    }, follow_redirects=True)
    return client


@pytest.fixture
def second_user_client(app_fixture):
    """A test client logged in as a second user."""
    test_client = app_fixture.test_client()
    test_client.post('/register', data={
        'name': 'Test User 2',
        'email': 'test2@example.com',
        'password': 'password123'
    }, follow_redirects=True)
    return test_client


from database.queries import CATEGORIES


class TestAddExpense:
    """Tests for adding expenses."""

    def test_get_add_expense_shows_form(self, auth_client):
        """GET /expenses/add shows form with all required fields."""
        response = auth_client.get('/expenses/add')
        assert response.status_code == 200
        assert b'Add expense' in response.data
        assert b'Amount' in response.data
        assert b'Category' in response.data
        assert b'Date' in response.data
        assert b'Description' in response.data

    def test_add_expense_form_has_correct_fields(self, auth_client):
        """Form has amount input with step=0.01, min=0.01, date with max=today, category dropdown with 7 options."""
        response = auth_client.get('/expenses/add')
        assert b'step="0.01"' in response.data
        assert b'min="0.01"' in response.data
        assert b'max="' in response.data  # date max attribute

        # Check all 7 categories are in dropdown
        for cat in CATEGORIES:
            assert cat.encode() in response.data

    def test_add_expense_date_defaults_to_today(self, auth_client):
        """Date picker defaults to today on add form."""
        from datetime import date
        today = date.today().isoformat()
        response = auth_client.get('/expenses/add')
        assert today.encode() in response.data

    def test_post_valid_data_creates_expense(self, auth_client):
        """POST /expenses/add with valid data creates expense, flashes success, redirects to /profile."""
        response = auth_client.post('/expenses/add', data={
            'amount': '25.50',
            'category': 'Food',
            'date': '2024-01-15',
            'description': 'Lunch'
        }, follow_redirects=True)

        assert response.status_code == 200
        assert b'Expense added successfully' in response.data

        # Verify expense was created in database
        conn = db_module.get_db()
        try:
            expense = conn.execute(
                "SELECT * FROM expenses WHERE user_id = 1 AND description = 'Lunch' AND amount = 25.50"
            ).fetchone()
            assert expense is not None
            assert expense['category'] == 'Food'
            assert expense['date'] == '2024-01-15'
        finally:
            conn.close()

    def test_post_valid_data_redirects_to_profile_with_new_expense(self, auth_client):
        """After adding expense, redirect to profile shows new expense in recent transactions."""
        auth_client.post('/expenses/add', data={
            'amount': '42.00',
            'category': 'Transport',
            'date': '2024-01-20',
            'description': 'Taxi fare'
        }, follow_redirects=True)

        response = auth_client.get('/profile')
        assert b'Taxi fare' in response.data
        assert b'42.00' in response.data

    @pytest.mark.parametrize('amount,error_msg', [
        ('', b'Amount is required'),
        ('-10', b'Amount must be greater than zero'),
        ('0', b'Amount must be greater than zero'),
        ('abc', b'Amount must be a valid number'),
        ('10.123', b'Amount can have at most 2 decimal places'),
    ])
    def test_post_invalid_amount_shows_error(self, auth_client, amount, error_msg):
        """POST /expenses/add with invalid amount re-shows form with error."""
        response = auth_client.post('/expenses/add', data={
            'amount': amount,
            'category': 'Food',
            'date': '2024-01-15',
            'description': 'Test'
        })

        assert response.status_code == 200
        assert error_msg in response.data
        assert b'Add expense' in response.data  # Form re-rendered

    def test_post_invalid_category_shows_error(self, auth_client):
        """POST /expenses/add with invalid category shows error."""
        response = auth_client.post('/expenses/add', data={
            'amount': '10.00',
            'category': 'InvalidCategory',
            'date': '2024-01-15',
            'description': 'Test'
        })

        assert response.status_code == 200
        assert b'Invalid category selected' in response.data

    @pytest.mark.parametrize('date_str,error_msg', [
        ('', b'Date is required'),
        ('2099-12-31', b'Date cannot be in the future'),
        ('invalid', b'Invalid date format'),
    ])
    def test_post_invalid_date_shows_error(self, auth_client, date_str, error_msg):
        """POST /expenses/add with invalid date shows error."""
        response = auth_client.post('/expenses/add', data={
            'amount': '10.00',
            'category': 'Food',
            'date': date_str,
            'description': 'Test'
        })

        assert response.status_code == 200
        assert error_msg in response.data

    def test_post_long_description_shows_error(self, auth_client):
        """POST /expenses/add with description > 200 chars shows error."""
        long_desc = 'x' * 201
        response = auth_client.post('/expenses/add', data={
            'amount': '10.00',
            'category': 'Food',
            'date': '2024-01-15',
            'description': long_desc
        })

        assert response.status_code == 200
        assert b'Description must be 200 characters or less' in response.data

    def test_post_preserves_input_on_validation_error(self, auth_client):
        """Form preserves user input on validation error."""
        response = auth_client.post('/expenses/add', data={
            'amount': 'invalid',
            'category': 'Food',
            'date': '2024-01-15',
            'description': 'My description'
        })

        assert response.status_code == 200
        assert b'My description' in response.data
        assert b'Food' in response.data
        assert b'2024-01-15' in response.data

    def test_unauthenticated_get_redirects_to_login(self, client):
        """Unauthenticated GET /expenses/add redirects to login."""
        response = client.get('/expenses/add', follow_redirects=True)
        assert response.status_code == 200
        assert b'Please sign in' in response.data

    def test_unauthenticated_post_redirects_to_login(self, client):
        """Unauthenticated POST /expenses/add redirects to login."""
        response = client.post('/expenses/add', data={
            'amount': '10.00',
            'category': 'Food',
            'date': '2024-01-15',
            'description': 'Test'
        }, follow_redirects=True)
        assert response.status_code == 200
        assert b'Please sign in' in response.data


class TestEditExpense:
    """Tests for editing expenses."""

    def test_get_edit_expense_shows_prefilled_form_for_owner(self, auth_client):
        """GET /expenses/<id>/edit shows pre-filled form for owner."""
        # Add an expense first
        auth_client.post('/expenses/add', data={
            'amount': '30.00',
            'category': 'Transport',
            'date': '2024-01-20',
            'description': 'Bus fare'
        }, follow_redirects=True)

        # Get the expense ID
        conn = db_module.get_db()
        try:
            expense = conn.execute(
                "SELECT id FROM expenses WHERE user_id = 1 AND description = 'Bus fare' ORDER BY id DESC LIMIT 1"
            ).fetchone()
            expense_id = expense['id']
        finally:
            conn.close()

        # Access edit page
        response = auth_client.get(f'/expenses/{expense_id}/edit')
        assert response.status_code == 200
        assert b'Edit expense' in response.data
        # Check form is pre-filled
        assert b'30.00' in response.data
        assert b'Transport' in response.data
        assert b'2024-01-20' in response.data
        assert b'Bus fare' in response.data

    def test_get_edit_expense_non_owner_shows_not_found(self, auth_client, second_user_client):
        """GET /expenses/<id>/edit for non-owner shows 'Expense not found' and redirects."""
        # Second user adds an expense
        second_user_client.post('/expenses/add', data={
            'amount': '50.00',
            'category': 'Food',
            'date': '2024-01-10',
            'description': 'User 2 expense'
        }, follow_redirects=True)

        # Get the expense ID
        conn = db_module.get_db()
        try:
            expense = conn.execute(
                "SELECT id FROM expenses WHERE description = 'User 2 expense' ORDER BY id DESC LIMIT 1"
            ).fetchone()
            expense_id = expense['id']
        finally:
            conn.close()

        # First user tries to edit it
        response = auth_client.get(f'/expenses/{expense_id}/edit', follow_redirects=True)
        assert response.status_code == 200
        assert b'Expense not found' in response.data

    def test_get_edit_expense_unauthenticated_redirects(self, client):
        """Unauthenticated GET /expenses/<id>/edit redirects to login."""
        response = client.get('/expenses/1/edit', follow_redirects=True)
        assert response.status_code == 200
        assert b'Please sign in' in response.data

    def test_post_valid_data_updates_expense(self, auth_client):
        """POST /expenses/<id>/edit with valid data updates expense, flashes success, redirects."""
        # Add an expense first
        auth_client.post('/expenses/add', data={
            'amount': '30.00',
            'category': 'Transport',
            'date': '2024-01-20',
            'description': 'Bus fare'
        }, follow_redirects=True)

        conn = db_module.get_db()
        try:
            expense = conn.execute(
                "SELECT id FROM expenses WHERE user_id = 1 AND description = 'Bus fare' ORDER BY id DESC LIMIT 1"
            ).fetchone()
            expense_id = expense['id']
        finally:
            conn.close()

        # Update the expense
        response = auth_client.post(f'/expenses/{expense_id}/edit', data={
            'amount': '99.99',
            'category': 'Food',
            'date': '2024-01-25',
            'description': 'Updated grocery'
        }, follow_redirects=True)

        assert response.status_code == 200
        assert b'Expense updated successfully' in response.data

        # Verify database was updated
        conn = db_module.get_db()
        try:
            expense = conn.execute(
                "SELECT * FROM expenses WHERE id = ?", (expense_id,)
            ).fetchone()
            assert expense['amount'] == 99.99
            assert expense['category'] == 'Food'
            assert expense['date'] == '2024-01-25'
            assert expense['description'] == 'Updated grocery'
        finally:
            conn.close()

    def test_post_valid_data_redirects_to_profile_with_updated_values(self, auth_client):
        """After editing, redirect to profile shows updated values."""
        auth_client.post('/expenses/add', data={
            'amount': '30.00',
            'category': 'Transport',
            'date': '2024-01-20',
            'description': 'Bus fare'
        }, follow_redirects=True)

        conn = db_module.get_db()
        try:
            expense = conn.execute(
                "SELECT id FROM expenses WHERE user_id = 1 AND description = 'Bus fare' ORDER BY id DESC LIMIT 1"
            ).fetchone()
            expense_id = expense['id']
        finally:
            conn.close()

        auth_client.post(f'/expenses/{expense_id}/edit', data={
            'amount': '99.99',
            'category': 'Food',
            'date': '2024-01-25',
            'description': 'Updated grocery'
        }, follow_redirects=True)

        response = auth_client.get('/profile')
        assert b'Updated grocery' in response.data
        assert b'99.99' in response.data

    @pytest.mark.parametrize('amount,error_msg', [
        ('', b'Amount is required'),
        ('-10', b'Amount must be greater than zero'),
        ('0', b'Amount must be greater than zero'),
        ('abc', b'Amount must be a valid number'),
        ('10.123', b'Amount can have at most 2 decimal places'),
    ])
    def test_post_invalid_amount_shows_error(self, auth_client, amount, error_msg):
        """POST /expenses/<id>/edit with invalid amount re-shows form with error."""
        # Add an expense first
        auth_client.post('/expenses/add', data={
            'amount': '30.00',
            'category': 'Transport',
            'date': '2024-01-20',
            'description': 'Bus fare'
        }, follow_redirects=True)

        conn = db_module.get_db()
        try:
            expense = conn.execute(
                "SELECT id FROM expenses WHERE user_id = 1 AND description = 'Bus fare' ORDER BY id DESC LIMIT 1"
            ).fetchone()
            expense_id = expense['id']
        finally:
            conn.close()

        response = auth_client.post(f'/expenses/{expense_id}/edit', data={
            'amount': amount,
            'category': 'Food',
            'date': '2024-01-15',
            'description': 'Test'
        })

        assert response.status_code == 200
        assert error_msg in response.data
        assert b'Edit expense' in response.data

    def test_post_invalid_category_shows_error(self, auth_client):
        """POST /expenses/<id>/edit with invalid category shows error."""
        auth_client.post('/expenses/add', data={
            'amount': '30.00',
            'category': 'Transport',
            'date': '2024-01-20',
            'description': 'Bus fare'
        }, follow_redirects=True)

        conn = db_module.get_db()
        try:
            expense = conn.execute(
                "SELECT id FROM expenses WHERE user_id = 1 AND description = 'Bus fare' ORDER BY id DESC LIMIT 1"
            ).fetchone()
            expense_id = expense['id']
        finally:
            conn.close()

        response = auth_client.post(f'/expenses/{expense_id}/edit', data={
            'amount': '10.00',
            'category': 'InvalidCategory',
            'date': '2024-01-15',
            'description': 'Test'
        })

        assert response.status_code == 200
        assert b'Invalid category selected' in response.data

    def test_post_future_date_shows_error(self, auth_client):
        """POST /expenses/<id>/edit with future date shows error."""
        auth_client.post('/expenses/add', data={
            'amount': '30.00',
            'category': 'Transport',
            'date': '2024-01-20',
            'description': 'Bus fare'
        }, follow_redirects=True)

        conn = db_module.get_db()
        try:
            expense = conn.execute(
                "SELECT id FROM expenses WHERE user_id = 1 AND description = 'Bus fare' ORDER BY id DESC LIMIT 1"
            ).fetchone()
            expense_id = expense['id']
        finally:
            conn.close()

        response = auth_client.post(f'/expenses/{expense_id}/edit', data={
            'amount': '10.00',
            'category': 'Food',
            'date': '2099-12-31',
            'description': 'Test'
        })

        assert response.status_code == 200
        assert b'Date cannot be in the future' in response.data

    def test_post_long_description_shows_error(self, auth_client):
        """POST /expenses/<id>/edit with description > 200 chars shows error."""
        auth_client.post('/expenses/add', data={
            'amount': '30.00',
            'category': 'Transport',
            'date': '2024-01-20',
            'description': 'Bus fare'
        }, follow_redirects=True)

        conn = db_module.get_db()
        try:
            expense = conn.execute(
                "SELECT id FROM expenses WHERE user_id = 1 AND description = 'Bus fare' ORDER BY id DESC LIMIT 1"
            ).fetchone()
            expense_id = expense['id']
        finally:
            conn.close()

        long_desc = 'x' * 201
        response = auth_client.post(f'/expenses/{expense_id}/edit', data={
            'amount': '10.00',
            'category': 'Food',
            'date': '2024-01-15',
            'description': long_desc
        })

        assert response.status_code == 200
        assert b'Description must be 200 characters or less' in response.data

    def test_post_preserves_input_on_validation_error(self, auth_client):
        """Edit form preserves user input on validation error."""
        auth_client.post('/expenses/add', data={
            'amount': '30.00',
            'category': 'Transport',
            'date': '2024-01-20',
            'description': 'Bus fare'
        }, follow_redirects=True)

        conn = db_module.get_db()
        try:
            expense = conn.execute(
                "SELECT id FROM expenses WHERE user_id = 1 AND description = 'Bus fare' ORDER BY id DESC LIMIT 1"
            ).fetchone()
            expense_id = expense['id']
        finally:
            conn.close()

        response = auth_client.post(f'/expenses/{expense_id}/edit', data={
            'amount': 'invalid',
            'category': 'Food',
            'date': '2024-01-25',
            'description': 'New description'
        })

        assert response.status_code == 200
        assert b'New description' in response.data
        assert b'Food' in response.data
        assert b'2024-01-25' in response.data

    def test_edit_form_has_correct_fields(self, auth_client):
        """Edit form has amount input with step=0.01, min=0.01, date with max=today, category dropdown with 7 options."""
        auth_client.post('/expenses/add', data={
            'amount': '30.00',
            'category': 'Transport',
            'date': '2024-01-20',
            'description': 'Bus fare'
        }, follow_redirects=True)

        conn = db_module.get_db()
        try:
            expense = conn.execute(
                "SELECT id FROM expenses WHERE user_id = 1 AND description = 'Bus fare' ORDER BY id DESC LIMIT 1"
            ).fetchone()
            expense_id = expense['id']
        finally:
            conn.close()

        response = auth_client.get(f'/expenses/{expense_id}/edit')
        assert b'step="0.01"' in response.data
        assert b'min="0.01"' in response.data
        assert b'max="' in response.data

        for cat in CATEGORIES:
            assert cat.encode() in response.data


class TestDeleteExpense:
    """Tests for deleting expenses."""

    def test_post_delete_removes_expense_for_owner(self, auth_client):
        """POST /expenses/<id>/delete with confirmation removes expense for owner."""
        # Add an expense with unique description
        import uuid
        unique_desc = f'To delete test {uuid.uuid4().hex[:8]}'
        auth_client.post('/expenses/add', data={
            'amount': '15.00',
            'category': 'Shopping',
            'date': '2024-01-25',
            'description': unique_desc
        }, follow_redirects=True)

        # Get the expense ID
        conn = db_module.get_db()
        try:
            expense = conn.execute(
                "SELECT id FROM expenses WHERE user_id = 1 AND description = ? ORDER BY id DESC LIMIT 1",
                (unique_desc,)
            ).fetchone()
            expense_id = expense['id']
        finally:
            conn.close()

        # Verify it appears in profile
        response = auth_client.get('/profile')
        assert unique_desc.encode() in response.data

        # Delete the expense
        response = auth_client.post(f'/expenses/{expense_id}/delete', follow_redirects=True)

        assert response.status_code == 200
        assert b'Expense deleted successfully' in response.data

        # Verify it's gone from profile
        response = auth_client.get('/profile')
        assert unique_desc.encode() not in response.data

        # Verify it's gone from database
        conn = db_module.get_db()
        try:
            expense = conn.execute("SELECT * FROM expenses WHERE id = ?", (expense_id,)).fetchone()
            assert expense is None
        finally:
            conn.close()

    def test_post_delete_non_owner_shows_not_found(self, auth_client, second_user_client):
        """POST /expenses/<id>/delete for non-owner shows 'Expense not found'."""
        # Second user adds an expense
        second_user_client.post('/expenses/add', data={
            'amount': '25.00',
            'category': 'Food',
            'date': '2024-01-10',
            'description': 'User 2 expense for delete test'
        }, follow_redirects=True)

        conn = db_module.get_db()
        try:
            expense = conn.execute(
                "SELECT id FROM expenses WHERE description = 'User 2 expense for delete test' ORDER BY id DESC LIMIT 1"
            ).fetchone()
            expense_id = expense['id']
        finally:
            conn.close()

        # First user tries to delete it
        response = auth_client.post(f'/expenses/{expense_id}/delete', follow_redirects=True)

        assert response.status_code == 200
        assert b'Expense not found' in response.data

        # Verify expense still exists in database
        conn = db_module.get_db()
        try:
            expense = conn.execute("SELECT * FROM expenses WHERE id = ?", (expense_id,)).fetchone()
            assert expense is not None
            assert expense['description'] == 'User 2 expense for delete test'
        finally:
            conn.close()

    def test_post_delete_unauthenticated_redirects(self, client):
        """Unauthenticated POST /expenses/<id>/delete redirects to login."""
        response = client.post('/expenses/1/delete', follow_redirects=True)
        assert response.status_code == 200
        assert b'Please sign in' in response.data

    def test_delete_button_uses_post_form_with_confirmation(self, auth_client):
        """Delete button on profile page uses POST form with confirmation."""
        response = auth_client.get('/profile')
        assert response.status_code == 200
        # Check for delete form with POST method and onsubmit confirm
        assert b'method="POST"' in response.data
        assert b'delete' in response.data.lower()
        assert b'confirm' in response.data.lower() or b'onsubmit' in response.data.lower()


class TestProfilePage:
    """Tests for profile page integration with edit/delete."""

    def test_profile_shows_edit_and_delete_buttons(self, auth_client):
        """Profile page shows Edit and Delete actions for each transaction."""
        response = auth_client.get('/profile')
        assert response.status_code == 200
        assert b'Edit' in response.data
        assert b'Delete' in response.data

    def test_edit_link_includes_filter_params(self, auth_client):
        """Edit links on profile preserve date_from, date_to, preset query params."""
        response = auth_client.get('/profile?date_from=2024-01-01&date_to=2024-01-31&preset=this_month')
        assert response.status_code == 200
        # Check that edit links contain the filter params
        assert b'date_from=2024-01-01' in response.data
        assert b'date_to=2024-01-31' in response.data
        assert b'preset=this_month' in response.data

    def test_delete_form_includes_filter_params(self, auth_client):
        """Delete forms on profile preserve date_from, date_to, preset query params."""
        response = auth_client.get('/profile?date_from=2024-01-01&date_to=2024-01-31&preset=this_month')
        assert response.status_code == 200
        # Check that delete form actions contain the filter params
        assert b'date_from=2024-01-01' in response.data
        assert b'date_to=2024-01-31' in response.data
        assert b'preset=this_month' in response.data


class TestRedirectPreservesFilterParams:
    """Tests that redirects after create/update/delete preserve filter query params."""

    def test_add_redirect_preserves_filter_params(self, auth_client):
        """POST /expenses/add redirects to profile with same filter params."""
        response = auth_client.post(
            '/expenses/add?date_from=2024-01-01&date_to=2024-01-31&preset=this_month',
            data={
                'amount': '20.00',
                'category': 'Food',
                'date': '2024-01-15',
                'description': 'Filtered'
            },
            follow_redirects=False  # Don't follow to check redirect location
        )

        assert response.status_code == 302
        location = response.headers.get('Location', '')
        assert 'date_from=2024-01-01' in location
        assert 'date_to=2024-01-31' in location
        assert 'preset=this_month' in location

    def test_edit_redirect_preserves_filter_params(self, auth_client):
        """POST /expenses/<id>/edit redirects to profile with same filter params."""
        # Add an expense first
        auth_client.post('/expenses/add', data={
            'amount': '30.00',
            'category': 'Transport',
            'date': '2024-01-20',
            'description': 'Bus fare'
        }, follow_redirects=True)

        conn = db_module.get_db()
        try:
            expense = conn.execute(
                "SELECT id FROM expenses WHERE user_id = 1 AND description = 'Bus fare' ORDER BY id DESC LIMIT 1"
            ).fetchone()
            expense_id = expense['id']
        finally:
            conn.close()

        response = auth_client.post(
            f'/expenses/{expense_id}/edit?date_from=2024-01-01&date_to=2024-01-31&preset=this_month',
            data={
                'amount': '99.99',
                'category': 'Food',
                'date': '2024-01-25',
                'description': 'Updated grocery'
            },
            follow_redirects=False
        )

        assert response.status_code == 302
        location = response.headers.get('Location', '')
        assert 'date_from=2024-01-01' in location
        assert 'date_to=2024-01-31' in location
        assert 'preset=this_month' in location

    def test_delete_redirect_preserves_filter_params(self, auth_client):
        """POST /expenses/<id>/delete redirects to profile with same filter params."""
        import uuid
        unique_desc = f'To delete test {uuid.uuid4().hex[:8]}'
        auth_client.post('/expenses/add', data={
            'amount': '15.00',
            'category': 'Shopping',
            'date': '2024-01-25',
            'description': unique_desc
        }, follow_redirects=True)

        conn = db_module.get_db()
        try:
            expense = conn.execute(
                "SELECT id FROM expenses WHERE user_id = 1 AND description = ? ORDER BY id DESC LIMIT 1",
                (unique_desc,)
            ).fetchone()
            expense_id = expense['id']
        finally:
            conn.close()

        response = auth_client.post(
            f'/expenses/{expense_id}/delete?date_from=2024-01-01&date_to=2024-01-31&preset=this_month',
            follow_redirects=False
        )

        assert response.status_code == 302
        location = response.headers.get('Location', '')
        assert 'date_from=2024-01-01' in location
        assert 'date_to=2024-01-31' in location
        assert 'preset=this_month' in location


class TestFlashMessages:
    """Tests that flash messages appear after redirects."""

    def test_add_success_flash_appears_on_profile(self, auth_client):
        """Success flash appears on profile after adding expense."""
        response = auth_client.post('/expenses/add', data={
            'amount': '25.50',
            'category': 'Food',
            'date': '2024-01-15',
            'description': 'Lunch'
        }, follow_redirects=True)
        assert b'Expense added successfully' in response.data

    def test_edit_success_flash_appears_on_profile(self, auth_client):
        """Success flash appears on profile after editing expense."""
        auth_client.post('/expenses/add', data={
            'amount': '30.00',
            'category': 'Transport',
            'date': '2024-01-20',
            'description': 'Bus fare'
        }, follow_redirects=True)

        conn = db_module.get_db()
        try:
            expense = conn.execute(
                "SELECT id FROM expenses WHERE user_id = 1 AND description = 'Bus fare' ORDER BY id DESC LIMIT 1"
            ).fetchone()
            expense_id = expense['id']
        finally:
            conn.close()

        response = auth_client.post(f'/expenses/{expense_id}/edit', data={
            'amount': '99.99',
            'category': 'Food',
            'date': '2024-01-25',
            'description': 'Updated grocery'
        }, follow_redirects=True)
        assert b'Expense updated successfully' in response.data

    def test_delete_success_flash_appears_on_profile(self, auth_client):
        """Success flash appears on profile after deleting expense."""
        import uuid
        unique_desc = f'To delete test {uuid.uuid4().hex[:8]}'
        auth_client.post('/expenses/add', data={
            'amount': '15.00',
            'category': 'Shopping',
            'date': '2024-01-25',
            'description': unique_desc
        }, follow_redirects=True)

        conn = db_module.get_db()
        try:
            expense = conn.execute(
                "SELECT id FROM expenses WHERE user_id = 1 AND description = ? ORDER BY id DESC LIMIT 1",
                (unique_desc,)
            ).fetchone()
            expense_id = expense['id']
        finally:
            conn.close()

        response = auth_client.post(f'/expenses/{expense_id}/delete', follow_redirects=True)
        assert b'Expense deleted successfully' in response.data

    def test_validation_error_flash_on_add_form(self, auth_client):
        """Validation error flash appears on add form."""
        response = auth_client.post('/expenses/add', data={
            'amount': '-10',
            'category': 'Food',
            'date': '2024-01-15',
            'description': 'Test'
        })

        assert b'Amount must be greater than zero' in response.data

    def test_validation_error_flash_on_edit_form(self, auth_client):
        """Validation error flash appears on edit form."""
        auth_client.post('/expenses/add', data={
            'amount': '30.00',
            'category': 'Transport',
            'date': '2024-01-20',
            'description': 'Bus fare'
        }, follow_redirects=True)

        conn = db_module.get_db()
        try:
            expense = conn.execute(
                "SELECT id FROM expenses WHERE user_id = 1 AND description = 'Bus fare' ORDER BY id DESC LIMIT 1"
            ).fetchone()
            expense_id = expense['id']
        finally:
            conn.close()

        response = auth_client.post(f'/expenses/{expense_id}/edit', data={
            'amount': '-10',
            'category': 'Food',
            'date': '2024-01-15',
            'description': 'Test'
        })

        assert b'Amount must be greater than zero' in response.data

    def test_ownership_error_flash_on_edit(self, auth_client, second_user_client):
        """Ownership error flash appears when editing another user's expense."""
        second_user_client.post('/expenses/add', data={
            'amount': '50.00',
            'category': 'Food',
            'date': '2024-01-10',
            'description': 'User 2 expense'
        }, follow_redirects=True)

        conn = db_module.get_db()
        try:
            expense = conn.execute(
                "SELECT id FROM expenses WHERE description = 'User 2 expense' ORDER BY id DESC LIMIT 1"
            ).fetchone()
            expense_id = expense['id']
        finally:
            conn.close()

        response = auth_client.get(f'/expenses/{expense_id}/edit', follow_redirects=True)
        assert b'Expense not found' in response.data

    def test_ownership_error_flash_on_delete(self, auth_client, second_user_client):
        """Ownership error flash appears when deleting another user's expense."""
        second_user_client.post('/expenses/add', data={
            'amount': '25.00',
            'category': 'Food',
            'date': '2024-01-10',
            'description': 'User 2 expense for delete test'
        }, follow_redirects=True)

        conn = db_module.get_db()
        try:
            expense = conn.execute(
                "SELECT id FROM expenses WHERE description = 'User 2 expense for delete test' ORDER BY id DESC LIMIT 1"
            ).fetchone()
            expense_id = expense['id']
        finally:
            conn.close()

        response = auth_client.post(f'/expenses/{expense_id}/delete', follow_redirects=True)
        assert b'Expense not found' in response.data


class TestCategoryDropdown:
    """Tests for category dropdown having exactly 7 seeded categories."""

    def test_add_form_has_exactly_7_categories(self, auth_client):
        """Add expense form category dropdown has exactly 7 seeded categories."""
        response = auth_client.get('/expenses/add')
        for cat in CATEGORIES:
            assert cat.encode() in response.data
        assert len(CATEGORIES) == 7

    def test_edit_form_has_exactly_7_categories(self, auth_client):
        """Edit expense form category dropdown has exactly 7 seeded categories."""
        auth_client.post('/expenses/add', data={
            'amount': '30.00',
            'category': 'Transport',
            'date': '2024-01-20',
            'description': 'Bus fare'
        }, follow_redirects=True)

        conn = db_module.get_db()
        try:
            expense = conn.execute(
                "SELECT id FROM expenses WHERE user_id = 1 AND description = 'Bus fare' ORDER BY id DESC LIMIT 1"
            ).fetchone()
            expense_id = expense['id']
        finally:
            conn.close()

        response = auth_client.get(f'/expenses/{expense_id}/edit')
        for cat in CATEGORIES:
            assert cat.encode() in response.data


class TestDatePicker:
    """Tests for date picker behavior."""

    def test_add_form_date_defaults_to_today(self, auth_client):
        """Add form date picker defaults to today."""
        from datetime import date
        today = date.today().isoformat()
        response = auth_client.get('/expenses/add')
        assert today.encode() in response.data

    def test_add_form_date_max_is_today(self, auth_client):
        """Add form date picker cannot select future dates (max=today)."""
        from datetime import date
        today = date.today().isoformat()
        response = auth_client.get('/expenses/add')
        assert f'max="{today}"'.encode() in response.data

    def test_edit_form_date_max_is_today(self, auth_client):
        """Edit form date picker cannot select future dates (max=today)."""
        from datetime import date
        today = date.today().isoformat()

        auth_client.post('/expenses/add', data={
            'amount': '30.00',
            'category': 'Transport',
            'date': '2024-01-20',
            'description': 'Bus fare'
        }, follow_redirects=True)

        conn = db_module.get_db()
        try:
            expense = conn.execute(
                "SELECT id FROM expenses WHERE user_id = 1 AND description = 'Bus fare' ORDER BY id DESC LIMIT 1"
            ).fetchone()
            expense_id = expense['id']
        finally:
            conn.close()

        response = auth_client.get(f'/expenses/{expense_id}/edit')
        assert f'max="{today}"'.encode() in response.data

    def test_edit_form_date_prefilled_with_existing_value(self, auth_client):
        """Edit form date picker is pre-filled with existing expense date."""
        auth_client.post('/expenses/add', data={
            'amount': '30.00',
            'category': 'Transport',
            'date': '2024-01-20',
            'description': 'Bus fare'
        }, follow_redirects=True)

        conn = db_module.get_db()
        try:
            expense = conn.execute(
                "SELECT id FROM expenses WHERE user_id = 1 AND description = 'Bus fare' ORDER BY id DESC LIMIT 1"
            ).fetchone()
            expense_id = expense['id']
        finally:
            conn.close()

        response = auth_client.get(f'/expenses/{expense_id}/edit')
        assert b'2024-01-20' in response.data


class TestAmountInput:
    """Tests for amount input attributes."""

    def test_add_form_amount_has_step_and_min(self, auth_client):
        """Add form amount input has step=0.01 and min=0.01."""
        response = auth_client.get('/expenses/add')
        assert b'step="0.01"' in response.data
        assert b'min="0.01"' in response.data

    def test_edit_form_amount_has_step_and_min(self, auth_client):
        """Edit form amount input has step=0.01 and min=0.01."""
        auth_client.post('/expenses/add', data={
            'amount': '30.00',
            'category': 'Transport',
            'date': '2024-01-20',
            'description': 'Bus fare'
        }, follow_redirects=True)

        conn = db_module.get_db()
        try:
            expense = conn.execute(
                "SELECT id FROM expenses WHERE user_id = 1 AND description = 'Bus fare' ORDER BY id DESC LIMIT 1"
            ).fetchone()
            expense_id = expense['id']
        finally:
            conn.close()

        response = auth_client.get(f'/expenses/{expense_id}/edit')
        assert b'step="0.01"' in response.data
        assert b'min="0.01"' in response.data


class TestUnauthenticatedAccess:
    """Tests that unauthenticated access to all expense routes redirects to login."""

    def test_get_add_redirects(self, client):
        response = client.get('/expenses/add', follow_redirects=True)
        assert b'Please sign in' in response.data

    def test_post_add_redirects(self, client):
        response = client.post('/expenses/add', data={
            'amount': '10.00',
            'category': 'Food',
            'date': '2024-01-15',
            'description': 'Test'
        }, follow_redirects=True)
        assert b'Please sign in' in response.data

    def test_get_edit_redirects(self, client):
        response = client.get('/expenses/1/edit', follow_redirects=True)
        assert b'Please sign in' in response.data

    def test_post_edit_redirects(self, client):
        response = client.post('/expenses/1/edit', data={
            'amount': '10.00',
            'category': 'Food',
            'date': '2024-01-15',
            'description': 'Test'
        }, follow_redirects=True)
        assert b'Please sign in' in response.data

    def test_post_delete_redirects(self, client):
        response = client.post('/expenses/1/delete', follow_redirects=True)
        assert b'Please sign in' in response.data


if __name__ == '__main__':
    pytest.main([__file__, '-v'])