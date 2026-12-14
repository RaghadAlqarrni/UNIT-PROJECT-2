from decimal import Decimal

from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import get_resolver
from django.urls.resolvers import URLPattern, URLResolver

from accounts.models import BusinessProfile, InvestorProfile

PASSWORD = "pass-12345-ok"


class NoServerErrorsTests(TestCase):
    """Every page, with sample ids, as a visitor, an investor and a founder: none may crash."""

    def setUp(self):
        founder = User.objects.create_user("founder", "f@ex.com", PASSWORD)
        self.project = BusinessProfile.objects.create(
            user=founder, project_name="P", description="D", funding_required=Decimal("1000"),
            status="open", is_approved=True)
        investor = User.objects.create_user("inv", "i@ex.com", PASSWORD)
        InvestorProfile.objects.create(user=investor)

    def _paths(self):
        ids = {"project_id": self.project.id, "kind": "business_plan", "uidb64": "x", "token": "y"}
        out = []

        def walk(resolver, prefix=""):
            for p in resolver.url_patterns:
                route = prefix + str(p.pattern)
                if isinstance(p, URLResolver):
                    if not route.startswith(("admin/", "media", "^media")):
                        walk(p, route)
                elif isinstance(p, URLPattern) and "logout" not in route:
                    path = "/" + route
                    for key, value in ids.items():
                        path = path.replace(f"<int:{key}>", str(value)).replace(f"<str:{key}>", str(value)).replace(f"<{key}>", str(value))
                    if "<" not in path and "^" not in path:
                        out.append(path)
        walk(get_resolver())
        return out

    def test_no_page_returns_500(self):
        paths = self._paths()
        self.assertGreater(len(paths), 15)
        for who in (None, "inv", "founder"):
            self.client.logout()
            if who:
                self.client.login(username=who, password=PASSWORD)
            for path in paths:
                with self.subTest(user=who or "visitor", path=path):
                    self.assertLess(self.client.get(path).status_code, 500)
