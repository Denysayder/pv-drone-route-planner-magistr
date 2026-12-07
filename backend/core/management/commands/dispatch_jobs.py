import time
from django.core.management.base import BaseCommand
from django.db import close_old_connections
from core.planning import dispatch_pending
class Command(BaseCommand):
    help = 'Retry durable jobs after broker recovery; --loop runs an independent DB dispatcher.'
    def add_arguments(self, parser):
        parser.add_argument('--loop', action='store_true')
    def handle(self, *args, **kwargs):
        while True:
            try:
                dispatch_pending()
            except Exception as exc:
                self.stderr.write(type(exc).__name__ + ': dispatcher will retry')
                if not kwargs['loop']: raise
            finally:
                close_old_connections()
            if not kwargs['loop']: return
            time.sleep(5)
