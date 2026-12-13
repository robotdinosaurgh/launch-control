"""LC-09a (D-043): exact amounts, budgets, allocations, expenses, refunds and exclusions."""

import json
import random
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal

from support import AppTestCase
from launch_control import repository
from launch_control.errors import ApiError
from launch_control.services import money


class AmountTests(AppTestCase):
    def test_text_and_minor_units_agree_exactly(self):
        for text, currency, minor, shown in (
            ("1250.5", "USD", 125050, "1250.50"),
            ("0.07", "USD", 7, "0.07"),
            (" 007.10 ", "EUR", 710, "7.10"),
            ("12.500", "USD", 1250, "12.50"),  # extra zeros change nothing
            ("1250", "JPY", 1250, "1250"),
            ("1.005", "KWD", 1005, "1.005"),
            ("0.0001", "CLF", 1, "0.0001"),
            ("100000000000", "USD", 10**13, "100000000000.00"),
        ):
            with self.subTest(text=text, currency=currency):
                self.assertEqual(money.to_minor(text, currency, "amount"), minor)
                self.assertEqual(money.to_text(minor, currency), shown)
        self.assertEqual([money.to_text(n, "USD") for n in (0, -5, -125050)], ["0.00", "-0.05", "-1250.50"])

    def test_what_is_not_exactly_an_amount_is_refused(self):
        bad = ["", " ", "-5", "+5", "1,250", "1.250,00", "1 250", "$5", "5 USD", ".5", "5.", "1e3", "NaN", "٣", "0x1"]
        for text, currency in [(t, "USD") for t in bad] + [
            ("1.005", "USD"),
            ("0.5", "JPY"),
            ("12345678901.00000000000000000001", "USD"),  # beyond the precision of Decimal and float
            ("100000000000.01", "USD"),
            ("9" * 50, "USD"),
        ]:
            with self.subTest(text=text, currency=currency), self.assertRaises(ApiError) as e:
                money.to_minor(text, currency, "amount")
            self.assertEqual((e.exception.status, e.exception.field_errors[0]["field"]), (422, "amount"))


class BudgetCase(AppTestCase):
    def setUp(self):
        super().setUp()
        self.p = self.project()
        self.url = f"/api/v1/projects/{self.p}"

    def ok(self, r, status=200):
        self.assertEqual(r.status_code, status, r.text)
        return r.json()

    def refused(self, r, field, status=422):
        self.assertEqual(r.status_code, status, r.text)
        self.assertEqual([e["field"] for e in r.json()["field_errors"]], [field], r.text)
        return r.json()["message"]

    def post_expense(self, amount="10", category="Art", **body):
        body = {"date": "2031-05-01", "category": category, "amount": amount, "currency": "USD", **body}
        return self.c.post(f"{self.url}/expenses", json=body)

    def expense(self, *args, **body):
        return self.ok(self.post_expense(*args, **body), 201)["id"]

    def get_expense(self, i):
        return self.ok(self.c.get(f"{self.url}/expenses/{i}"))

    def patch_expense(self, i, rev=1, **body):
        return self.c.patch(f"{self.url}/expenses/{i}", json={"revision": rev, **body})

    def post_allocation(self, category, amount, currency="USD"):
        body = {"category": category, "amount": amount, "currency": currency}
        return self.c.post(f"{self.url}/allocations", json=body)

    def allocate(self, category, amount):
        return self.ok(self.post_allocation(category, amount), 201)["id"]

    def summary(self):
        return self.ok(self.c.get(f"{self.url}/budget"))

    def totals(self, *keys):
        s = self.summary()
        return [s[k] and s[k]["text"] for k in keys]

    def set_budget(self, **body):
        rev = self.ok(self.c.get(self.url))["revision"]
        return self.c.patch(f"{self.url}/budget", json={"revision": rev, **body})

    def audited(self, action):
        with repository.db() as c:
            found = c.execute("SELECT detail_json FROM audit_events WHERE project_id=? AND action=?", (self.p, action))
            return [json.loads(r[0]) for r in found]


class TotalsTests(BudgetCase):
    def test_refunds_and_exclusions(self):
        self.ok(self.set_budget(budget="1000"))
        self.allocate("Art", "600")
        self.allocate("Music", "250.50")
        self.expense("100.10")
        self.expense("30.05", kind="refund")
        self.expense("20", category="Legal")
        self.expense("500", excluded=True)
        self.expense("40", excluded=True, kind="refund")
        keys = "allocated unallocated expenses refunds spent remaining excluded".split()
        self.assertEqual(self.totals(*keys), ["850.50", "149.50", "120.10", "30.05", "90.05", "909.95", "460.00"])
        s = self.summary()
        self.assertEqual((s["entries"], s["excluded_entries"]), (3, 2))
        self.assertEqual(
            [
                (x["category"], x["allocated"] and x["allocated"]["text"], x["spent"]["text"], x["entries"])
                for x in s["categories"]
            ],
            [("Art", "600.00", "70.05", 2), ("Legal", None, "20.00", 1), ("Music", "250.50", "0.00", 0)],
        )
        self.assertEqual(s["categories"][0]["remaining"]["text"], "529.95")
        self.assertIsNone(s["categories"][1]["remaining"])

    def test_totals_reconcile_for_many_random_entries(self):
        """Checked against a second calculation that shares no code: Decimal sums of the entered texts."""
        rng = random.Random(9)
        spent, excluded, by_category = Decimal(0), Decimal(0), {}
        for _ in range(150):
            amount = f"{rng.randrange(10_000)}.{rng.randrange(1, 100):02d}"
            kind, out = rng.choice(["expense", "expense", "refund"]), rng.random() < 0.2
            category = rng.choice(["Art", "Music", "Tools"])
            self.expense(amount, category, kind=kind, excluded=out)
            signed = Decimal(amount) * (-1 if kind == "refund" else 1)
            if out:
                excluded += signed
            else:
                spent += signed
                by_category[category] = by_category.get(category, Decimal(0)) + signed
        s = self.summary()
        self.assertEqual((s["spent"]["text"], s["excluded"]["text"]), (f"{spent:.2f}", f"{excluded:.2f}"))
        self.assertEqual(s["expenses"]["minor"] - s["refunds"]["minor"], s["spent"]["minor"])
        self.assertEqual(
            {x["category"]: x["spent"]["text"] for x in s["categories"]},
            {k: f"{v:.2f}" for k, v in by_category.items()},
        )
        listed = self.all_items(f"{self.url}/expenses", limit=40, excluded=False)
        self.assertEqual(sum(e["amount_minor"] for e in listed), s["spent"]["minor"])
        self.assertEqual(len(listed), s["entries"])

    def test_nothing_is_assumed_without_a_chosen_budget(self):
        self.ok(self.set_budget(budget_min="100", budget_max="200"))
        self.expense("30")
        self.assertEqual(
            self.totals("budget", "budget_min", "budget_max", "unallocated", "remaining", "spent"),
            [None, "100.00", "200.00", None, None, "30.00"],
        )

    def test_overspending_shows_as_negative(self):
        self.ok(self.set_budget(budget="10"))
        self.allocate("Art", "20")
        self.expense("25.01")
        self.assertEqual(self.totals("remaining", "unallocated"), ["-15.01", "-10.00"])
        self.assertEqual(self.summary()["categories"][0]["remaining"]["text"], "-5.01")

    def test_categories_match_whatever_their_capitals(self):
        self.allocate("Käse", "10")
        self.expense("1", "KÄSE")
        self.expense("2", "  käse ")
        self.assertEqual(
            [(x["category"], x["spent"]["text"]) for x in self.summary()["categories"]], [("Käse", "3.00")]
        )

    def test_the_largest_amounts_still_add_up(self):
        for _ in range(3):
            self.expense("100000000000")
        self.assertEqual(self.totals("spent"), ["300000000000.00"])


class ScenarioTests(BudgetCase):
    def setUp(self):
        super().setUp()
        self.ok(self.set_budget(budget="1000"))
        self.allocate("Art", "600")
        self.allocate("Music", "100")
        self.expense("250.50")
        self.expense("130", "Music")
        self.expense("40", "Legal")
        self.expense("500", excluded=True)

    def post_scenario(self, *costs, **body):
        found = [{"category": c, "amount": a} for c, a in costs]
        return self.c.post(f"{self.url}/budget/scenario", json={"currency": "USD", "costs": found, **body})

    def scenario(self, *costs, **body):
        return self.ok(self.post_scenario(*costs, **body))

    def figures(self, x):
        return [x[k] and x[k]["text"] for k in ("budget", "spent", "remaining", "free")]

    def test_an_empty_scenario_is_the_budget_as_it_is(self):
        s = self.scenario()
        # Free: 1000 less 600 for Art, 130 for Music (over its 100) and 40 for Legal.
        self.assertEqual(self.figures(s["now"]), ["1000.00", "420.50", "579.50", "230.00"])
        self.assertEqual((s["then"], s["costs"]["text"], s["categories"]), (s["now"], "0.00", []))
        self.assertEqual(s["now"]["remaining"], self.summary()["remaining"])

    def test_a_cost_within_its_allocation_uses_what_was_already_planned(self):
        s = self.scenario(("art", "300"))
        self.assertEqual(self.figures(s["then"]), ["1000.00", "720.50", "279.50", "230.00"])
        s = self.scenario(("art", "300"), ("ART", "49.51"))
        self.assertEqual(self.figures(s["then"]), ["1000.00", "770.01", "229.99", "229.99"])
        (c,) = s["categories"]
        self.assertEqual(
            [c["category"], c["spent_now"]["text"], c["spent_then"]["text"], c["remaining_then"]["text"]],
            ["Art", "250.50", "600.01", "-0.01"],
        )

    def test_another_budget_and_a_new_category(self):
        s = self.scenario(("Travel", "100"), budget="500")
        self.assertEqual(self.figures(s["now"])[0], "1000.00")
        self.assertEqual(self.figures(s["then"]), ["500.00", "520.50", "-20.50", "-370.00"])
        self.assertEqual((s["categories"][0]["category"], s["categories"][0]["remaining_then"]), ("Travel", None))

    def test_without_a_budget_only_the_spending_is_known(self):
        self.ok(self.set_budget(budget=None))
        s = self.scenario(("Art", "1"))
        self.assertEqual(self.figures(s["then"]), [None, "421.50", None, None])
        self.assertEqual(self.figures(self.scenario(budget="600")["then"])[2], "179.50")

    def test_nothing_is_saved(self):
        def state():
            with repository.db() as c:
                return [tuple(r) for t in self.tables(c) for r in c.execute(f"SELECT * FROM {t}")]

        before = state()
        self.scenario(("Art", "300"), ("New", "5"), budget="1")
        self.assertEqual(state(), before)

    def tables(self, c):
        return [r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY 1")]

    def test_refusals_name_the_field(self):
        self.refused(self.post_scenario(("Art", "1"), ("Art", "1,5")), "costs.1.amount")
        self.refused(self.post_scenario(("Art", "0")), "costs.0.amount")
        self.refused(self.post_scenario((" ", "1")), "costs.0.category")
        self.refused(self.post_scenario(budget="-1"), "budget")
        self.refused(self.post_scenario(*[("Art", "1")] * 51), "costs")
        self.refused(self.post_scenario(currency="JPY"), "currency", 409)
        other = f"/api/v1/projects/{self.project('Other')}/budget/scenario"
        self.assertEqual(self.ok(self.c.post(other, json={"currency": "USD"}))["now"]["spent"]["minor"], 0)
        self.assertEqual(self.c.post("/api/v1/projects/x/budget/scenario", json={"currency": "USD"}).status_code, 404)


class BudgetTests(BudgetCase):
    def test_set_change_and_clear(self):
        self.ok(self.set_budget(budget="500", budget_min="100", budget_max="900"))
        self.ok(self.set_budget(budget="650.25"))
        self.assertEqual(self.totals("budget", "budget_min", "budget_max"), ["650.25", "100.00", "900.00"])
        self.ok(self.set_budget(budget=None, budget_min="", budget_max=None))
        self.assertEqual(self.totals("budget", "budget_min", "budget_max"), [None, None, None])
        self.assertEqual(
            self.audited("budget.changed")[1],
            {"currency": "USD", "before": {"budget_minor": 50000}, "after": {"budget_minor": 65025}},
        )

    def test_refusals_change_nothing(self):
        self.ok(self.set_budget(budget_min="100"))
        self.refused(self.set_budget(budget_max="99.99"), "budget_min")
        self.refused(self.set_budget(budget="-1"), "budget")
        self.refused(self.set_budget(budget=5), "budget")  # a JSON number may already be rounded
        self.assertEqual(self.c.patch(f"{self.url}/budget", json={"revision": 1, "budget": "5"}).status_code, 409)
        self.assertEqual(self.totals("budget", "budget_min", "budget_max"), [None, "100.00", None])
        self.assertEqual(len(self.audited("budget.changed")), 1)

    def test_the_currency_can_change_once_the_budget_is_cleared(self):
        change = lambda: self.c.patch(  # noqa: E731
            self.url, json={"revision": self.ok(self.c.get(self.url))["revision"], "currency": "JPY"}
        )
        self.ok(self.set_budget(budget="500"))
        self.refused(change(), "currency", 409)
        self.ok(self.set_budget(budget=None))
        self.ok(change())
        self.refused(self.set_budget(budget="5.5"), "budget")
        self.ok(self.set_budget(budget="500"))
        self.assertEqual(self.summary()["budget"], {"minor": 500, "text": "500"})


class AllocationTests(BudgetCase):
    def test_one_allocation_per_category(self):
        art = self.allocate("Art", "10")
        music = self.allocate("Music", "20")
        self.refused(self.post_allocation("ART", "5"), "category")
        url = f"{self.url}/allocations"
        self.refused(self.c.patch(f"{url}/{music}", json={"revision": 1, "category": "art"}), "category")
        self.ok(self.c.patch(f"{url}/{art}", json={"revision": 1, "category": "art"}))  # its own name
        self.ok(self.c.delete(f"{url}/{art}", params={"revision": 2}))
        self.allocate("Art", "30")
        self.assertEqual(self.totals("allocated"), ["50.00"])

    def test_simultaneous_requests_cannot_allocate_twice(self):
        with ThreadPoolExecutor(8) as pool:
            codes = list(pool.map(lambda _: self.post_allocation("Art", "10").status_code, range(8)))
        self.assertEqual(sorted(codes), [201] + [422] * 7)
        self.assertEqual(self.totals("allocated"), ["10.00"])

    def test_edit_and_archive(self):
        i = self.allocate("Art", "10")
        self.expense("4")
        url = f"{self.url}/allocations/{i}"
        self.ok(self.c.patch(url, json={"revision": 1, "amount": "12.34", "currency": "USD"}))
        self.assertEqual(self.audited("allocation.amount_changed"), [{"before": 1000, "after": 1234}])
        self.assertEqual(self.c.patch(url, json={"revision": 1, "category": "X"}).status_code, 409)
        self.assertEqual(self.c.delete(url, params={"revision": 1}).status_code, 409)
        self.ok(self.c.delete(url, params={"revision": 2}))
        self.assertEqual(self.c.delete(url, params={"revision": 3}).status_code, 404)
        self.assertEqual(self.totals("allocated", "spent"), ["0.00", "4.00"], "the expense still counts")


class ExpenseTests(BudgetCase):
    def test_a_refund_is_stored_negative_and_shown_without_a_sign(self):
        e = self.get_expense(self.expense("12.30", kind="refund", vendor="Shop", purpose="Returned"))
        self.assertEqual((e["kind"], e["amount"], e["amount_minor"]), ("refund", "12.30", -1230))
        self.assertEqual((e["vendor"], e["purpose"], e["excluded"]), ("Shop", "Returned", False))

    def test_partial_edits_keep_everything_else(self):
        i = self.expense(
            "12.30", kind="refund", original_currency="JPY", original_amount="1800", conversion_note="Bank rate"
        )
        before = self.get_expense(i)
        self.ok(self.patch_expense(i, vendor="Shop"))
        self.ok(self.patch_expense(i, 2, amount="15", currency="USD"))
        after = self.get_expense(i)
        changed = {k for k in after if after[k] != before[k]} - {"updated_at"}
        self.assertEqual(changed, {"vendor", "amount", "amount_minor", "revision"})
        self.assertEqual(after["amount_minor"], -1500, "still a refund")
        self.ok(self.patch_expense(i, 3, kind="expense", excluded=True))
        self.assertEqual(self.get_expense(i)["amount_minor"], 1500)
        self.assertEqual(
            self.audited("expense.amount_changed"),
            [
                {"before": {"amount_minor": -1230}, "after": {"amount_minor": -1500}},
                {"before": {"amount_minor": -1500, "excluded": 0}, "after": {"amount_minor": 1500, "excluded": 1}},
            ],
        )
        with repository.db() as c:
            self.assertEqual(c.execute("SELECT original_amount_minor FROM expenses").fetchone()[0], 1800)

    def test_invalid_expenses_are_refused(self):
        for field, body in (
            ("amount", {"amount": "0"}),
            ("amount", {"amount": "-5"}),
            ("amount", {"amount": "1.005"}),
            ("amount", {"amount": 5}),
            ("date", {"date": "2031-02-30"}),
            ("date", {"date": ""}),
            ("category", {"category": "  "}),
            ("kind", {"kind": "gift"}),
            ("excluded", {"excluded": 1}),
            ("currency", {"currency": "usd"}),
        ):
            with self.subTest(body=body):
                self.refused(self.post_expense(**{"amount": "10", **body}), field)
        self.assertEqual(self.db_count("expenses"), 0)

    def test_a_foreign_expense_needs_both_amounts_and_is_never_converted(self):
        self.refused(self.post_expense(original_currency="EUR"), "original_amount")
        self.refused(self.post_expense(original_amount="5"), "original_currency")
        self.refused(self.post_expense(original_currency="USD", original_amount="5"), "original_currency")
        self.refused(self.post_expense(original_currency="XAU", original_amount="5"), "original_currency")
        self.refused(self.post_expense(original_currency="JPY", original_amount="5.5"), "original_amount")
        self.refused(self.post_expense(original_currency="JPY", original_amount="0"), "original_amount")
        self.refused(self.post_expense(conversion_note="Bank rate"), "conversion_note")
        e = self.get_expense(self.expense("11.02", original_currency="KWD", original_amount="3.4"))
        self.assertEqual((e["amount"], e["original_currency"], e["original_amount"]), ("11.02", "KWD", "3.400"))
        self.assertEqual(self.totals("spent"), ["11.02"])
        self.refused(self.patch_expense(e["id"], original_currency=None), "original_currency")
        self.ok(self.patch_expense(e["id"], original_currency=None, original_amount=None))

    def test_an_amount_entered_for_another_currency_is_refused(self):
        """A form that was open while another tab changed the project's currency must not save 100 USD as 100 JPY."""
        zero = self.allocate("Art", "0")
        self.ok(self.c.patch(self.url, json={"revision": 1, "currency": "JPY"}))
        self.assertIn("JPY", self.refused(self.post_expense("100"), "currency", 409))
        self.refused(self.post_allocation("Music", "100"), "currency", 409)
        url = f"{self.url}/allocations/{zero}"
        self.refused(self.c.patch(url, json={"revision": 1, "amount": "9", "currency": "USD"}), "currency", 409)
        self.refused(self.c.patch(url, json={"revision": 1, "amount": "9"}), "currency")
        self.ok(self.c.patch(url, json={"revision": 1, "category": "Design"}))

    def test_list_order_search_and_filter(self):
        self.expense("1", date="2031-05-02", vendor="first")
        self.expense("2", date="1950-12-31", vendor="oldest")
        self.expense("3", date="2031-05-02", vendor="second", purpose="ÜBUNG")
        self.expense("4", date="2031-06-01", vendor="newest", excluded=True)
        vendors = lambda **q: [e["vendor"] for e in self.all_items(f"{self.url}/expenses", limit=1, **q)]  # noqa: E731
        self.assertEqual(vendors(), ["newest", "second", "first", "oldest"])
        self.assertEqual(vendors(q="übung"), ["second"])
        self.assertEqual(vendors(q="ART", excluded=True), ["newest"])
        self.assertEqual(vendors(excluded=False), ["second", "first", "oldest"])

    def test_archived_expenses_stop_counting_and_stay_in_the_export(self):
        i = self.expense("5")
        url = f"{self.url}/expenses/{i}"
        self.ok(self.c.delete(url, params={"revision": 1}))
        self.assertEqual(self.c.get(url).status_code, 404)
        self.assertEqual(self.patch_expense(i, 2, vendor="x").status_code, 404)
        self.assertEqual(self.totals("spent"), ["0.00"])
        self.assertEqual(self.audited("expense.archived"), [{"amount_minor": 500}])
        tables = self.ok(self.c.get(f"/api/v1/exports/{self.p}"))["tables"]
        self.assertEqual([x["id"] for x in tables["expenses"]], [i])


class IsolationTests(BudgetCase):
    def test_projects_never_mix(self):
        e, a = self.expense("5"), self.allocate("Art", "7")
        other = f"/api/v1/projects/{self.project('Other')}"
        for r in (
            self.c.get(f"{other}/expenses/{e}"),
            self.c.patch(f"{other}/expenses/{e}", json={"revision": 1, "vendor": "x"}),
            self.c.delete(f"{other}/expenses/{e}", params={"revision": 1}),
            self.c.patch(f"{other}/allocations/{a}", json={"revision": 1, "category": "x"}),
            self.c.delete(f"{other}/allocations/{a}", params={"revision": 1}),
        ):
            self.assertEqual(r.status_code, 404, r.text)
        s = self.ok(self.c.get(f"{other}/budget"))
        self.assertEqual((s["spent"]["minor"], s["allocated"]["minor"], s["categories"]), (0, 0, []))
        self.assertEqual(self.ok(self.c.get(f"{other}/expenses"))["total"], 0)
        self.assertEqual(self.totals("spent", "allocated"), ["5.00", "7.00"])

    def test_archived_and_unknown_projects_refuse(self):
        self.ok(self.c.post(f"{self.url}/archive", json={"revision": 1}))
        for url in (self.url, "/api/v1/projects/nope"):
            body = {"date": "2031-05-01", "category": "Art", "amount": "1", "currency": "USD"}
            self.assertEqual(self.c.post(f"{url}/expenses", json=body).status_code, 404)
            self.assertEqual(self.c.patch(f"{url}/budget", json={"revision": 2, "budget": "1"}).status_code, 404)
            for path in ("budget", "expenses"):
                self.assertEqual(self.c.get(f"{url}/{path}").status_code, 404)

    def test_a_backup_and_restore_keep_every_amount(self):
        self.ok(self.set_budget(budget="1000"))
        self.allocate("Art", "600")
        self.expense("12.30", kind="refund", excluded=True)
        before = self.summary()
        name = self.ok(self.c.post("/api/v1/backups", json={}), 201)["filename"]
        self.expense("99")
        staged = self.ok(self.c.post("/api/v1/restore/preview", json={"filename": name}))["restore_id"]
        self.ok(self.c.post("/api/v1/restore/commit", json={"restore_id": staged, "confirm": "RESTORE"}))
        self.assertEqual(self.summary(), before)
