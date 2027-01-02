"""
Runs by itself after `manage.py migrate`:
  * creates the ledger accounts and mapping if they are missing
  * first time only (no mapping existed): books the old documents (post_ledger --backfill)
  * writes missing ledger rows for already posted journal entries
Switch off with GL_AUTO_SETUP = False. A failure is logged and never stops migrate.
"""
import logging
import sys

from django.conf import settings
from django.core.management import call_command

logger = logging.getLogger(__name__)


def run():
    from app.ledger import posting
    from app.models import PostingRule

    first_time = not PostingRule.objects.exists()
    posting.setup_defaults()
    if first_time:
        call_command('post_ledger', backfill=True)
    call_command('fix_journal_ledger', confirm=True)


def after_migrate(sender, **kwargs):
    if 'test' in sys.argv or not getattr(settings, 'GL_AUTO_SETUP', True):
        return
    try:
        run()
    except Exception:
        logger.exception('Ledger auto setup failed (run: manage.py post_ledger --setup)')
