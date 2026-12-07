from getpass import getpass
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from core.models import User
from core.api import admin_lock, revoke
from core.serializers import password_check

class Command(BaseCommand):
    help = "Service-only recovery; invalidates all sessions and requires password change."
    def add_arguments(self, parser):
        parser.add_argument("email")
        parser.add_argument("--restore-admin", action="store_true", help="Explicitly restore an active ADMIN")
    def handle(self, *args, **options):
        password = getpass("Temporary password: ")
        if password != getpass("Confirm: "):
            raise CommandError("Passwords differ")
        with transaction.atomic():
            admin_lock()
            user = User.objects.select_for_update().get(email=options["email"].strip().lower())
            password_check(password, user)
            user.set_password(password)
            user.must_change_password = True
            if options["restore_admin"]:
                user.role, user.is_active = "ADMIN", True
            revoke(user)
        self.stdout.write("Sessions revoked; password change required.")
