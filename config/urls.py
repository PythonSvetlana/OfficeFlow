"""
URL configuration for config project.
"""

from django.contrib import admin
from django.urls import path

from employees.views import index

urlpatterns = [
    path("admin/", admin.site.urls),
    path("", index, name="home"),
]

