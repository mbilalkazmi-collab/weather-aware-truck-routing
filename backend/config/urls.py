from django.urls import include, path

from routing.views import spa_index

urlpatterns = [
    path("api/", include("routing.urls")),
    path("", spa_index),
]
