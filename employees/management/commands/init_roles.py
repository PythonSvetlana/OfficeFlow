from django.contrib.auth.models import Group, Permission
from django.core.management.base import BaseCommand


class Command(BaseCommand):
    help = "Создаёт группы прав пользователей: Смотритель и Администратор"

    def handle(self, *args, **options):
        caretaker_group, _ = Group.objects.get_or_create(name="Смотритель")
        admin_group, _ = Group.objects.get_or_create(name="Администратор")

        # Выдаём права для работы в админ-панели Django
        change_emp = Permission.objects.filter(codename="change_employee")
        view_emp = Permission.objects.filter(codename="view_employee")
        all_emp_perms = Permission.objects.filter(
            content_type__app_label="employees"
        )

        caretaker_group.permissions.set(list(change_emp) + list(view_emp))
        admin_group.permissions.set(all_emp_perms)

        self.stdout.write(
            self.style.SUCCESS(
                "Роли 'Смотритель' и 'Администратор' успешно настроены."
            )
        )
