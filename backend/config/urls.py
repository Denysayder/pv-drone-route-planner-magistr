from django.urls import path
from core import views as v
urlpatterns = [
    path("api/health", v.health), path("api/ready", v.ready),
    path("api/auth/csrf", v.CsrfView.as_view()), path("api/auth/register", v.RegisterView.as_view()),
    path("api/auth/login", v.LoginView.as_view()), path("api/auth/me", v.MeView.as_view()),
    path("api/auth/logout", v.LogoutView.as_view()), path("api/auth/change-password", v.ChangePasswordView.as_view()),
    path("api/users", v.UsersView.as_view()), path("api/users/<uuid:pk>", v.UserView.as_view()),
    path("api/plants", v.PlantsView.as_view()), path("api/plants/<uuid:plant_id>/analyses", v.AnalysesView.as_view()),
    path("api/analyses", v.AnalysesView.as_view()), path("api/analyses/<uuid:pk>", v.AnalysisView.as_view()),
]
handler404 = "core.views.not_found"

from core import campaigns as c, imports as i
urlpatterns += [
    path("api/plants/<uuid:plant_id>/template", c.TemplateView.as_view()),
    path("api/geometry/validate", c.GeometryValidationView.as_view()),
    path("api/analyses/<uuid:analysis_id>/campaigns", c.CampaignsView.as_view()),
    path("api/analyses/<uuid:analysis_id>/campaigns/<uuid:pk>", c.CampaignView.as_view()),
    path("api/jobs/<uuid:pk>", c.JobView.as_view()),
    path("api/analyses/<uuid:analysis_id>/kml-preview", i.KmlPreviewView.as_view()),
    path("api/geocode", i.GeocodeView.as_view()),
]
urlpatterns += [
    path("api/analyses/<uuid:analysis_id>/campaigns/<uuid:pk>/actions/<str:operation>", c.CampaignOperationView.as_view()),
    path("api/analyses/<uuid:analysis_id>/campaigns/<uuid:pk>/routes/<uuid:route_id>", c.RouteView.as_view()),
    path("api/analyses/<uuid:analysis_id>/campaigns/<uuid:pk>/revisions/<int:revision>/routes/<uuid:route_id>/export", c.ExportView.as_view()),
    path("api/analyses/<uuid:analysis_id>/campaigns/<uuid:pk>/revisions/<int:revision>/routes/<uuid:route_id>/simulation", c.RouteSimulationView.as_view()),
]
urlpatterns += [path("api/analyses/<uuid:analysis_id>/campaigns/<uuid:pk>/revisions/<int:revision>/print", c.PrintView.as_view())]

urlpatterns += [path("api/analyses/<uuid:analysis_id>/auto-campaign", c.AutoCampaignView.as_view())]

from core import weather as w
urlpatterns += [
    path("api/plants/<uuid:plant_id>/mounting", w.MountingView.as_view()),
    path("api/plants/<uuid:plant_id>/flight-time-planner", w.FlightTimePlannerView.as_view()),
]
