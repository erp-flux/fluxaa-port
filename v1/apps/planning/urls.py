from django.urls import path

from . import views

app_name = "planning"

urlpatterns = [
    path("port/planification/", views.plan, name="plan"),
    path("port/mouvements/", views.movements, name="movements"),
    path("port/main-courante/", views.watch, name="watch"),
    path("port/meteo/", views.weather, name="weather"),
    path("escales/<int:pk>/planification/", views.call_action, name="call_action"),
]
