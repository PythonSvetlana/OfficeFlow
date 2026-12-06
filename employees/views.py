from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.shortcuts import get_object_or_404, render

from .models import Employee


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
    all_images = list(employee.images.all())
    main_image = all_images[0] if all_images else None
    gallery_images = all_images[1:]

    context = {
        "employee": employee,
        "main_image": main_image,
        "gallery_images": gallery_images,
    }
    return render(request, "employees/employee_detail.html", context)
