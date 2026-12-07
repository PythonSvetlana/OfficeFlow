import shutil
import tempfile
from datetime import timedelta

from django.contrib.auth.models import Group, User
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient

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

        anon_response = self.client.get(detail_url)
        self.assertEqual(anon_response.status_code, 302)
        self.assertIn("login", anon_response.url)

        auth_response = self.auth_client.get(detail_url)
        self.assertEqual(auth_response.status_code, 200)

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

        qa_emp.workplace = desk_10
        qa_emp.save()
        EmployeeSkill.objects.create(
            employee=qa_emp, skill=self.qa_skill, level=8
        )

        EmployeeSkill.objects.create(
            employee=dev_emp, skill=self.dev_skill, level=9
        )
        dev_emp.workplace = desk_11
        with self.assertRaises(ValidationError):
            dev_emp.save()

        qa_emp.workplace = None
        qa_emp.save()

        dev_emp.workplace = desk_11
        dev_emp.save()

        neutral_emp.workplace = desk_12
        neutral_emp.save()
        with self.assertRaises(ValidationError):
            EmployeeSkill.objects.create(
                employee=neutral_emp, skill=self.qa_skill, level=7
            )

        neutral_emp.workplace = None
        neutral_emp.save()

        EmployeeSkill.objects.create(
            employee=another_dev_emp, skill=self.dev_skill, level=6
        )
        another_dev_emp.workplace = desk_12
        another_dev_emp.save()
        self.assertEqual(another_dev_emp.workplace, desk_12)


class EmployeeAPITests(TestCase):
    """Тесты REST API, JWT-авторизации, фильтрации и ролевой модели."""

    def setUp(self):
        self.api_client = APIClient()

        self.caretaker_group, _ = Group.objects.get_or_create(
            name="Смотритель"
        )
        self.admin_group, _ = Group.objects.get_or_create(
            name="Администратор"
        )

        self.visitor_user = User.objects.create_user(
            username="visitor_api", password="password123"
        )
        self.caretaker_user = User.objects.create_user(
            username="caretaker_api", password="password123"
        )
        self.caretaker_user.groups.add(self.caretaker_group)

        self.admin_user = User.objects.create_user(
            username="admin_api", password="password123"
        )
        self.admin_user.groups.add(self.admin_group)

        self.python_skill = Skill.objects.create(name="Python")
        self.qa_skill = Skill.objects.create(name="QA")

        self.desk_1 = Workplace.objects.create(
            room="201", number=1, desk_number=1
        )
        self.desk_2 = Workplace.objects.create(
            room="201", number=2, desk_number=2
        )
        self.desk_5 = Workplace.objects.create(
            room="201", number=5, desk_number=5
        )

        today = timezone.localdate()
        emp_user = User.objects.create_user(
            username="dev_1",
            password="password123",
            first_name="Олег",
            last_name="Сидоров",
        )
        self.employee = Employee.objects.create(
            user=emp_user,
            gender=Employee.Gender.MALE,
            hire_date=today - timedelta(days=40),
            workplace=self.desk_1,
        )
        EmployeeSkill.objects.create(
            employee=self.employee, skill=self.python_skill, level=9
        )

    def _get_jwt_client(self, username, password="password123"):
        token_url = reverse("employees:token_obtain_pair")
        response = self.api_client.post(
            token_url,
            {"username": username, "password": password},
            format="json",
        )
        self.assertEqual(response.status_code, 200)
        access_token = response.data["access"]

        client = APIClient()
        client.credentials(HTTP_AUTHORIZATION=f"Bearer {access_token}")
        return client

    def test_api_list_and_filters(self):
        """Список API доступен всем, фильтрация по навыку и стажу работает."""
        list_url = reverse("employees:api-employee-list")

        # Анонимный запрос к списку
        response = self.api_client.get(list_url)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["count"], 1)

        # Фильтрация по навыку и стажу >= 30 дней
        filtered = self.api_client.get(
            f"{list_url}?skill=Python&experience=30"
        )
        self.assertEqual(filtered.status_code, 200)
        self.assertEqual(filtered.data["count"], 1)

        # Фильтрация по стажу >= 100 дней (не должен найтись)
        empty = self.api_client.get(f"{list_url}?experience=100")
        self.assertEqual(empty.status_code, 200)
        self.assertEqual(empty.data["count"], 0)

    def test_api_role_permissions_and_move_workplace(self):
        """Проверка прав Посетителя, Смотрителя и Администратора через JWT."""
        list_url = reverse("employees:api-employee-list")
        detail_url = reverse(
            "employees:api-employee-detail",
            kwargs={"pk": self.employee.pk},
        )
        move_url = reverse(
            "employees:api-employee-move-workplace",
            kwargs={"pk": self.employee.pk},
        )

        # 1. Аноним не может открыть детальную карточку API
        self.assertEqual(self.api_client.get(detail_url).status_code, 401)

        # 2. Посетитель (авторизован без спец. групп) может смотреть профиль,
        # но не может перемещать сотрудника между столами
        visitor_client = self._get_jwt_client("visitor_api")
        self.assertEqual(visitor_client.get(detail_url).status_code, 200)
        self.assertEqual(
            visitor_client.patch(
                move_url, {"workplace": self.desk_5.pk}, format="json"
            ).status_code,
            403,
        )

        # 3. Смотритель может переместить сотрудника на свободный стол №5,
        # но не может создать или удалить сотрудника
        caretaker_client = self._get_jwt_client("caretaker_api")
        move_resp = caretaker_client.patch(
            move_url, {"workplace": self.desk_5.pk}, format="json"
        )
        self.assertEqual(move_resp.status_code, 200)
        self.employee.refresh_from_db()
        self.assertEqual(self.employee.workplace, self.desk_5)

        self.assertEqual(
            caretaker_client.delete(detail_url).status_code, 403
        )

        # 4. Администратор может создать нового сотрудника и удалить его
        admin_client = self._get_jwt_client("admin_api")
        create_resp = admin_client.post(
            list_url,
            {
                "username": "created_by_admin",
                "password": "password123",
                "first_name": "Анна",
                "last_name": "Иванова",
                "gender": "F",
                "skills": [{"skill_id": self.qa_skill.pk, "level": 7}],
            },
            format="json",
        )
        self.assertEqual(create_resp.status_code, 201)
        new_emp_id = create_resp.data["id"]

        new_detail_url = reverse(
            "employees:api-employee-detail", kwargs={"pk": new_emp_id}
        )
        self.assertEqual(admin_client.delete(new_detail_url).status_code, 204)
