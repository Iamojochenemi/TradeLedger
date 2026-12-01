"""View tests for trading account management."""

from decimal import Decimal

from django.test import TestCase
from django.urls import reverse

from apps.accounts.models import TradingAccount
from apps.journal.tests.factories import create_execution, create_trade

from .test_forms import account_payload


def make_account(name="Main Account", **overrides):
    values = {
        "name": name,
        "broker": "IC Markets",
        "account_identifier": "12345678",
        "account_currency": "USD",
        "initial_balance": Decimal("10000.00"),
    }
    values.update(overrides)
    return TradingAccount.objects.create(**values)


class AccountListViewTests(TestCase):
    def test_root_is_the_dashboard(self):
        response = self.client.get("/")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Dashboard")

    def test_empty_list_shows_an_empty_state(self):
        response = self.client.get(reverse("accounts:list"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "No accounts yet")
        self.assertContains(response, reverse("accounts:create"))

    def test_accounts_are_listed_with_their_status(self):
        make_account("Live Account")
        make_account("Old Account", is_active=False)
        response = self.client.get(reverse("accounts:list"))
        self.assertContains(response, "Live Account")
        self.assertContains(response, "Old Account")
        self.assertContains(response, "Inactive")
        self.assertContains(response, "Active")

    def test_inactive_account_is_still_listed(self):
        make_account("Retired", is_active=False)
        response = self.client.get(reverse("accounts:list"))
        self.assertContains(response, "Retired")

    def test_navigation_links_to_accounts_and_setups(self):
        response = self.client.get(reverse("accounts:list"))
        self.assertContains(response, reverse("accounts:list"))
        self.assertContains(response, reverse("journal:setup_list"))


class AccountCreateViewTests(TestCase):
    def test_form_is_available(self):
        response = self.client.get(reverse("accounts:create"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "New trading account")
        self.assertContains(response, "broker-timezone-options")

    def test_valid_post_creates_the_account(self):
        response = self.client.post(reverse("accounts:create"), account_payload())
        self.assertRedirects(response, reverse("accounts:list"))
        account = TradingAccount.objects.get()
        self.assertEqual(account.name, "Main Account")
        self.assertEqual(account.broker_timezone, "Etc/GMT+2")

    def test_invalid_post_rerenders_the_form_with_errors(self):
        response = self.client.post(reverse("accounts:create"), account_payload(name=""))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Enter an account name.")
        self.assertEqual(TradingAccount.objects.count(), 0)

    def test_duplicate_name_shows_a_readable_error(self):
        make_account("Main Account")
        response = self.client.post(reverse("accounts:create"), account_payload())
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "already exists")
        self.assertEqual(TradingAccount.objects.count(), 1)


class AccountUpdateViewTests(TestCase):
    def test_form_is_prefilled(self):
        account = make_account()
        response = self.client.get(reverse("accounts:update", args=[account.pk]))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Edit account")
        self.assertContains(response, 'value="Main Account"')

    def test_valid_post_updates_the_account(self):
        account = make_account()
        response = self.client.post(
            reverse("accounts:update", args=[account.pk]),
            account_payload(name="Renamed", broker="Pepperstone", initial_balance="2500.00"),
        )
        self.assertRedirects(response, reverse("accounts:list"))
        account.refresh_from_db()
        self.assertEqual(account.name, "Renamed")
        self.assertEqual(account.broker, "Pepperstone")
        self.assertEqual(account.initial_balance, Decimal("2500.00"))

    def test_invalid_post_keeps_the_stored_values(self):
        account = make_account()
        response = self.client.post(
            reverse("accounts:update", args=[account.pk]),
            account_payload(broker_timezone="Not/AZone"),
        )
        self.assertEqual(response.status_code, 200)
        account.refresh_from_db()
        self.assertEqual(account.broker_timezone, "Etc/GMT+2")

    def test_currency_field_is_disabled_once_executions_exist(self):
        account = make_account()
        create_execution(create_trade(account=account))
        response = self.client.get(reverse("accounts:update", args=[account.pk]))
        self.assertTrue(response.context["form"].currency_locked)
        self.assertContains(response, "currency is locked")
        self.assertContains(response, 'name="account_currency"')
        self.assertContains(response, "disabled")

    def test_locked_account_saves_when_the_browser_omits_the_disabled_field(self):
        account = make_account()
        create_execution(create_trade(account=account))
        payload = account_payload(name="Renamed")
        payload.pop("account_currency")  # disabled fields are not submitted

        response = self.client.post(reverse("accounts:update", args=[account.pk]), payload)

        self.assertRedirects(response, reverse("accounts:list"))
        account.refresh_from_db()
        self.assertEqual(account.name, "Renamed")
        self.assertEqual(account.account_currency, "USD")

    def test_currency_cannot_be_changed_through_a_crafted_post(self):
        account = make_account()
        create_execution(create_trade(account=account))
        response = self.client.post(
            reverse("accounts:update", args=[account.pk]),
            account_payload(account_currency="EUR"),
        )
        self.assertRedirects(response, reverse("accounts:list"))
        account.refresh_from_db()
        self.assertEqual(account.account_currency, "USD")

    def test_unknown_account_returns_404(self):
        response = self.client.get(reverse("accounts:update", args=[9999]))
        self.assertEqual(response.status_code, 404)


class AccountToggleViewTests(TestCase):
    def test_post_deactivates_an_active_account(self):
        account = make_account()
        response = self.client.post(reverse("accounts:toggle", args=[account.pk]))
        self.assertRedirects(response, reverse("accounts:list"))
        account.refresh_from_db()
        self.assertFalse(account.is_active)

    def test_post_reactivates_an_inactive_account(self):
        account = make_account(is_active=False)
        self.client.post(reverse("accounts:toggle", args=[account.pk]))
        account.refresh_from_db()
        self.assertTrue(account.is_active)

    def test_get_is_rejected(self):
        account = make_account()
        response = self.client.get(reverse("accounts:toggle", args=[account.pk]))
        self.assertEqual(response.status_code, 405)
        account.refresh_from_db()
        self.assertTrue(account.is_active)

    def test_deactivation_keeps_the_account_and_its_history(self):
        account = make_account()
        trade = create_trade(account=account)
        create_execution(trade)
        self.client.post(reverse("accounts:toggle", args=[account.pk]))
        account.refresh_from_db()
        self.assertFalse(account.is_active)
        self.assertEqual(account.executions.count(), 1)
        self.assertEqual(account.trades.count(), 1)
