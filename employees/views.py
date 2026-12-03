from django.shortcuts import render

# Create your views here.


def index(request):
    context = {
        "title": "OfficeFlow — Управление офисом",
    }
    return render(request, "index.html", context)
