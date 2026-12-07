from datetime import timedelta

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.core.paginator import Paginator
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.pagination import PageNumberPagination
from rest_framework.response import Response

from workplaces.models import Workplace

from .models import Employee
from .permissions import (
    EmployeeAPIPermission,
    is_admin_user,
    is_caretaker_user,
)
from .serializers import (
    EmployeeCreateUpdateSerializer,
    EmployeeDetailSerializer,
    EmployeeListSerializer,
    EmployeeMoveWorkplaceSerializer,
)


def index(request):
    total_employees = Employee.objects.count()
    latest_employees = (
        Employee.objects.select_related("user")
        .prefetch_related("skills", "images")
        .order_by("-hire_date", "-id")[:4]
    )
    context = {
        "total_employees": total_employees,
        "employees": latest_employees,
    }
    return render(request, "index.html", context)


def employee_list(request):
    employees_qs = (
        Employee.objects.select_related("user")
        .prefetch_related("skills", "images")
        .order_by("-hire_date", "-id")
    )
    paginator = Paginator(employees_qs, 10)
    page_number = request.GET.get("page")
    page_obj = paginator.get_page(page_number)

    context = {
        "page_obj": page_obj,
        "employees": page_obj,
    }
    return render(request, "employees/employee_list.html", context)


@login_required
def employee_detail(request, pk):
    employee = get_object_or_404(
        Employee.objects.select_related("user", "workplace").prefetch_related(
            "employeeskill_set__skill", "images"
        ),
        pk=pk,
    )
    can_move_workplace = is_caretaker_user(request.user) or is_admin_user(
        request.user
    )

    if request.method == "POST" and can_move_workplace:
        workplace_id = request.POST.get("workplace_id")
        new_workplace = (
            get_object_or_404(Workplace, pk=workplace_id)
            if workplace_id
            else None
        )
        employee.workplace = new_workplace
        try:
            employee.save()
            messages.success(request, "Рабочее место сотрудника обновлено.")
            return redirect("employees:employee_detail", pk=employee.pk)
        except ValidationError as exc:
            for msg in exc.messages:
                messages.error(request, msg)

    all_images = list(employee.images.all())
    main_image = all_images[0] if all_images else None
    gallery_images = all_images[1:]
    available_workplaces = (
        Workplace.objects.filter(employee__isnull=True)
        if can_move_workplace
        else Workplace.objects.none()
    )

    context = {
        "employee": employee,
        "main_image": main_image,
        "gallery_images": gallery_images,
        "can_move_workplace": can_move_workplace,
        "can_manage_employees": is_admin_user(request.user),
        "available_workplaces": available_workplaces,
    }
    return render(request, "employees/employee_detail.html", context)


class EmployeePagination(PageNumberPagination):
    page_size = 10
    page_size_query_param = "page_size"
    max_page_size = 100


class EmployeeViewSet(viewsets.ModelViewSet):
    permission_classes = [EmployeeAPIPermission]
    pagination_class = EmployeePagination

    def get_queryset(self):
        queryset = (
            Employee.objects.select_related("user", "workplace")
            .prefetch_related(
                "skills", "employeeskill_set__skill", "images"
            )
            .order_by("-hire_date", "-id")
        )

        # Фильтрация по навыкам (?skill=Python или ?skills=1,2)
        skill_name = self.request.query_params.get("skill")
        if skill_name:
            queryset = queryset.filter(skills__name__icontains=skill_name)

        skill_ids = self.request.query_params.get("skills")
        if skill_ids:
            ids = [
                int(s.strip())
                for s in skill_ids.split(",")
                if s.strip().isdigit()
            ]
            if ids:
                queryset = queryset.filter(skills__id__in=ids)

        # Фильтрация по стажу в днях (?experience=30, ?min_experience=10, ?max_experience=365)
        today = timezone.localdate()
        experience = self.request.query_params.get(
            "experience"
        ) or self.request.query_params.get("min_experience")
        if experience and experience.isdigit():
            max_hire_date = today - timedelta(days=int(experience))
            queryset = queryset.filter(hire_date__lte=max_hire_date)

        max_experience = self.request.query_params.get("max_experience")
        if max_experience and max_experience.isdigit():
            min_hire_date = today - timedelta(days=int(max_experience))
            queryset = queryset.filter(hire_date__gte=min_hire_date)

        return queryset.distinct()

    def get_serializer_class(self):
        if self.action == "list":
            return EmployeeListSerializer
        if self.action == "retrieve":
            return EmployeeDetailSerializer
        if self.action == "move_workplace":
            return EmployeeMoveWorkplaceSerializer
        if self.action == "partial_update" and set(
            self.request.data.keys()
        ).issubset({"workplace"}):
            return EmployeeMoveWorkplaceSerializer
        return EmployeeCreateUpdateSerializer

    @action(detail=True, methods=["patch"], url_path="move-workplace")
    def move_workplace(self, request, pk=None):
        """Перемещение сотрудника на другой стол (Смотритель и Администратор)."""
        employee = self.get_object()
        serializer = self.get_serializer(
            employee, data=request.data, partial=True
        )
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(
            EmployeeDetailSerializer(
                employee, context={"request": request}
            ).data,
            status=status.HTTP_200_OK,
        )
