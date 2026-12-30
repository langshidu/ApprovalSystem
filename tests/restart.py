"""Run after the browser demo on an isolated Compose stack."""

import hashlib
import os
import subprocess
import sys
import time

import httpx

url = os.environ.get("TEST_URL", "http://127.0.0.1:18730")
stack = sys.argv[1]


def inspect():
    with httpx.Client(base_url=url, trust_env=False, timeout=10) as client:
        client.post(
            "/api/auth/login",
            json={
                "username": "staff",
                "password": os.getenv("DEMO_PASSWORD", "Study2026!"),
            },
        ).raise_for_status()
        rows = client.get("/api/applications").raise_for_status().json()["rows"]
        results = []
        for row in rows:
            obj = client.get(f"/api/applications/{row['id']}").raise_for_status().json()
            files = []
            for f in obj["attachments"]:
                data = (
                    client.get(f"/api/attachments/{f['id']}/download")
                    .raise_for_status()
                    .content
                )
                files.append(hashlib.sha256(data).hexdigest())
            results.append((obj["application_no"], obj["status"], obj["logs"], files))
        assert results and any(r[3] for r in results)
        return results, client.get("/api/notifications").raise_for_status().json()


before = inspect()
subprocess.run(["docker", "compose", "-p", stack, "restart", "approval"], check=True)
for _ in range(30):
    try:
        if httpx.get(url + "/api/departments", trust_env=False).is_success:
            break
    except httpx.HTTPError:
        pass
    time.sleep(1)
after = inspect()
assert before == after
for num, state, logs, files in after[0]:
    print(num, state, "logs:", len(logs), "attachments:", len(files))
print("Notifications:", after[1]["count"])
print(
    "RESTART PASS: same application IDs, states, audit logs, file digests and notifications"
)
