import os
import sqlite3
import tempfile
import unittest

import app as app_module


class DashboardTaskTests(unittest.TestCase):
    def setUp(self):
        self.original_database = app_module.DATABASE
        self.temp_dir = tempfile.TemporaryDirectory()
        app_module.DATABASE = os.path.join(self.temp_dir.name, "test.db")
        app_module.app.config["TESTING"] = True
        app_module.initialize_database()

        db = sqlite3.connect(app_module.DATABASE)
        db.execute("""
            INSERT INTO users (username, name, password, role)
            VALUES ('jane_doe', 'Jane Doe', 'unused', 'member')
        """)
        self.member_id = db.execute(
            "SELECT id FROM users WHERE username = 'jane_doe'"
        ).fetchone()[0]
        self.admin_id = db.execute(
            "SELECT id FROM users WHERE role = 'admin'"
        ).fetchone()[0]
        db.execute("""
            INSERT INTO tasks (title, description, submitted_by)
            VALUES ('Laptop issue', 'Needs a repair', ?)
        """, (self.member_id,))
        self.task_id = db.execute(
            "SELECT id FROM tasks"
        ).fetchone()[0]
        db.commit()
        db.close()

        self.admin_client = app_module.app.test_client()
        with self.admin_client.session_transaction() as session:
            session["user_id"] = self.admin_id

        self.member_client = app_module.app.test_client()
        with self.member_client.session_transaction() as session:
            session["user_id"] = self.member_id

    def tearDown(self):
        app_module.DATABASE = self.original_database
        app_module.app.config["TESTING"] = False
        self.temp_dir.cleanup()

    def test_dashboard_shows_submitter_username(self):
        response = self.admin_client.get("/dashboard")

        self.assertEqual(response.status_code, 200)
        self.assertIn(b"@jane_doe", response.data)

    def test_admin_can_delete_task(self):
        response = self.admin_client.post(
            f"/delete-task/{self.task_id}"
        )

        self.assertEqual(response.status_code, 302)
        db = sqlite3.connect(app_module.DATABASE)
        count = db.execute("SELECT COUNT(*) FROM tasks").fetchone()[0]
        db.close()
        self.assertEqual(count, 0)

    def test_member_cannot_delete_task(self):
        response = self.member_client.post(
            f"/delete-task/{self.task_id}"
        )

        self.assertEqual(response.status_code, 403)
        db = sqlite3.connect(app_module.DATABASE)
        count = db.execute("SELECT COUNT(*) FROM tasks").fetchone()[0]
        db.close()
        self.assertEqual(count, 1)


if __name__ == "__main__":
    unittest.main()
