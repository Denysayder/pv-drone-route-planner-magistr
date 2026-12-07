from django.core.management.base import BaseCommand
from core.drone_catalog import install_m3t

class Command(BaseCommand):
    help = 'Install the sourced DJI Mavic 3T thermal planning profile without changing saved snapshots.'
    def handle(self, *args, **options):
        drone = install_m3t()
        self.stdout.write(f'DJI Mavic 3T thermal profile ready (version {drone.version}). Historical snapshots retained.')
