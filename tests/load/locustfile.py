
import os
import json
from locust import HttpUser, task, between

API_KEY = os.getenv("TOMATO_API_KEY")

class TomatoGatewayUser(HttpUser):
    wait_time = between(1, 2)

    @task
    def chat_completion(self):
        if not API_KEY:
            raise RuntimeError("TOMATO_API_KEY environment variable is missing")

        payload = {
            "model": "auto",
            "messages": [
                {
                    "role": "user",
                    "content": "Explain REST API design in three concise points."
                }
            ],
            "max_tokens": 80
        }

        with self.client.post(
            "/v1/chat/completions",
            json=payload,
            headers={"Authorization": f"Bearer {API_KEY}"},
            name="Tomato Chat Completion",
            catch_response=True
        ) as response:
            if response.status_code == 200:
                response.success()
            else:
                response.failure(
                    f"HTTP {response.status_code}: {response.text[:200]}"
                )
