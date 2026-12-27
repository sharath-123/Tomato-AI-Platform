import os
from locust import HttpUser, task, between

API_KEY = os.getenv("TOMATO_API_KEY")

class TomatoMockUser(HttpUser):
    wait_time = between(1, 2)

    def on_start(self):
        if not API_KEY:
            raise RuntimeError("TOMATO_API_KEY is not set")

        self.headers = {
            "Authorization": f"Bearer {API_KEY}",
            "Content-Type": "application/json",
        }

    @task
    def chat_completion(self):
        payload = {
            "model": "mock",
            "messages": [
                {
                    "role": "user",
                    "content": "Explain REST APIs in three points."
                }
            ],
            "max_tokens": 80
        }

        with self.client.post(
            "/v1/chat/completions",
            json=payload,
            headers=self.headers,
            catch_response=True,
            name="Mock Chat Completion"
        ) as response:
            if response.status_code != 200:
                response.failure(f"HTTP {response.status_code}: {response.text}")
            else:
                data = response.json()
                if data.get("tomato", {}).get("provider") != "mock":
                    response.failure("Unexpected provider")
                else:
                    response.success()