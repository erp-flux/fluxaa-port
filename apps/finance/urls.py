from django.urls import path

from . import views

app_name = "finance"

urlpatterns = [
    path("finances/", views.hub, name="hub"),
    path("finances/bareme/", views.tariff, name="tariff"),
    path("escales/<int:pk>/proforma/", views.proforma, name="proforma"),
    path("escales/<int:pk>/compte/", views.account, name="account"),
    path("escales/<int:pk>/compte/piece/<int:line_id>/", views.voucher, name="voucher"),
    path("escales/<int:pk>/staries/", views.laytime_view, name="laytime"),
]
