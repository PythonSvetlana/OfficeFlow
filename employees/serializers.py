from django.contrib.auth.models import User
from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import serializers

from workplaces.models import Workplace

from .models import (
    Employee,
    EmployeeImage,
    EmployeeSkill,
    Skill,
    validate_adjacent_workplaces,
)


class SkillSerializer(serializers.ModelSerializer):
    class Meta:
        model = Skill
        fields = ("id", "name")


class EmployeeSkillReadSerializer(serializers.ModelSerializer):
    id = serializers.IntegerField(source="skill.id", read_only=True)
    name = serializers.CharField(source="skill.name", read_only=True)

    class Meta:
        model = EmployeeSkill
        fields = ("id", "name", "level")


class EmployeeSkillWriteSerializer(serializers.Serializer):
    skill_id = serializers.PrimaryKeyRelatedField(
        queryset=Skill.objects.all(), source="skill"
    )
    level = serializers.IntegerField(min_value=1, max_value=10, default=1)


class WorkplaceShortSerializer(serializers.ModelSerializer):
    class Meta:
        model = Workplace
        fields = ("id", "room", "number", "desk_number")


class EmployeeImageSerializer(serializers.ModelSerializer):
    class Meta:
        model = EmployeeImage
        fields = ("id", "image", "order")


class EmployeeListSerializer(serializers.ModelSerializer):
    first_name = serializers.CharField(source="user.first_name", read_only=True)
    last_name = serializers.CharField(source="user.last_name", read_only=True)
    skills = SkillSerializer(many=True, read_only=True)
    workplace = WorkplaceShortSerializer(read_only=True)
    main_image = serializers.SerializerMethodField()

    class Meta:
        model = Employee
        fields = (
            "id",
            "first_name",
            "last_name",
            "middle_name",
            "hire_date",
            "work_experience_days",
            "skills",
            "workplace",
            "main_image",
        )

    def get_main_image(self, obj):
        if obj.main_image and obj.main_image.image:
            request = self.context.get("request")
            url = obj.main_image.image.url
            return request.build_absolute_uri(url) if request else url
        return None


class EmployeeDetailSerializer(serializers.ModelSerializer):
    username = serializers.CharField(source="user.username", read_only=True)
    first_name = serializers.CharField(source="user.first_name", read_only=True)
    last_name = serializers.CharField(source="user.last_name", read_only=True)
    gender_display = serializers.CharField(
        source="get_gender_display", read_only=True
    )
    skills = EmployeeSkillReadSerializer(
        source="employeeskill_set", many=True, read_only=True
    )
    workplace = WorkplaceShortSerializer(read_only=True)
    main_image = serializers.SerializerMethodField()
    gallery_images = serializers.SerializerMethodField()

    class Meta:
        model = Employee
        fields = (
            "id",
            "username",
            "first_name",
            "last_name",
            "middle_name",
            "gender",
            "gender_display",
            "hire_date",
            "work_experience_days",
            "description",
            "workplace",
            "skills",
            "main_image",
            "gallery_images",
        )

    def get_main_image(self, obj):
        images = list(obj.images.all())
        if not images:
            return None
        request = self.context.get("request")
        url = images[0].image.url
        return request.build_absolute_uri(url) if request else url

    def get_gallery_images(self, obj):
        images = list(obj.images.all())[1:]
        return EmployeeImageSerializer(
            images, many=True, context=self.context
        ).data


class EmployeeCreateUpdateSerializer(serializers.ModelSerializer):
    username = serializers.CharField(write_only=True, required=False)
    password = serializers.CharField(
        write_only=True, required=False, default="changeme123"
    )
    first_name = serializers.CharField(required=False, allow_blank=True)
    last_name = serializers.CharField(required=False, allow_blank=True)
    skills = EmployeeSkillWriteSerializer(many=True, required=False)

    class Meta:
        model = Employee
        fields = (
            "id",
            "username",
            "password",
            "first_name",
            "last_name",
            "middle_name",
            "gender",
            "hire_date",
            "description",
            "workplace",
            "skills",
        )

    def validate(self, attrs):
        workplace = attrs.get(
            "workplace", self.instance.workplace if self.instance else None
        )
        skills_data = attrs.get("skills")

        if skills_data is not None:
            skill_names = [item["skill"].name for item in skills_data]
        elif self.instance:
            skill_names = list(
                self.instance.skills.values_list("name", flat=True)
            )
        else:
            skill_names = []

        try:
            validate_adjacent_workplaces(
                self.instance, workplace, skill_names=skill_names
            )
        except DjangoValidationError as exc:
            raise serializers.ValidationError({"workplace": exc.messages})

        return attrs

    def create(self, validated_data):
        username = validated_data.pop("username", None)
        password = validated_data.pop("password", "changeme123")
        first_name = validated_data.pop("first_name", "")
        last_name = validated_data.pop("last_name", "")
        skills_data = validated_data.pop("skills", [])

        if not username:
            raise serializers.ValidationError(
                {"username": "Обязательное поле при создании сотрудника."}
            )

        if User.objects.filter(username=username).exists():
            raise serializers.ValidationError(
                {"username": "Пользователь с таким логином уже существует."}
            )

        user = User.objects.create_user(
            username=username,
            password=password,
            first_name=first_name,
            last_name=last_name,
        )

        # Сначала создаём без стола, чтобы корректно привязать навыки и проверить валидатор
        workplace = validated_data.pop("workplace", None)
        employee = Employee.objects.create(user=user, **validated_data)

        for item in skills_data:
            EmployeeSkill.objects.create(
                employee=employee,
                skill=item["skill"],
                level=item.get("level", 1),
            )

        if workplace:
            employee.workplace = workplace
            employee.save()

        return employee

    def update(self, instance, validated_data):
        validated_data.pop("username", None)
        password = validated_data.pop("password", None)
        first_name = validated_data.pop("first_name", None)
        last_name = validated_data.pop("last_name", None)
        skills_data = validated_data.pop("skills", None)

        user = instance.user
        if first_name is not None:
            user.first_name = first_name
        if last_name is not None:
            user.last_name = last_name
        if password:
            user.set_password(password)
        user.save()

        if skills_data is not None:
            # Временно отвязываем стол при пересборке навыков (валидация уже пройдена)
            target_workplace = validated_data.get(
                "workplace", instance.workplace
            )
            instance.workplace = None
            instance.save()

            instance.employeeskill_set.all().delete()
            for item in skills_data:
                EmployeeSkill.objects.create(
                    employee=instance,
                    skill=item["skill"],
                    level=item.get("level", 1),
                )
            validated_data["workplace"] = target_workplace

        for attr, value in validated_data.items():
            setattr(instance, attr, value)
        instance.save()
        return instance

    def to_representation(self, instance):
        return EmployeeDetailSerializer(instance, context=self.context).data


class EmployeeMoveWorkplaceSerializer(serializers.ModelSerializer):
    """Сериализатор для перемещения сотрудника между столами (роль Смотритель)."""

    class Meta:
        model = Employee
        fields = ("id", "workplace")

    def validate_workplace(self, value):
        try:
            validate_adjacent_workplaces(self.instance, value)
        except DjangoValidationError as exc:
            raise serializers.ValidationError(exc.messages)
        return value
