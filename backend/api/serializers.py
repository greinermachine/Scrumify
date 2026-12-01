from rest_framework import serializers
from .models import Chore, Freeze, Reminder, RewardRedemption
from .rewards import REWARDS

class ReminderSerializer(serializers.ModelSerializer):
    chore = serializers.PrimaryKeyRelatedField(queryset=Chore.objects.all(), required=False)   
    remind_at = serializers.DateTimeField(required=True)

    class Meta:
        model = Reminder
        fields = [
            "id",
            "chore",
            "remind_at",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "created_at", "updated_at"]

class ChoreSerializer(serializers.ModelSerializer):
    reminder = ReminderSerializer(read_only=True)
    def update(self, instance, validated_data):
        for field, value in validated_data.items():
            setattr(instance, field, value)
        # A status-only PATCH must preserve points saved by another request.
        instance.save(update_fields=validated_data)
        return instance

    class Meta:
        model = Chore
        fields = ["id", "description", "due_date", "due_time", "status", "points", "reminder",]
        read_only_fields = ["id", "status"]


class RedeemRewardSerializer(serializers.Serializer):
    reward_id = serializers.ChoiceField(choices=tuple(REWARDS))
    request_id = serializers.UUIDField()


class RewardRedemptionSerializer(serializers.ModelSerializer):
    class Meta:
        model = RewardRedemption
        fields = ["id", "request_id", "reward_id", "reward_name", "points", "redeemed_at"]
        read_only_fields = fields

class FreezeSerializer(serializers.ModelSerializer):
    days = serializers.IntegerField(read_only=True)
    shifted_count = serializers.SerializerMethodField()

    class Meta:
        model = Freeze
        fields = ["start_date", "end_date", "days", "shifted_count"]

    def get_shifted_count(self, freeze):
        return freeze.shifted_chores.count()

    def validate(self, data):
        # A freeze has to end on or after the day it starts
        if data["end_date"] < data["start_date"]:
            raise serializers.ValidationError({"end_date": "The freeze must end on or after its start date."})
        return data


class EndFreezeSerializer(serializers.Serializer):
    # The user's local date, since the server's date may be different in another time zone
    today = serializers.DateField()


class SignUpSerializer(serializers.Serializer):
    username = serializers.CharField(max_length=150)
    password = serializers.CharField(write_only=True, trim_whitespace=False)

    def validate_username(self, username):
        from django.contrib.auth.models import User
        from django.contrib.auth.validators import UnicodeUsernameValidator

        # Same rules as Django's admin: letters, digits, and @ . + - _ only
        UnicodeUsernameValidator()(username)
        # Usernames are matched without caring about case, so "Alice" and "alice" can't both exist
        if User.objects.filter(username__iexact=username).exists():
            raise serializers.ValidationError("That username is already taken.")
        return username

    def validate(self, data):
        from django.contrib.auth.models import User
        from django.contrib.auth.password_validation import validate_password
        from django.core.exceptions import ValidationError

        # Check the password against the rules in settings.AUTH_PASSWORD_VALIDATORS,
        # including that it isn't too similar to the username
        try:
            validate_password(data["password"], user=User(username=data["username"]))
        except ValidationError as error:
            raise serializers.ValidationError({"password": list(error.messages)})
        return data

    def create(self, validated_data):
        from django.contrib.auth.models import User

        # create_user hashes the password instead of saving it as plain text
        return User.objects.create_user(
            username=validated_data["username"], password=validated_data["password"]
        )
