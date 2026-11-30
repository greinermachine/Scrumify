import datetime
from unittest import mock
from uuid import uuid4

from django.contrib.auth.models import User
from django.test import TestCase
from rest_framework.authtoken.models import Token
from rest_framework.test import APITestCase
from django.urls import reverse

from .models import Chore, Freeze, Reminder


class ChoreTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="alice", password="alice-password")

    def test_save_and_get_chore(self):
        chore = Chore(
            description="Take out the trash",
            due_date=datetime.date(2026, 10, 20),
            status="todo",
            points=3,
            owner=self.user,
        )
        chore.save()

        saved = Chore.objects.get(id=chore.id)
        self.assertEqual(saved.description, "Take out the trash")
        self.assertEqual(saved.due_date, datetime.date(2026, 10, 20))
        self.assertEqual(saved.status, "todo")
        self.assertEqual(saved.points, 3)
        self.assertEqual(saved.owner, self.user)

    def test_default_status_and_points(self):
        chore = Chore.objects.create(
            description="Wash dishes",
            due_date=datetime.date(2026, 10, 21),
            owner=self.user,
        )
        saved = Chore.objects.get(id=chore.id)
        self.assertEqual(saved.status, "todo")
        self.assertEqual(saved.points, 0)

    def test_update_status(self):
        chore = Chore.objects.create(
            description="Vacuum",
            due_date=datetime.date(2026, 10, 22),
            points=5,
            owner=self.user,
        )
        chore.status = "done"
        chore.save()

        saved = Chore.objects.get(id=chore.id)
        self.assertEqual(saved.status, "done")

    def test_string_is_description(self):
        chore = Chore.objects.create(
            description="Do laundry",
            due_date=datetime.date(2026, 10, 23),
            owner=self.user,
        )
        self.assertEqual(str(chore), "Do laundry")


class ChoreApiTests(APITestCase):
    def setUp(self):
        self.alice = User.objects.create_user(username="alice", password="alice-password")
        self.bob = User.objects.create_user(username="bob", password="bob-password")
        self.chore = Chore.objects.create(
            description="Mow the lawn",
            due_date=datetime.date(2026, 10, 24),
            status="todo",
            points=2,
            owner=self.alice,
        )
        self.bobs_chore = Chore.objects.create(
            description="Feed the cat",
            due_date=datetime.date(2026, 10, 24),
            owner=self.bob,
        )
        # Sign in as Alice for every test unless the test says otherwise
        self.client.force_authenticate(user=self.alice)
        # These tests check awarded points, so pin "today" before every due date they use,
        # otherwise the chores would count as missed and cost points
        patcher = mock.patch("backend.api.rewards.timezone.localdate", return_value=datetime.date(2026, 10, 20))
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_list_chores(self):
        response = self.client.get("/api/chores/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.json()["chores"]), 1)
        self.assertEqual(response.json()["chores"][0]["description"], "Mow the lawn")

    def test_completing_chores_adds_configured_points_to_the_owners_balance(self):
        url = reverse("chore-detail", args=[self.chore.pk])
        self.assertEqual(self.client.get(reverse("chore-list")).json()["points_balance"], 0)

        response = self.client.patch(url, {"status": "done"}, format="json")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["status"], "done")
        self.assertEqual(self.client.get(reverse("chore-list")).json()["points_balance"], 2)

        response = self.client.post(reverse("chore-create"), {
            "description": "Water plants",
            "due_date": "2026-10-26",
            "points": 5,
        }, format="json")
        self.assertEqual(response.status_code, 201)
        second_url = reverse("chore-detail", args=[response.json()["id"]])
        response = self.client.put(second_url, {
            "description": "Water plants",
            "due_date": "2026-10-26",
            "status": "done",
            "points": 6,
        }, format="json")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.client.get(reverse("chore-list")).json()["points_balance"], 8)

        self.client.force_authenticate(user=self.bob)
        self.assertEqual(self.client.get(reverse("chore-list")).json()["points_balance"], 0)

    def test_award_survives_retries_edits_reopening_and_deletion(self):
        url = reverse("chore-detail", args=[self.chore.pk])
        list_url = reverse("chore-list")
        for changes in (
            {"status": "done"},
            {"status": "done"},
            {"points": 10},
            {"status": "todo"},
            {"status": "done"},
        ):
            with self.subTest(changes=changes):
                self.assertEqual(self.client.patch(url, changes, format="json").status_code, 200)
                self.assertEqual(self.client.get(list_url).json()["points_balance"], 2)

        self.assertEqual(self.client.delete(url).status_code, 204)
        self.assertEqual(
            self.client.get(list_url).json(),
            {"chores": [], "points_balance": 2, "penalty": 0, "missed_chore_ids": []},
        )

    def test_edit_chore(self):
        new_values = {
            "description": "Mow the front lawn",
            "due_date": "2026-10-25",
            "status": "in_progress",
            "points": 4,
        }
        response = self.client.put(
            f"/api/chores/{self.chore.id}/",
            new_values,
            format="json",
        )
        self.assertEqual(response.status_code, 200)

        # The same chore was changed, not replaced by a new one
        self.assertEqual(Chore.objects.filter(owner=self.alice).count(), 1)
        saved = Chore.objects.get(id=self.chore.id)
        self.assertEqual(saved.description, "Mow the front lawn")
        self.assertEqual(saved.due_date, datetime.date(2026, 10, 25))
        self.assertEqual(saved.status, "in_progress")
        self.assertEqual(saved.points, 4)
        self.assertEqual(saved.owner, self.alice)

    def test_edit_chore_with_bad_status(self):
        new_values = {
            "description": "Mow the lawn",
            "due_date": "2026-10-24",
            "status": "not_a_status",
            "points": 2,
        }
        response = self.client.put(
            f"/api/chores/{self.chore.id}/",
            new_values,
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        saved = Chore.objects.get(id=self.chore.id)
        self.assertEqual(saved.status, "todo")

    def test_edit_missing_chore(self):
        response = self.client.put("/api/chores/999/", {}, format="json")
        self.assertEqual(response.status_code, 404)

    def test_cannot_read_other_users_chore(self):
        response = self.client.get(f"/api/chores/{self.bobs_chore.id}/")
        self.assertEqual(response.status_code, 404)

    def test_cannot_edit_other_users_chore(self):
        new_values = {
            "description": "Hacked",
            "due_date": "2026-10-24",
            "status": "done",
            "points": 100,
        }
        response = self.client.put(
            f"/api/chores/{self.bobs_chore.id}/",
            new_values,
            format="json",
        )
        self.assertEqual(response.status_code, 404)
        saved = Chore.objects.get(id=self.bobs_chore.id)
        self.assertEqual(saved.description, "Feed the cat")

    def test_must_be_signed_in(self):
        self.client.force_authenticate(user=None)
        response = self.client.get("/api/chores/")
        self.assertEqual(response.status_code, 401)

    def test_login_gives_token(self):
        self.client.force_authenticate(user=None)
        response = self.client.post(
            "/api/login/",
            {"username": "alice", "password": "alice-password"},
            format="json",
        )
        self.assertEqual(response.status_code, 200)
        self.assertIn("token", response.json())

    def test_login_with_wrong_password(self):
        self.client.force_authenticate(user=None)
        response = self.client.post(
            "/api/login/",
            {"username": "alice", "password": "wrong"},
            format="json",
        )
        self.assertEqual(response.status_code, 400)

    def test_create_chore_belongs_to_signed_in_user(self):
        new_values = {"description": "Water plants", "due_date": "2026-10-26"}
        response = self.client.post("/api/chores/", new_values, format="json")
        self.assertEqual(response.status_code, 201)
        saved = Chore.objects.get(id=response.json()["id"])
        self.assertEqual(saved.owner, self.alice)


class RewardRedemptionTests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        cls.alice = User.objects.create_user(username="alice")
        cls.bob = User.objects.create_user(username="bob")
        Chore.objects.create(
            owner=cls.alice,
            description="Wash dishes",
            due_date=datetime.date(2026, 11, 27),
            status="done",
            points=150,
        )

    def setUp(self):
        self.client.force_authenticate(user=self.alice)
        self.url = reverse("rewards")

    def redeem(self, reward_id, request_id=None, **extra):
        return self.client.post(self.url, {
            "reward_id": reward_id,
            "request_id": str(request_id or uuid4()),
            **extra,
        }, format="json")

    def test_redeeming_records_the_catalog_cost_and_updates_both_balances(self):
        state = self.client.get(self.url).json()
        self.assertEqual(state["points_balance"], 150)
        self.assertEqual(state["redemptions"], [])
        self.assertIn({"id": "coffee", "name": "$5 coffee shop gift card", "points": 50}, state["rewards"])

        first = self.redeem("coffee", points=1)
        second = self.redeem("grocery")
        self.assertEqual(first.status_code, 201)
        self.assertEqual(second.status_code, 201)
        self.assertEqual(second.json()["points_balance"], 0)
        history = self.client.get(self.url).json()["redemptions"]
        self.assertEqual([(entry["reward_name"], entry["points"]) for entry in history], [
            ("$10 grocery gift card", 100),
            ("$5 coffee shop gift card", 50),
        ])
        self.assertTrue(all(entry["redeemed_at"] for entry in history))
        self.assertEqual(self.client.get(reverse("chore-list")).json()["points_balance"], 0)

    def test_an_insufficient_balance_leaves_no_receipt_and_history_is_private(self):
        self.assertEqual(self.redeem("online").status_code, 201)
        self.assertEqual(self.redeem("coffee").status_code, 409)
        self.assertEqual(len(self.client.get(self.url).json()["redemptions"]), 1)

        self.client.force_authenticate(user=self.bob)
        self.assertEqual(self.redeem("coffee", owner=self.alice.pk).status_code, 409)
        self.assertEqual(self.redeem("unknown").status_code, 400)
        self.assertEqual(self.client.get(self.url).json()["redemptions"], [])
        self.client.force_authenticate(user=None)
        self.assertEqual(self.client.get(self.url).status_code, 401)

    def test_retry_returns_the_original_receipt_without_spending_twice(self):
        request_id = uuid4()
        first = self.redeem("online", request_id)
        duplicate = self.redeem("online", request_id)
        self.assertEqual(first.status_code, 201)
        self.assertEqual(duplicate.status_code, 200)
        self.assertEqual(first.json(), duplicate.json())
        self.assertEqual(self.redeem("coffee", request_id).status_code, 409)
        self.assertEqual(len(self.client.get(self.url).json()["redemptions"]), 1)


class ChoreDeleteTests(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="alice", password="alice-password")
        self.client.force_authenticate(user=self.user)
        self.chore = Chore.objects.create(
            description="Wash dishes", due_date=datetime.date(2026, 10, 21), owner=self.user
        )
        self.delete_url = reverse("chore-delete", args=[self.chore.pk])

    def test_list_returns_chores(self):
        response = self.client.get(reverse("chore-list"))
        self.assertEqual(response.json()["chores"], [
            {
                "id": self.chore.pk,
                "description": self.chore.description,
                "due_date": "2026-10-21",
                "due_time": "12:00:00",
                "status": "todo",
                "points": 0,
                "reminder": None,
            }
        ])

    def test_get_returns_chore(self):
        response = self.client.get(self.delete_url)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["id"], self.chore.pk)

    def test_delete_updates_list_and_preserves_other_chores(self):
        other = Chore.objects.create(
            description="Vacuum", due_date=datetime.date(2026, 10, 22), owner=self.user
        )
        response = self.client.delete(self.delete_url)
        self.assertEqual(response.status_code, 204)
        self.assertFalse(Chore.objects.filter(pk=self.chore.pk).exists())
        self.assertEqual(self.client.get(reverse("chore-list")).json()["chores"], [
            {
                "id": other.pk,
                "description": other.description,
                "due_date": "2026-10-22",
                "due_time": "12:00:00",
                "status": "todo",
                "points": 0,
                "reminder": None,
            }
        ])

    def test_missing_chore_returns_404(self):
        url = reverse("chore-delete", args=[self.chore.pk + 1])
        self.assertEqual(self.client.delete(url).status_code, 404)


class FreezeApiTests(APITestCase):
    def setUp(self):
        self.alice = User.objects.create_user(username="alice", password="alice-password")
        self.bob = User.objects.create_user(username="bob", password="bob-password")
        self.client.force_authenticate(user=self.alice)
        self.url = reverse("freeze")
        self.end_url = reverse("freeze-end")

    def make_chore(self, description, due, owner=None, status="todo"):
        return Chore.objects.create(
            description=description, due_date=due, owner=owner or self.alice, status=status
        )

    def start(self, start="2026-11-16", end="2026-11-22"):
        return self.client.post(self.url, {"start_date": start, "end_date": end}, format="json")

    def due(self, chore):
        chore.refresh_from_db()
        return chore.due_date

    def test_no_freeze_by_default(self):
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"freeze": None, "freezes": []})

    def test_start_freeze(self):
        self.make_chore("Vacuum", datetime.date(2026, 11, 20))
        response = self.start()
        self.assertEqual(response.status_code, 201)
        expected = {"start_date": "2026-11-16", "end_date": "2026-11-22", "days": 7, "shifted_count": 1}
        self.assertEqual(response.json(), expected)
        self.assertEqual(
            self.client.get(self.url).json(),
            {"freeze": expected, "freezes": [{"start_date": "2026-11-16", "end_date": "2026-11-22"}]},
        )

    def test_start_pushes_unfinished_due_dates_back(self):
        during = self.make_chore("Vacuum", datetime.date(2026, 11, 20))
        first_day = self.make_chore("Dishes", datetime.date(2026, 11, 16))
        after = self.make_chore("Laundry", datetime.date(2026, 12, 1))
        self.start()
        # A 7 day freeze moves each due date 7 days later
        self.assertEqual(self.due(during), datetime.date(2026, 11, 27))
        self.assertEqual(self.due(first_day), datetime.date(2026, 11, 23))
        self.assertEqual(self.due(after), datetime.date(2026, 12, 8))

    def test_start_leaves_done_and_already_late_chores_alone(self):
        done = self.make_chore("Trash", datetime.date(2026, 11, 20), status="done")
        late = self.make_chore("Mow", datetime.date(2026, 11, 10))
        self.start()
        self.assertEqual(self.due(done), datetime.date(2026, 11, 20))
        self.assertEqual(self.due(late), datetime.date(2026, 11, 10))

    def test_start_leaves_other_users_chores_alone(self):
        bobs = self.make_chore("Feed the cat", datetime.date(2026, 11, 20), owner=self.bob)
        self.start()
        self.assertEqual(self.due(bobs), datetime.date(2026, 11, 20))

    def test_one_day_freeze_pushes_back_one_day(self):
        chore = self.make_chore("Vacuum", datetime.date(2026, 11, 16))
        response = self.start(end="2026-11-16")
        self.assertEqual(response.status_code, 201)
        self.assertEqual(self.due(chore), datetime.date(2026, 11, 17))

    def test_end_before_start_is_rejected(self):
        chore = self.make_chore("Vacuum", datetime.date(2026, 11, 20))
        response = self.start(end="2026-11-15")
        self.assertEqual(response.status_code, 400)
        self.assertFalse(Freeze.objects.exists())
        self.assertEqual(self.due(chore), datetime.date(2026, 11, 20))

    def test_missing_dates_are_rejected(self):
        response = self.client.post(self.url, {}, format="json")
        self.assertEqual(response.status_code, 400)

    def test_cannot_start_while_frozen(self):
        chore = self.make_chore("Vacuum", datetime.date(2026, 11, 20))
        self.start()
        response = self.start(start="2026-11-18", end="2026-11-25")
        self.assertEqual(response.status_code, 400)
        # The first freeze is untouched and the chore was only pushed back once
        self.assertEqual(Freeze.objects.get(owner=self.alice).end_date, datetime.date(2026, 11, 22))
        self.assertEqual(self.due(chore), datetime.date(2026, 11, 27))

    def test_expired_freeze_is_kept_as_history_and_keeps_its_shift(self):
        chore = self.make_chore("Vacuum", datetime.date(2026, 11, 3))
        self.start(start="2026-11-01", end="2026-11-02")
        self.assertEqual(self.due(chore), datetime.date(2026, 11, 5))
        response = self.start(start="2026-11-16", end="2026-11-17")
        self.assertEqual(response.status_code, 201)
        body = self.client.get(self.url).json()
        self.assertEqual(body["freeze"]["start_date"], "2026-11-16")
        self.assertEqual(
            body["freezes"],
            [
                {"start_date": "2026-11-01", "end_date": "2026-11-02"},
                {"start_date": "2026-11-16", "end_date": "2026-11-17"},
            ],
        )
        # Already late by the second freeze, so only the first freeze moved it
        self.assertEqual(self.due(chore), datetime.date(2026, 11, 5))

    def test_end_early_gives_back_unused_days(self):
        chore = self.make_chore("Vacuum", datetime.date(2026, 11, 20))
        self.start()  # Nov 16 to 22, pushed to Nov 27
        # Ending on Nov 19 means Nov 16, 17, and 18 were used
        response = self.client.post(self.end_url, {"today": "2026-11-19"}, format="json")
        self.assertEqual(response.status_code, 204)
        self.assertEqual(self.due(chore), datetime.date(2026, 11, 23))
        # The used days stay on record, so the freeze now ends Nov 18
        self.assertEqual(Freeze.objects.get(owner=self.alice).end_date, datetime.date(2026, 11, 18))

    def test_end_on_start_day_undoes_the_freeze(self):
        chore = self.make_chore("Vacuum", datetime.date(2026, 11, 20))
        self.start()
        self.client.post(self.end_url, {"today": "2026-11-16"}, format="json")
        self.assertEqual(self.due(chore), datetime.date(2026, 11, 20))
        self.assertFalse(Freeze.objects.filter(owner=self.alice).exists())

    def test_end_after_freeze_finished_keeps_full_shift(self):
        chore = self.make_chore("Vacuum", datetime.date(2026, 11, 20))
        self.start()
        self.client.post(self.end_url, {"today": "2026-11-30"}, format="json")
        self.assertEqual(self.due(chore), datetime.date(2026, 11, 27))
        self.assertEqual(Freeze.objects.get(owner=self.alice).end_date, datetime.date(2026, 11, 22))

    def test_can_start_again_after_ending_early(self):
        self.start()
        self.client.post(self.end_url, {"today": "2026-11-18"}, format="json")
        response = self.start(start="2026-11-18", end="2026-11-20")
        self.assertEqual(response.status_code, 201)
        self.assertEqual(Freeze.objects.filter(owner=self.alice).count(), 2)

    def test_end_early_skips_chores_added_or_rescheduled_during_freeze(self):
        moved = self.make_chore("Vacuum", datetime.date(2026, 11, 20))
        self.start()
        added = self.make_chore("New chore", datetime.date(2026, 11, 25))
        # The user picks a new due date by hand during the freeze
        self.client.patch(f"/api/chores/{moved.id}/", {"due_date": "2026-11-28"}, format="json")
        self.client.post(self.end_url, {"today": "2026-11-17"}, format="json")
        self.assertEqual(self.due(moved), datetime.date(2026, 11, 28))
        self.assertEqual(self.due(added), datetime.date(2026, 11, 25))

    def test_end_needs_today(self):
        self.start()
        response = self.client.post(self.end_url, {}, format="json")
        self.assertEqual(response.status_code, 400)
        self.assertTrue(Freeze.objects.filter(owner=self.alice).exists())

    def test_ending_without_a_freeze_is_fine(self):
        response = self.client.post(self.end_url, {"today": "2026-11-16"}, format="json")
        self.assertEqual(response.status_code, 204)

    def test_freeze_only_affects_its_owner(self):
        Freeze.objects.create(
            owner=self.bob, start_date=datetime.date(2026, 11, 16), end_date=datetime.date(2026, 11, 22)
        )
        # Alice can't see Bob's freeze
        self.assertEqual(self.client.get(self.url).json(), {"freeze": None, "freezes": []})
        # Alice ending her freeze doesn't end Bob's
        self.client.post(self.end_url, {"today": "2026-11-16"}, format="json")
        self.assertTrue(Freeze.objects.filter(owner=self.bob).exists())

    def test_must_be_signed_in(self):
        self.client.force_authenticate(user=None)
        self.assertEqual(self.client.get(self.url).status_code, 401)
        self.assertEqual(self.client.post(self.url, {}, format="json").status_code, 401)
        self.assertEqual(self.client.post(self.end_url, {}, format="json").status_code, 401)


class ReminderApiTests(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="rita", password="rita-password")
        self.other = User.objects.create_user(username="oscar", password="oscar-password")
        self.client.force_authenticate(self.user)
        self.chore = Chore.objects.create(
            description="Water plants", due_date=datetime.date(2026, 12, 1), owner=self.user
        )
        self.other_chore = Chore.objects.create(
            description="Mow lawn", due_date=datetime.date(2026, 12, 1), owner=self.other
        )
        self.list_url = reverse("reminder-list")
        self.remind_at = "2026-12-01T09:00:00Z"

    def test_create_without_a_chore_is_rejected(self):
        response = self.client.post(self.list_url, {"remind_at": self.remind_at}, format="json")
        self.assertEqual(response.status_code, 404)

    def test_cannot_remind_on_another_users_chore(self):
        response = self.client.post(
            self.list_url, {"chore": self.other_chore.pk, "remind_at": self.remind_at}, format="json"
        )
        self.assertEqual(response.status_code, 404)
        self.assertFalse(Reminder.objects.exists())

    def test_cannot_remind_on_a_completed_chore(self):
        self.chore.status = "done"
        self.chore.save()
        response = self.client.post(
            self.list_url, {"chore": self.chore.pk, "remind_at": self.remind_at}, format="json"
        )
        self.assertEqual(response.status_code, 400)
        self.assertFalse(Reminder.objects.exists())

    def test_update_cannot_move_a_reminder_to_another_users_chore(self):
        reminder = Reminder.objects.create(owner=self.user, chore=self.chore, remind_at=self.remind_at)
        url = reverse("reminder-detail", args=[reminder.pk])
        response = self.client.put(
            url, {"chore": self.other_chore.pk, "remind_at": self.remind_at}, format="json"
        )
        self.assertEqual(response.status_code, 400)
        reminder.refresh_from_db()
        self.assertEqual(reminder.chore, self.chore)

    def test_update_changes_the_time_and_keeps_the_chore(self):
        reminder = Reminder.objects.create(owner=self.user, chore=self.chore, remind_at=self.remind_at)
        url = reverse("reminder-detail", args=[reminder.pk])
        response = self.client.put(url, {"remind_at": "2026-12-01T10:30:00Z"}, format="json")
        self.assertEqual(response.status_code, 200)
        reminder.refresh_from_db()
        self.assertEqual(reminder.chore, self.chore)
        self.assertEqual(reminder.remind_at.hour, 10)
        
class SignUpTests(APITestCase):
    def setUp(self):
        self.url = reverse("signup")

    def sign_up(self, username="newuser", password="sturdy-maple-42"):
        return self.client.post(self.url, {"username": username, "password": password}, format="json")

    def test_sign_up_creates_user_and_returns_token(self):
        response = self.sign_up()
        self.assertEqual(response.status_code, 201)
        user = User.objects.get(username="newuser")
        self.assertEqual(response.json()["token"], Token.objects.get(user=user).key)
        self.assertEqual(response.json()["username"], "newuser")

    def test_password_is_hashed(self):
        self.sign_up()
        user = User.objects.get(username="newuser")
        self.assertNotEqual(user.password, "sturdy-maple-42")
        self.assertTrue(user.check_password("sturdy-maple-42"))

    def test_token_works_for_the_api(self):
        token = self.sign_up().json()["token"]
        response = self.client.get("/api/chores/", HTTP_AUTHORIZATION=f"Token {token}")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["chores"], [])

    def test_new_user_can_log_in(self):
        self.sign_up()
        response = self.client.post(
            reverse("login"), {"username": "newuser", "password": "sturdy-maple-42"}, format="json"
        )
        self.assertEqual(response.status_code, 200)
        self.assertIn("token", response.json())

    def test_taken_username_is_rejected(self):
        User.objects.create_user(username="alice", password="alice-password")
        response = self.sign_up(username="alice")
        self.assertEqual(response.status_code, 400)
        self.assertIn("username", response.json())
        self.assertEqual(User.objects.filter(username="alice").count(), 1)

    def test_username_check_ignores_case(self):
        User.objects.create_user(username="alice", password="alice-password")
        response = self.sign_up(username="ALICE")
        self.assertEqual(response.status_code, 400)

    def test_username_with_bad_characters_is_rejected(self):
        response = self.sign_up(username="bad name!")
        self.assertEqual(response.status_code, 400)
        self.assertIn("username", response.json())

    def test_short_password_is_rejected(self):
        response = self.sign_up(password="short1")
        self.assertEqual(response.status_code, 400)
        self.assertIn("password", response.json())
        self.assertFalse(User.objects.filter(username="newuser").exists())

    def test_common_password_is_rejected(self):
        response = self.sign_up(password="password123")
        self.assertEqual(response.status_code, 400)
        self.assertIn("password", response.json())

    def test_all_number_password_is_rejected(self):
        response = self.sign_up(password="8675309123")
        self.assertEqual(response.status_code, 400)

    def test_password_like_username_is_rejected(self):
        response = self.sign_up(username="pineapple", password="pineapple1")
        self.assertEqual(response.status_code, 400)
        self.assertIn("password", response.json())

    def test_missing_fields_are_rejected(self):
        response = self.client.post(self.url, {}, format="json")
        self.assertEqual(response.status_code, 400)
        self.assertIn("username", response.json())
        self.assertIn("password", response.json())

    def test_sign_up_works_with_a_stale_token(self):
        self.client.credentials(HTTP_AUTHORIZATION="Token not-a-real-token")
        response = self.sign_up()
        self.assertEqual(response.status_code, 201)


class PenaltyTests(APITestCase):
    # "Today" for these tests is Nov 20, 2026
    TODAY = datetime.date(2026, 11, 20)

    def setUp(self):
        self.alice = User.objects.create_user(username="alice", password="alice-password")
        self.bob = User.objects.create_user(username="bob", password="bob-password")
        self.client.force_authenticate(user=self.alice)
        patcher = mock.patch("backend.api.rewards.timezone.localdate", return_value=self.TODAY)
        patcher.start()
        self.addCleanup(patcher.stop)

    def chore(self, due, points, status="todo", owner=None):
        return Chore.objects.create(
            description="Chore", due_date=due, points=points, status=status, owner=owner or self.alice
        )

    def award(self, points):
        ChorePointAward.objects.create(owner=self.alice, points=points)

    def freeze(self, start, end, owner=None):
        return Freeze.objects.create(owner=owner or self.alice, start_date=start, end_date=end)

    def chore_list(self, **headers):
        return self.client.get(reverse("chore-list"), **headers).json()

    def test_missed_chore_costs_its_points(self):
        self.award(10)
        missed = self.chore(datetime.date(2026, 11, 15), 3)
        body = self.chore_list()
        self.assertEqual(body["points_balance"], 7)
        self.assertEqual(body["penalty"], 3)
        self.assertEqual(body["missed_chore_ids"], [missed.id])

    def test_done_due_today_and_future_chores_are_not_missed(self):
        self.chore(datetime.date(2026, 11, 15), 3, status="done")
        self.chore(self.TODAY, 4)
        self.chore(datetime.date(2026, 11, 25), 5, status="in_progress")
        body = self.chore_list()
        self.assertEqual(body["penalty"], 0)
        self.assertEqual(body["missed_chore_ids"], [])

    def test_balance_can_go_below_zero(self):
        self.chore(datetime.date(2026, 11, 15), 3)
        self.assertEqual(self.chore_list()["points_balance"], -3)

    def test_no_penalties_while_frozen(self):
        self.award(10)
        # One chore was late before the freeze, one was due during it
        self.chore(datetime.date(2026, 11, 10), 3)
        self.chore(datetime.date(2026, 11, 19), 4)
        self.freeze(datetime.date(2026, 11, 18), datetime.date(2026, 11, 24))
        body = self.chore_list()
        self.assertEqual(body["points_balance"], 10)
        self.assertEqual(body["penalty"], 0)
        self.assertEqual(body["missed_chore_ids"], [])

    def test_chores_due_during_a_past_freeze_stay_free(self):
        self.chore(datetime.date(2026, 11, 12), 3)
        self.freeze(datetime.date(2026, 11, 10), datetime.date(2026, 11, 14))
        self.assertEqual(self.chore_list()["penalty"], 0)

    def test_freeze_covers_its_first_and_last_day_only(self):
        self.freeze(datetime.date(2026, 11, 10), datetime.date(2026, 11, 14))
        before = self.chore(datetime.date(2026, 11, 9), 1)
        self.chore(datetime.date(2026, 11, 10), 10)
        self.chore(datetime.date(2026, 11, 14), 10)
        after = self.chore(datetime.date(2026, 11, 15), 2)
        body = self.chore_list()
        self.assertEqual(body["penalty"], 3)
        self.assertEqual(body["missed_chore_ids"], [before.id, after.id])

    def test_after_freeze_ends_chores_missed_outside_it_cost_points_again(self):
        late_before = self.chore(datetime.date(2026, 11, 8), 2)
        self.freeze(datetime.date(2026, 11, 10), datetime.date(2026, 11, 14))
        self.assertEqual(self.chore_list()["missed_chore_ids"], [late_before.id])

    def test_other_users_freezes_and_chores_dont_count(self):
        self.chore(datetime.date(2026, 11, 15), 3, owner=self.bob)
        self.freeze(datetime.date(2026, 11, 14), datetime.date(2026, 11, 16), owner=self.bob)
        mine = self.chore(datetime.date(2026, 11, 15), 2)
        body = self.chore_list()
        self.assertEqual(body["penalty"], 2)
        self.assertEqual(body["missed_chore_ids"], [mine.id])

    def test_ending_a_freeze_early_keeps_the_used_days_penalty_free(self):
        self.freeze(datetime.date(2026, 11, 14), datetime.date(2026, 11, 30))
        # Added during the freeze with a due date inside it, so it wasn't pushed back
        added = self.chore(datetime.date(2026, 11, 16), 3)
        self.client.post(reverse("freeze-end"), {"today": "2026-11-20"}, format="json")
        # The freeze now covers Nov 14 to 19, so the chore due Nov 16 still costs nothing
        self.assertEqual(Freeze.objects.get(owner=self.alice).end_date, datetime.date(2026, 11, 19))
        self.assertNotIn(added.id, self.chore_list()["missed_chore_ids"])

    def test_browser_date_is_used_within_a_day(self):
        due_today_for_browser = self.chore(datetime.date(2026, 11, 20), 3)
        # Server says Nov 20, a browser already on Nov 21 sees the chore as missed
        body = self.chore_list(HTTP_X_LOCAL_DATE="2026-11-21")
        self.assertEqual(body["missed_chore_ids"], [due_today_for_browser.id])
        # A browser still on Nov 19 doesn't count chores due Nov 19 yet
        self.chore(datetime.date(2026, 11, 19), 4)
        self.assertEqual(self.chore_list(HTTP_X_LOCAL_DATE="2026-11-19")["penalty"], 0)

    def test_browser_date_too_far_off_is_ignored(self):
        self.chore(datetime.date(2026, 11, 15), 3)
        # Pretending it's still last week doesn't dodge the penalty
        self.assertEqual(self.chore_list(HTTP_X_LOCAL_DATE="2026-11-10")["penalty"], 3)
        self.assertEqual(self.chore_list(HTTP_X_LOCAL_DATE="not-a-date")["penalty"], 3)

    def test_penalties_reduce_points_available_for_rewards(self):
        self.award(60)
        self.chore(datetime.date(2026, 11, 15), 20)
        response = self.client.get(reverse("rewards"))
        self.assertEqual(response.json()["points_balance"], 40)
        # The coffee card costs 50, and only 40 are left after the penalty
        response = self.client.post(
            reverse("rewards"), {"reward_id": "coffee", "request_id": str(uuid4())}, format="json"
        )
        self.assertEqual(response.status_code, 409)

    def test_frozen_penalties_dont_block_rewards(self):
        self.award(60)
        self.chore(datetime.date(2026, 11, 15), 20)
        self.freeze(datetime.date(2026, 11, 18), datetime.date(2026, 11, 24))
        response = self.client.post(
            reverse("rewards"), {"reward_id": "coffee", "request_id": str(uuid4())}, format="json"
        )
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.json()["points_balance"], 10)
