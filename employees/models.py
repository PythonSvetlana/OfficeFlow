
import os

from ckeditor.fields import RichTextField
from django.contrib.auth.models import User
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models.signals import post_delete
from django.dispatch import receiver

from workplaces.models import Workplace


class Skill(models.Model):
    name = models.CharField("Название навыка", max_length=100, unique=True)

    class Meta:
        verbose_name = "Навык"
        verbose_name_plural = "Навыки"

    def __str__(self):
        return self.name

    def __repr__(self):
        return f"<Skill(id={self.id}, name='{self.name}')>"


class Employee(models.Model):
    class Gender(models.TextChoices):
        MALE = "M", "Мужской"
        FEMALE = "F", "Женский"

    user = models.OneToOneField(
        User,
        on_delete=models.CASCADE,
        related_name="employee_profile",
        verbose_name="Пользователь",
    )
    middle_name = models.CharField("Отчество", max_length=150, blank=True)
    gender = models.CharField("Пол", max_length=1, choices=Gender.choices)
    skills = models.ManyToManyField(
        Skill,
        through="EmployeeSkill",
        verbose_name="Навыки",
    )
    description = RichTextField("Описание", blank=True)
    workplace = models.OneToOneField(
        Workplace,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="employee",
        verbose_name="Рабочее место",
    )

    class Meta:
        verbose_name = "Сотрудник"
        verbose_name_plural = "Сотрудники"

    def __str__(self):
        full_name = (
            f"{self.user.last_name} {self.user.first_name} {self.middle_name}".strip()
        )
        return full_name or self.user.username

    def __repr__(self):
        return f"<Employee(id={self.id}, user_id={self.user_id})>"


class EmployeeSkill(models.Model):
    employee = models.ForeignKey(
        Employee,
        on_delete=models.CASCADE,
        verbose_name="Сотрудник",
    )
    skill = models.ForeignKey(
        Skill,
        on_delete=models.CASCADE,
        verbose_name="Навык",
    )
    level = models.PositiveSmallIntegerField(
        "Уровень освоения (от 1 до 10)",
        validators=[MinValueValidator(1), MaxValueValidator(10)],
        default=1,
    )

    class Meta:
        verbose_name = "Навык сотрудника"
        verbose_name_plural = "Навыки сотрудника"
        unique_together = ("employee", "skill")

    def __str__(self):
        return f"{self.skill.name} - {self.level}/10"

    def __repr__(self):
        return (
            f"<EmployeeSkill(id={self.id}, employee_id={self.employee_id}, "
            f"skill_id={self.skill_id}, level={self.level})>"
        )


class EmployeeImage(models.Model):
    employee = models.ForeignKey(
        Employee,
        on_delete=models.CASCADE,
        related_name="images",
        verbose_name="Сотрудник",
    )
    image = models.ImageField("Изображение", upload_to="employees/gallery/")
    order = models.PositiveIntegerField("Порядковый номер", default=0)

    class Meta:
        verbose_name = "Фотография сотрудника"
        verbose_name_plural = "Галерея сотрудника"
        ordering = ["order", "id"]

    def __str__(self):
        return f"Фото #{self.order} ({self.employee})"

    def __repr__(self):
        return f"<EmployeeImage(id={self.id}, employee_id={self.employee_id}, order={self.order})>"


@receiver(post_delete, sender=EmployeeImage)
def delete_employee_image_file(sender, instance, **kwargs):
    if instance.image and os.path.isfile(instance.image.path):
        os.remove(instance.image.path)

