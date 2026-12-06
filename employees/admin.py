from django import forms
from django.contrib import admin
from django.forms.models import BaseInlineFormSet

from .models import (
    Employee,
    EmployeeImage,
    EmployeeSkill,
    Skill,
    validate_adjacent_workplaces,
)


class EmployeeAdminForm(forms.ModelForm):
    last_name = forms.CharField(label="Фамилия", max_length=150, required=False)
    first_name = forms.CharField(label="Имя", max_length=150, required=False)

    class Meta:
        model = Employee
        fields = (
            "user",
            "last_name",
            "first_name",
            "middle_name",
            "gender",
            "hire_date",
            "description",
            "workplace",
        )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance and self.instance.pk and self.instance.user:
            self.fields["last_name"].initial = self.instance.user.last_name
            self.fields["first_name"].initial = self.instance.user.first_name


class EmployeeSkillInlineFormSet(BaseInlineFormSet):
    def clean(self):
        super().clean()
        if any(self.errors):
            return

        skill_names = []
        for form in self.forms:
            if not form.cleaned_data or form.cleaned_data.get("DELETE", False):
                continue
            skill = form.cleaned_data.get("skill")
            if skill:
                skill_names.append(skill.name)

        if self.instance and self.instance.workplace:
            validate_adjacent_workplaces(
                self.instance, self.instance.workplace, skill_names=skill_names
            )


class EmployeeSkillInline(admin.TabularInline):
    model = EmployeeSkill
    formset = EmployeeSkillInlineFormSet
    extra = 1


class EmployeeImageInline(admin.TabularInline):
    model = EmployeeImage
    extra = 1


@admin.register(Skill)
class SkillAdmin(admin.ModelAdmin):
    list_display = ("name",)
    search_fields = ("name",)


@admin.register(Employee)
class EmployeeAdmin(admin.ModelAdmin):
    form = EmployeeAdminForm
    list_display = ("__str__", "gender", "hire_date", "workplace")
    list_filter = ("gender", "hire_date")
    search_fields = ("user__first_name", "user__last_name", "middle_name")
    inlines = [EmployeeSkillInline, EmployeeImageInline]

    def save_model(self, request, obj, form, change):
        super().save_model(request, obj, form, change)
        if obj.user:
            obj.user.last_name = form.cleaned_data.get("last_name", "")
            obj.user.first_name = form.cleaned_data.get("first_name", "")
            obj.user.save()
