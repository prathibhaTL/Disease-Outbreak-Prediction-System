import unittest

from app import create_app


class AuthFallbackTest(unittest.TestCase):
    def setUp(self):
        self.app = create_app()
        self.client = self.app.test_client()

    def test_register_and_login_with_local_db(self):
        payload = {
            'full_name': 'Test User',
            'email': 'test@example.com',
            'password': 'secret123',
            'state': 'Karnataka',
            'district': 'Bengaluru',
            'city': 'Bengaluru'
        }

        register_resp = self.client.post('/api/auth/register', json=payload)
        self.assertEqual(register_resp.status_code, 201)

        login_resp = self.client.post('/api/auth/login', json={
            'email': payload['email'],
            'password': payload['password']
        })

        self.assertEqual(login_resp.status_code, 200)
        body = login_resp.get_json()
        self.assertIn('token', body)
        self.assertEqual(body['user']['email'], payload['email'].lower())


if __name__ == '__main__':
    unittest.main()
