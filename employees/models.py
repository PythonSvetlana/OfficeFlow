from django.db import models
from workplaces.models import Workplace


class Employee(models.Model):
    full_name = models.CharField("ФИО сотрудника", max_length=150)
    position = models.CharField("Должность", max_length=100)
    department = models.CharField("Отдел", max_length=100)
    workplace = models.OneToOneField(
        Workplace,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        verbose_name="Рабочее место",
    )

    class Meta:
        verbose_name = "Сотрудник"
        verbose_name_plural = "Сотрудники"

    def __str__(self):
        return f"{self.full_name} — {self.position}"

