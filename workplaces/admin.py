from django.contrib import admin

from .models import Workplace


@admin.register(Workplace)
class WorkplaceAdmin(admin.ModelAdmin):
    list_display = ("number", "room", "is_occupied")
    list_filter = ("is_occupied", "room")
    search_fields = ("desk_number", "additional_info")

