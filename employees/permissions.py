from rest_framework import permissions

CARETAKER_GROUP = "Смотритель"
ADMIN_GROUP = "Администратор"


def is_admin_user(user):
    if not user or not user.is_authenticated:
        return False
    return (
        user.is_superuser
        or user.is_staff
        or user.groups.filter(name=ADMIN_GROUP).exists()
    )


def is_caretaker_user(user):
    if not user or not user.is_authenticated:
        return False
    return user.groups.filter(name=CARETAKER_GROUP).exists()


class EmployeeAPIPermission(permissions.BasePermission):
    """
    Права доступа к API сотрудников:
    - Список (list): доступен всем (включая Посетителя).
    - Просмотр профиля (retrieve): только авторизованным.
    - Перемещение между столами (move_workplace / частичный PATCH только workplace):
      Смотритель и Администратор.
    - Создание, полное изменение, удаление (create, update, partial_update, destroy):
      только Администратор.
    """

    def has_permission(self, request, view):
        if view.action == "list":
            return True

        if not request.user or not request.user.is_authenticated:
            return False

        if view.action == "retrieve":
            return True

        if view.action == "move_workplace":
            return is_caretaker_user(request.user) or is_admin_user(
                request.user
            )

        if view.action == "partial_update":
            allowed_keys = {"workplace"}
            if set(request.data.keys()).issubset(allowed_keys):
                return is_caretaker_user(request.user) or is_admin_user(
                    request.user
                )
            return is_admin_user(request.user)

        return is_admin_user(request.user)
