from django.urls import path

from . import views

app_name = "reporting"

urlpatterns = [
    path("rapports/", views.centre, name="centre"),
    path("rapports/conserves/", views.runs, name="runs"),
    path("rapports/conserves/<str:reference>/", views.run, name="run"),
    path("rapports/<slug:slug>/", views.report, name="report"),
]
