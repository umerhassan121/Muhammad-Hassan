from django.test import TestCase

from app.ledger import auto_setup
from app.models import PostingRule


class LedgerAutoSetupTests(TestCase):
    def test_creates_mapping_and_is_safe_twice(self):
        PostingRule.objects.all().delete()
        auto_setup.run()
        count = PostingRule.objects.count()
        auto_setup.run()
        self.assertGreater(count, 0)
        self.assertEqual(PostingRule.objects.count(), count)
