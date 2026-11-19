from django.urls import path

from . import views

app_name = "compliance"

urlpatterns = [
    path("conformite/", views.hub, name="hub"),
    path("conformite/listes/", views.lists, name="lists"),
    path("conformite/listes/<int:pk>/", views.list_detail, name="list_detail"),
    path("navires/<int:pk>/certificats/", views.certificate, name="certificate"),
    path("escales/<int:pk>/conformite/", views.call_action, name="call_action"),
]
