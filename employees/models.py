import os

from ckeditor.fields import RichTextField
from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models.signals import post_delete
from django.dispatch import receiver
from django.utils import timezone

from workplaces.models import Workplace

TESTER_KEYWORDS = ("тестиров", "qa", "quality assurance")
DEVELOPER_KEYWORDS = (
    "разработ",
    "бекенд",
    "бэкенд",
    "фронтенд",
    "backend",
    "frontend",
    "fullstack",
    "фуллстек",
    "программист",
)


def _has_role_keyword(skill_names, keywords):
    return any(
        any(keyword in name.lower() for keyword in keywords) for name in skill_names
    )


def validate_adjacent_workplaces(employee, workplace, skill_names=None):
    """Запрещает размещение тестировщиков и разработчиков за соседними столами."""
    if not workplace:
        return

    if skill_names is None:
        if not employee or not employee.pk:
            return
        skill_names = list(employee.skills.values_list("name", flat=True))

    current_is_tester = _has_role_keyword(skill_names, TESTER_KEYWORDS)
    current_is_dev = _has_role_keyword(skill_names, DEVELOPER_KEYWORDS)

    if not (current_is_tester or current_is_dev):
        return

    desk_num = workplace.desk_number
    adjacent_desks = [desk_num - 1, desk_num + 1]

    neighbors = (
        Employee.objects.filter(workplace__desk_number__in=adjacent_desks)
        .exclude(pk=employee.pk if employee else None)
        .select_related("workplace")
        .prefetch_related("skills")
    )

    for neighbor in neighbors:
        neighbor_skills = [skill.name for skill in neighbor.skills.all()]
        neighbor_desk = neighbor.workplace.desk_number

        if current_is_tester and _has_role_keyword(neighbor_skills, DEVELOPER_KEYWORDS):
            raise ValidationError(
                f"Нельзя назначить стол №{desk_num} тестировщику: "
                f"за соседним столом №{neighbor_desk} работает разработчик ({neighbor})."
            )

        if current_is_dev and _has_role_keyword(neighbor_skills, TESTER_KEYWORDS):
            raise ValidationError(
                f"Нельзя назначить стол №{desk_num} разработчику: "
                f"за соседним столом №{neighbor_desk} работает тестировщик ({neighbor})."
            )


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
    hire_date = models.DateField(
        "Дата приёма на работу",
        default=timezone.localdate,
    )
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

    @property
    def work_experience_days(self):
        if not self.hire_date:
            return 0
        delta = timezone.localdate() - self.hire_date
        return max(delta.days, 0)

    @property
    def main_image(self):
        return self.images.first()

    def clean(self):
        super().clean()
        validate_adjacent_workplaces(self, self.workplace)

    def save(self, *args, **kwargs):
        self.full_clean()
        super().save(*args, **kwargs)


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

    def clean(self):
        super().clean()
        if self.employee_id and self.skill_id and self.employee.workplace:
            existing_skills = list(
                self.employee.skills.exclude(pk=self.skill_id).values_list(
                    "name", flat=True
                )
            )
            existing_skills.append(self.skill.name)
            validate_adjacent_workplaces(
                self.employee, self.employee.workplace, skill_names=existing_skills
            )

    def save(self, *args, **kwargs):
        self.full_clean()
        super().save(*args, **kwargs)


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
