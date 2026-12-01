"""Form and view tests for trading setup management."""

from django.test import TestCase
from django.urls import reverse

from apps.journal.forms import TradingSetupForm
from apps.journal.models import TradingSetup


def setup_payload(**overrides):
    data = {
        "name": "London breakout",
        "description": "Opening range breakout on the London open.",
        "entry_rules": "Break and close outside the first 30-minute range.",
        "confirmation_requirements": "Displacement leaves an imbalance.",
        "invalidation_rules": "Price returns inside the range before the target.",
        "is_active": "on",
    }
    data.update(overrides)
    return data


class TradingSetupFormTests(TestCase):
    def test_valid_form_creates_a_setup(self):
        form = TradingSetupForm(data=setup_payload())
        self.assertTrue(form.is_valid(), form.errors)
        setup = form.save()
        self.assertEqual(setup.name, "London breakout")
        self.assertTrue(setup.is_active)
        self.assertTrue(setup.entry_rules)

    def test_blank_name_is_rejected(self):
        form = TradingSetupForm(data=setup_payload(name="  "))
        self.assertFalse(form.is_valid())
        self.assertIn("name", form.errors)

    def test_duplicate_name_is_rejected_case_insensitively(self):
        TradingSetup.objects.create(name="London breakout")
        form = TradingSetupForm(data=setup_payload(name="london BREAKOUT"))
        self.assertFalse(form.is_valid())
        self.assertIn("already exists", form.errors["name"][0])

    def test_editing_a_setup_allows_its_own_name(self):
        setup = TradingSetup.objects.create(name="London breakout")
        form = TradingSetupForm(data=setup_payload(), instance=setup)
        self.assertTrue(form.is_valid(), form.errors)

    def test_rules_are_optional(self):
        form = TradingSetupForm(data=setup_payload(entry_rules="", confirmation_requirements=""))
        self.assertTrue(form.is_valid(), form.errors)


class SetupListViewTests(TestCase):
    def test_empty_list_shows_an_empty_state(self):
        response = self.client.get(reverse("journal:setup_list"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "No setups yet")

    def test_setups_and_their_status_are_listed(self):
        TradingSetup.objects.create(name="Breakout", description="Range break")
        TradingSetup.objects.create(name="Retest", is_active=False)
        response = self.client.get(reverse("journal:setup_list"))
        self.assertContains(response, "Breakout")
        self.assertContains(response, "Retest")
        self.assertContains(response, "Inactive")

    def test_inactive_setup_is_still_listed_for_historical_reporting(self):
        TradingSetup.objects.create(name="Retired setup", is_active=False)
        response = self.client.get(reverse("journal:setup_list"))
        self.assertContains(response, "Retired setup")
        self.assertContains(response, "Activate")


class SetupCreateViewTests(TestCase):
    def test_form_is_available(self):
        response = self.client.get(reverse("journal:setup_create"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "New trading setup")
        self.assertContains(response, "Entry rules")

    def test_valid_post_creates_the_setup(self):
        response = self.client.post(reverse("journal:setup_create"), setup_payload())
        self.assertRedirects(response, reverse("journal:setup_list"))
        setup = TradingSetup.objects.get()
        self.assertEqual(setup.name, "London breakout")
        self.assertEqual(setup.invalidation_rules, setup_payload()["invalidation_rules"])

    def test_invalid_post_rerenders_the_form(self):
        response = self.client.post(reverse("journal:setup_create"), setup_payload(name=""))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Enter a setup name.")
        self.assertEqual(TradingSetup.objects.count(), 0)

    def test_duplicate_name_shows_a_readable_error(self):
        TradingSetup.objects.create(name="London breakout")
        response = self.client.post(reverse("journal:setup_create"), setup_payload())
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "already exists")


class SetupUpdateViewTests(TestCase):
    def test_valid_post_updates_the_setup(self):
        setup = TradingSetup.objects.create(name="Old name")
        response = self.client.post(
            reverse("journal:setup_update", args=[setup.pk]),
            setup_payload(name="New name", description="Rewritten."),
        )
        self.assertRedirects(response, reverse("journal:setup_list"))
        setup.refresh_from_db()
        self.assertEqual(setup.name, "New name")
        self.assertEqual(setup.description, "Rewritten.")

    def test_invalid_post_keeps_stored_values(self):
        setup = TradingSetup.objects.create(name="Old name", description="Original")
        response = self.client.post(
            reverse("journal:setup_update", args=[setup.pk]),
            setup_payload(name="   "),
        )
        self.assertEqual(response.status_code, 200)
        setup.refresh_from_db()
        self.assertEqual(setup.name, "Old name")
        self.assertEqual(setup.description, "Original")


class SetupToggleViewTests(TestCase):
    def test_post_deactivates_and_reactivates(self):
        setup = TradingSetup.objects.create(name="Breakout")
        self.client.post(reverse("journal:setup_toggle", args=[setup.pk]))
        setup.refresh_from_db()
        self.assertFalse(setup.is_active)

        self.client.post(reverse("journal:setup_toggle", args=[setup.pk]))
        setup.refresh_from_db()
        self.assertTrue(setup.is_active)

    def test_get_is_rejected(self):
        setup = TradingSetup.objects.create(name="Breakout")
        response = self.client.get(reverse("journal:setup_toggle", args=[setup.pk]))
        self.assertEqual(response.status_code, 405)
        setup.refresh_from_db()
        self.assertTrue(setup.is_active)

    def test_deactivation_does_not_delete_the_setup(self):
        setup = TradingSetup.objects.create(name="Breakout")
        self.client.post(reverse("journal:setup_toggle", args=[setup.pk]))
        self.assertTrue(TradingSetup.objects.filter(pk=setup.pk).exists())
