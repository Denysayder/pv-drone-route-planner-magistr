from django.conf import settings
from django.core.management import call_command
from django.core.management.base import BaseCommand

from core.models import Plant


class Command(BaseCommand):
    help = "Register the default station on an empty installation."

    def handle(self, *args, **options):
        if settings.DEFAULT_PLANT_CODE == "POKROVSKA-UA" and not Plant.objects.exists():
            call_command("register_pokrovska", stdout=self.stdout)
