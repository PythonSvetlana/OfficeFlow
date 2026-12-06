import shutil
import tempfile
from datetime import timedelta

from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from workplaces.models import Workplace

from .models import Employee, EmployeeImage, EmployeeSkill, Skill

TEMP_MEDIA_ROOT = tempfile.mkdtemp()

# Минимальный валидный GIF-файл (1x1 пиксель) для тестирования ImageField
TEST_GIF = (
    b"\x47\x49\x46\x38\x39\x61\x01\x00\x01\x00\x80\x00\x00"
    b"\x05\x04\x04\x00\x00\x00\x2c\x00\x00\x00\x00\x01\x00"
    b"\x01\x00\x00\x02\x02\x44\x01\x00\x3b"
)


@override_settings(MEDIA_ROOT=TEMP_MEDIA_ROOT)
class OfficeFlowTests(TestCase):
    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(TEMP_MEDIA_ROOT, ignore_errors=True)
        super().tearDownClass()

    def setUp(self):
        self.client = Client()
        self.auth_client = Client()

        self.viewer_user = User.objects.create_user(
            username="viewer",
            password="testpassword123",
            first_name="Иван",
            last_name="Петров",
        )
        self.auth_client.login(username="viewer", password="testpassword123")

        self.qa_skill = Skill.objects.create(name="Тестирование (QA)")
        self.dev_skill = Skill.objects.create(name="Бэкенд-разработка")
        self.design_skill = Skill.objects.create(name="UI/UX Дизайн")

        today = timezone.localdate()
        self.employees = []

        # Создание 12 сотрудников для проверки главной (4) и пагинации (10)
        for i in range(12):
            user = User.objects.create_user(
                username=f"emp_{i}",
                password="password123",
                first_name=f"Имя{i}",
                last_name=f"Фамилия{i}",
            )
            gender = (
                Employee.Gender.MALE if i % 2 == 0 else Employee.Gender.FEMALE
            )
            emp = Employee.objects.create(
                user=user,
                gender=gender,
                hire_date=today - timedelta(days=11 - i),
                description=f"Описание сотрудника {i}",
            )
            self.employees.append(emp)

        # Последний принятый сотрудник получает 3 фотографии в галерею
        self.target_employee = self.employees[-1]
        for order in range(3):
            img_file = SimpleUploadedFile(
                name=f"photo_{order}.gif",
                content=TEST_GIF,
                content_type="image/gif",
            )
            EmployeeImage.objects.create(
                employee=self.target_employee,
                image=img_file,
                order=order,
            )

    def test_public_urls_available(self):
        """Главная и список сотрудников доступны анонимным пользователям."""
        urls = [
            reverse("employees:index"),
            reverse("employees:employee_list"),
        ]
        for url in urls:
            with self.subTest(url=url):
                response = self.client.get(url)
                self.assertEqual(response.status_code, 200)

    def test_employee_detail_access_permissions(self):
        """Карточка сотрудника закрыта для анонима и открыта для вошедших."""
        detail_url = reverse(
            "employees:employee_detail",
            kwargs={"pk": self.target_employee.pk},
        )

        # Анонимный пользователь перенаправляется на страницу входа
        anon_response = self.client.get(detail_url)
        self.assertEqual(anon_response.status_code, 302)
        self.assertIn("login", anon_response.url)

        # Авторизованный пользователь получает код 200
        auth_response = self.auth_client.get(detail_url)
        self.assertEqual(auth_response.status_code, 200)

        # Несуществующий сотрудник возвращает 404 для авторизованного
        not_found_url = reverse(
            "employees:employee_detail",
            kwargs={"pk": 99999},
        )
        not_found_response = self.auth_client.get(not_found_url)
        self.assertEqual(not_found_response.status_code, 404)

    def test_index_page_context(self):
        """На главной передаётся общее число (12) и 4 последних сотрудника."""
        response = self.client.get(reverse("employees:index"))
        self.assertEqual(response.status_code, 200)
        self.assertIn("total_employees", response.context)
        self.assertIn("employees", response.context)

        self.assertEqual(response.context["total_employees"], 12)
        latest_employees = list(response.context["employees"])
        self.assertEqual(len(latest_employees), 4)

        expected_ids = [emp.pk for emp in reversed(self.employees[-4:])]
        actual_ids = [emp.pk for emp in latest_employees]
        self.assertEqual(actual_ids, expected_ids)

    def test_employee_list_pagination_context(self):
        """Список сотрудников разбивается на страницы по 10 записей."""
        list_url = reverse("employees:employee_list")

        page_1_response = self.client.get(list_url)
        self.assertEqual(page_1_response.status_code, 200)
        self.assertEqual(len(page_1_response.context["employees"]), 10)
        self.assertTrue(page_1_response.context["page_obj"].has_next())

        page_2_response = self.client.get(f"{list_url}?page=2")
        self.assertEqual(page_2_response.status_code, 200)
        self.assertEqual(len(page_2_response.context["employees"]), 2)
        self.assertFalse(page_2_response.context["page_obj"].has_next())

    def test_employee_detail_context_and_gallery_split(self):
        """В карточке передаются профиль, главное фото и остальная галерея."""
        detail_url = reverse(
            "employees:employee_detail",
            kwargs={"pk": self.target_employee.pk},
        )
        response = self.auth_client.get(detail_url)
        self.assertEqual(response.status_code, 200)

        self.assertEqual(response.context["employee"], self.target_employee)
        self.assertIsNotNone(response.context["main_image"])
        self.assertEqual(response.context["main_image"].order, 0)

        gallery_images = response.context["gallery_images"]
        self.assertEqual(len(gallery_images), 2)
        self.assertEqual([img.order for img in gallery_images], [1, 2])

    def test_adjacent_desks_validator_forbids_qa_and_dev(self):
        """Тестировщик и разработчик не могут занимать соседние столы."""
        desk_10 = Workplace.objects.create(room="101", number=10, desk_number=10)
        desk_11 = Workplace.objects.create(room="101", number=11, desk_number=11)
        desk_12 = Workplace.objects.create(room="101", number=12, desk_number=12)

        qa_emp = self.employees[0]
        dev_emp = self.employees[1]
        another_dev_emp = self.employees[2]
        neutral_emp = self.employees[3]

        # 1. Сажаем тестировщика за стол №10
        qa_emp.workplace = desk_10
        qa_emp.save()
        EmployeeSkill.objects.create(
            employee=qa_emp, skill=self.qa_skill, level=8
        )

        # 2. Пытаемся посадить разработчика за соседний стол №11
        EmployeeSkill.objects.create(
            employee=dev_emp, skill=self.dev_skill, level=9
        )
        dev_emp.workplace = desk_11
        with self.assertRaises(ValidationError):
            dev_emp.save()

        # 3. Убираем QA со стола №10 и сажаем разработчика за стол №11
        qa_emp.workplace = None
        qa_emp.save()

        dev_emp.workplace = desk_11
        dev_emp.save()

        # 4. Сажаем сотрудника за стол №12 и пытаемся дать ему навык QA
        neutral_emp.workplace = desk_12
        neutral_emp.save()
        with self.assertRaises(ValidationError):
            EmployeeSkill.objects.create(
                employee=neutral_emp, skill=self.qa_skill, level=7
            )

        # 5. Проверяем, что два разработчика МОГУТ сидеть рядом (№11 и №12)
        neutral_emp.workplace = None
        neutral_emp.save()

        EmployeeSkill.objects.create(
            employee=another_dev_emp, skill=self.dev_skill, level=6
        )
        another_dev_emp.workplace = desk_12
        another_dev_emp.save()
        self.assertEqual(another_dev_emp.workplace, desk_12)
