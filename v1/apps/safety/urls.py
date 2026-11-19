from django.urls import path

from . import views

app_name = "safety"

urlpatterns = [
    path("", views.hub, name="hub"),
    path("incidents/", views.incident_list, name="incident_list"),
    path("incidents/nouveau/", views.incident_new, name="incident_new"),
    path("incidents/<int:pk>/", views.incident_detail, name="incident_detail"),
    path("activites/", views.activity_list, name="activity_list"),
    path("activites/nouvelle/", views.activity_new, name="activity_new"),
    path("activites/types/", views.activity_types, name="activity_types"),
    path("activites/<int:pk>/", views.activity_detail, name="activity_detail"),
    path("activites/<int:pk>/invitation.ics", views.activity_ics, name="activity_ics"),
    path("actions/", views.action_list, name="action_list"),
]
