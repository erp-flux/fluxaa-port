from django.urls import path

from . import views

app_name = "terminal"

urlpatterns = [
    path("terminal/controles/", views.checks, name="checks"),
    path("escales/<int:pk>/parcelles/", views.parcels, name="parcels"),
]
