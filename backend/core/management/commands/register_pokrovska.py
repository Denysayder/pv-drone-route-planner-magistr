"""Register Pokrovska SPP and link its planning profile."""
from django.contrib.gis.geos import Point
from django.core.management.base import BaseCommand
from django.db import transaction

from core.drone_catalog import install_m3t
from core.models import Plant, PlantGeometryVersion


class Command(BaseCommand):
    help = "Register Pokrovska SPP (Ukraine) with a public map location and planning catalog."

    @transaction.atomic
    def handle(self, *args, **options):
        plant, created = Plant.objects.get_or_create(
            code="POKROVSKA-UA",
            defaults={
                "name": "Покровська СЕС (Україна)",
                "timezone": "Europe/Kyiv",
                "location": Point(34.158, 47.671, srid=4326),
                "provenance": (
                    "Pokrovska solar power plant, Dnipropetrovsk region, Ukraine; "
                    "240 MW AC commissioned in 2019. "
                    "https://dtek.com/en/media-center/news/proekt-evropeyskogo-masshtabu-dtek-zapustiv-pokrovsku-ses-potuzhnistyu-240-mvt/ "
                    "Approximate public map location (47.671 N, 34.158 E): "
                    "https://de.wikipedia.org/wiki/Solarkraftwerk_Pokrow . "
                    "Sources checked 2026-11-03. Location is for map navigation; "
                    "survey boundaries, takeoffs and obstacles have not been supplied. "
                    "The linked planning catalog is an application configuration, not a claim about the operator's equipment or contract."
                ),
            },
        )
        plant.drones.add(install_m3t())
        demo = Plant.objects.filter(code='DOGGER', location__isnull=True, active=True).first()
        if demo and not PlantGeometryVersion.objects.filter(plant=demo).exists():
            demo.active = False
            demo.save(update_fields=['active'])
            self.stdout.write('Archived unconfigured Dogger demo for new analyses; historical records retained.')
        self.stdout.write(self.style.SUCCESS(
            f"{'Registered' if created else 'Already registered'}: {plant.name}\n"
            f"http://localhost:8080/#/?plant={plant.id}"
        ))
