import unittest
from app import create_app, db

class BasicTests(unittest.TestCase):
    def setUp(self):
        # Test-Config nutzen (In-Memory DB)
        self.app = create_app()
        self.app.config['SQLALCHEMY_DATABASE_URI'] = "postgresql+psycopg://postgres:postgres@localhost:5432/reservations_v3"
        self.app.config['TESTING'] = True
        self.client = self.app.test_client()
        
        with self.app.app_context():
            db.create_all()

    def test_health_check(self):
        response = self.client.get('/api/v3/reservations/health')
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json['live'])

    def test_create_reservation_no_auth(self):
        # Sollte 401 failen ohne Token
        resp = self.client.post('/api/v3/reservations/reservations', json={})
        self.assertEqual(resp.status_code, 401)

if __name__ == "__main__":
    unittest.main()