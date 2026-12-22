"""notify_admins / _notify ka `email` switch: bell hamesha bane, email sirf jab manga jaye."""
from unittest import mock

from django.contrib.auth.models import User
from django.test import TestCase

from app.customer import store_orders
from app.models import Notification

SENDER = 'app.utils.email_helper.send_notification_email'


class NotifyEmailSwitchTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_superuser('boss', 'boss@x.com', 'x')

    def test_email_false_makes_bell_only(self):
        with mock.patch(SENDER) as send:
            store_orders.notify_admins('Naya order', 'msg', email=False)
        self.assertEqual(Notification.objects.filter(user=self.admin, title='Naya order').count(), 1)
        send.assert_not_called()

    def test_default_still_sends_email(self):
        with mock.patch(SENDER) as send:
            store_orders.notify_admins('Order cancel', 'msg')
        self.assertEqual(Notification.objects.filter(user=self.admin, title='Order cancel').count(), 1)
        send.assert_called_once()
