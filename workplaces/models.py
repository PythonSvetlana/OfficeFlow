from django.db import models


class Workplace(models.Model):
    number = models.CharField("Номер рабочего места", max_length=20)
    room = models.CharField("Кабинет / Зона", max_length=100)
    equipment = models.TextField("Оборудование", blank=True)
    is_occupied = models.BooleanField("Занято", default=False)

    class Meta:
        verbose_name = "Рабочее место"
        verbose_name_plural = "Рабочие места"

    def __str__(self):
        return f"Место {self.number} ({self.room})"

