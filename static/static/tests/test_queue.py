"""Run with python -m unittest discover -s tests -v."""
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch

from app import create_app

HEADERS = {"X-Queue-Buddy": "1"}
QUEUE = "/api/q/studio"
MANAGE = "/api/manage/staff"
ACCOUNT = dict(slug="studio", name="Studio Cuts", minutes=10, password="example-pass-123")


def post(client, path, **fields):
    return client.post(path, json=fields, headers=HEADERS)


def join(client):
    client.get(QUEUE)
    return post(client, QUEUE, action="join")


class QueueTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.directory = temp.name
        self.app = create_app(temp.name, "")
        self.app.testing = True
        self.staff = self.app.test_client()
        self.a = self.app.test_client()
        self.b = self.app.test_client()
        self.assertEqual(post(self.staff, "/api/create", **ACCOUNT).status_code, 200)

    def act(self, action, **extra):
        state = self.staff.get(MANAGE).json
        return post(self.staff, MANAGE, action=action, revision=state["revision"],
                    slug=state["slug"], **extra)

    def test_private_fifo_and_wait_estimate(self):
        self.assertEqual(join(self.a).json["ticket"]["number"], 1)
        self.assertEqual(join(self.a).json["waiting"], 1)
        second = join(self.b).json
        self.assertEqual((second["ahead"], second["wait"]), (1, 10))
        self.assertNotIn("line", second)
        self.assertNotIn("password", second)
        self.assertEqual(self.act("next").json["serving"], 1)
        second = self.b.get(QUEUE).json
        self.assertEqual((second["ahead"], second["wait"]), (0, 10))
        self.assertEqual(self.act("next").json["serving"], 2)
        self.assertEqual(self.a.get(QUEUE).json["ticket"]["state"], "done")
        self.assertEqual(self.act("next").status_code, 409)
        self.assertEqual(self.b.get(QUEUE).json["ticket"]["state"], "serving")
        self.assertIsNone(self.act("finish").json["serving"])

    def test_cookie_required_before_join(self):
        no_cookies = self.app.test_client(use_cookies=False)
        self.assertEqual(join(no_cookies).status_code, 403)
        self.assertEqual(self.staff.get(MANAGE).json["waiting"], 0)

    def test_leave_and_rejoin(self):
        join(self.a)
        self.b.get(QUEUE)
        self.assertEqual(post(self.b, QUEUE, action="leave", number=1).status_code, 409)
        self.assertEqual(post(self.a, QUEUE, action="leave", number=1).json["waiting"], 0)
        self.assertEqual(join(self.a).json["ticket"]["number"], 2)
        self.assertEqual(post(self.a, QUEUE, action="leave", number=1).status_code, 409)
        self.act("next")
        self.assertEqual(post(self.a, QUEUE, action="leave", number=2).status_code, 409)

    def test_pause_walkins_settings_and_removal(self):
        join(self.a)
        self.act("pause")
        self.assertEqual(join(self.b).status_code, 409)
        self.assertEqual(self.act("walkin").status_code, 409)
        self.assertEqual(self.act("next").json["serving"], 1)
        self.act("resume")
        self.act("walkin")
        self.act("settings", name="A & B", minutes=8)
        self.assertEqual(join(self.b).json["wait"], 16)
        self.assertEqual(self.act("remove", number=3).json["waiting"], 1)
        self.assertEqual(self.b.get(QUEUE).json["ticket"]["state"], "removed")

    def test_staff_access_and_validation(self):
        self.assertEqual(self.a.get(MANAGE).status_code, 401)
        self.assertEqual(self.a.get("/api/manage/demo").status_code, 401)
        self.assertEqual(self.a.post(QUEUE, json={"action": "join"}).status_code, 403)
        self.assertEqual(post(self.a, "/api/create", **ACCOUNT).status_code, 409)
        self.assertEqual(post(self.a, "/api/create", **{**ACCOUNT, "slug": "../q"}).status_code, 400)
        self.assertEqual(self.act("settings", name="Store", minutes=0).status_code, 400)
        post(self.staff, "/api/logout")
        self.assertEqual(self.staff.get(MANAGE).status_code, 401)
        self.assertEqual(post(self.staff, "/api/login", slug="studio", password="bad").status_code, 401)
        self.assertEqual(post(self.staff, "/api/login", **ACCOUNT).status_code, 200)

    def test_stale_staff_update_does_not_skip_ticket(self):
        join(self.a)
        join(self.b)
        request = dict(slug="studio", action="next", revision=2)
        self.assertEqual(post(self.staff, MANAGE, **request).json["serving"], 1)
        self.assertEqual(post(self.staff, MANAGE, **request).status_code, 409)
        self.assertEqual(self.staff.get(MANAGE).json["serving"], 1)

    def test_concurrent_joins(self):
        clients = [self.app.test_client() for _ in range(16)]
        with ThreadPoolExecutor(max_workers=8) as pool:
            numbers = [r.json["ticket"]["number"] for r in pool.map(join, clients)]
        self.assertEqual(sorted(numbers), list(range(1, 17)))
        self.assertEqual(self.staff.get(MANAGE).json["waiting"], 16)

    def test_restart_preserves_queue_and_browser_session(self):
        join(self.a)
        other = create_app(self.directory, "").test_client()
        other.set_cookie("session", self.a.get_cookie("session").value)
        self.assertEqual(other.get(QUEUE).json["ticket"]["number"], 1)
        self.assertEqual(join(other).json["waiting"], 1)

    def test_demo_is_temporary_and_separate(self):
        demo = post(self.staff, "/api/demo").json["slug"]
        self.assertNotEqual(demo, post(self.a, "/api/demo").json["slug"])
        self.assertEqual(self.staff.get("/api/manage/demo").json["waiting"], 2)
        self.assertEqual(self.staff.get(MANAGE).json["waiting"], 0)
        with patch("app.time.time", return_value=10_000_000_000):
            self.assertEqual(self.a.get("/api/q/" + demo).status_code, 404)

    def test_qr_and_public_origin(self):
        client = create_app(self.directory, "https://wait.example.org/").test_client()
        args = dict(base_url="https://wait.example.org", headers=HEADERS)
        client.post("/api/login", json=ACCOUNT, **args)
        self.assertEqual(client.get(MANAGE, **args).json["link"], "https://wait.example.org/q/studio")
        response = client.get("/qr/studio.png")
        self.assertEqual(response.mimetype, "image/png")
        self.assertTrue(response.data.startswith(b"\x89PNG"))
        self.assertEqual(client.get("/qr/missing.png").status_code, 404)


if __name__ == "__main__":
    unittest.main()
