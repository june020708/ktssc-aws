import asyncio
import json
import unittest


class LambdaHealthTest(unittest.TestCase):
    def test_health(self):
        event = {
            "version": "2.0",
            "rawPath": "/health",
            "rawQueryString": "",
            "headers": {"host": "localhost"},
            "requestContext": {
                "http": {
                    "method": "GET",
                    "path": "/health",
                    "sourceIp": "127.0.0.1",
                }
            },
        }
        with asyncio.Runner():
            from app.main import handler

            response = handler(event, None)
        self.assertEqual(response["statusCode"], 200)
        self.assertEqual(json.loads(response["body"]), {"status": "ok"})


if __name__ == "__main__":
    unittest.main()
