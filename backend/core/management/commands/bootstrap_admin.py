from getpass import getpass
from django.core.management.base import BaseCommand, CommandError
from django.core.validators import validate_email
from django.db import transaction
from core.models import User
from core.api import admin_lock
from core.serializers import password_check

class Command(BaseCommand):
    help = "Create the first ADMIN interactively. No password arguments or environment defaults."
    def handle(self, *args, **options):
        email = input("Email: ").strip().lower()
        validate_email(email)
        name = input("Name: ").strip()
        if not name or len(name) > 150:
            raise CommandError("Name must contain 1–150 characters")
        password = getpass("Password (15–128 characters): ")
        if password != getpass("Confirm password: "):
            raise CommandError("Passwords differ")
        password_check(password, User(email=email, name=name))
        with transaction.atomic():
            admin_lock()
            if User.objects.filter(role="ADMIN", is_active=True).exists():
                raise CommandError("An active ADMIN already exists; use the Users page.")
            if User.objects.filter(email=email).exists():
                raise CommandError("Email already exists; use recover_user.")
            User.objects.create_user(email, password, name=name, role="ADMIN")
        self.stdout.write("Administrator created.")
