
from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, render

from .models import Employee

def index(request):
    employees = Employee.objects.select_related("user").prefetch_related("skills").all()
    return render(request, "index.html", {"employees": employees})


def employee_list(request):
    employees = Employee.objects.select_related("user").prefetch_related("skills").all()
    return render(request, "employees/employee_list.html", {"employees": employees})


@login_required
def employee_detail(request, pk):
    employee = get_object_or_404(
        Employee.objects.select_related("user", "workplace").prefetch_related(
            "employeeskill_set__skill", "images"
        ),
        pk=pk,
    )
    return render(request, "employees/employee_detail.html", {"employee": employee})

