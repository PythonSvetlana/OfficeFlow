from django.db import models


class Workplace(models.Model):
    number = models.PositiveIntegerField("Номер рабочего места", unique=True)
    room = models.CharField("Кабинет / Зона", max_length=100)
    equipment = models.TextField("Оборудование", blank=True)
    is_occupied = models.BooleanField("Занято", default=False)
    desk_number = models.PositiveIntegerField("Номер стола", unique=True)
    additional_info = models.TextField("Дополнительная информация", blank=True)

    class Meta:
        verbose_name = "Рабочее место"
        verbose_name_plural = "Рабочие места"

    def __str__(self):
        return f"Место {self.number} ({self.room})"

    def __repr__(self):
        return f"<Workplace(id={self.id}, number={self.number}, room='{self.room}')>"
