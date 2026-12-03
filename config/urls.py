from django.contrib import admin
from django.urls import include, path

handler403 = "planner.views.error_403"
handler404 = "planner.views.error_404"
handler500 = "planner.views.error_500"

urlpatterns = [path("admin/", admin.site.urls), path("", include("planner.urls"))]
