import datetime

from django.db import IntegrityError, transaction
from rest_framework.authtoken.models import Token
from rest_framework.decorators import api_view, authentication_classes, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from .models import Chore, Freeze, Reminder, RewardRedemption
from .rewards import REWARDS, points_balance, points_summary, local_today
from .serializers import (
    ChoreSerializer,
    EndFreezeSerializer,
    FreezeSerializer,
    RedeemRewardSerializer,
    ReminderSerializer,
    RewardRedemptionSerializer,
    SignUpSerializer,
)

@api_view(["GET", "POST"])
def chore_list(request):
    chores = Chore.objects.filter(owner=request.user).order_by("id")

    if request.method == "POST":
        data = request.data.copy()
        has_reminder = "reminder" in data
        reminder_data = data.pop("reminder", None)

        serializer = ChoreSerializer(data=data)

        if not serializer.is_valid():
            return Response(serializer.errors, status=400)

        if has_reminder and reminder_data is not None:
            if not isinstance(reminder_data, dict):
                return Response(
                    {"reminder": "Invalid reminder data."},
                    status=400,
                )

            if serializer.validated_data.get("status", "todo") == "done":
                return Response(
                    {"reminder": "Completed chores cannot have reminders."},
                    status=400,
                )

            reminder_serializer = ReminderSerializer(
                data=reminder_data
            )

            if not reminder_serializer.is_valid():
                return Response(
                    {"reminder": reminder_serializer.errors},
                    status=400,
                )

        with transaction.atomic():
            chore = serializer.save(owner=request.user)

            if has_reminder and reminder_data is not None:
                reminder_serializer.save(
                    owner=request.user,
                    chore=chore,
                )

        return Response(ChoreSerializer(chore).data, status=201)

    with transaction.atomic():
        data = ChoreSerializer(chores, many=True).data
        summary = points_summary(request.user, local_today(request))

    return Response({
        "chores": data,
        "points_balance": summary["balance"],
        # Points taken away for missed chores, and which chores they were
        "penalty": summary["penalty"],
        "missed_chore_ids": summary["missed_chore_ids"],
    })


@api_view(["GET", "POST"])
def rewards(request):
    redemptions = RewardRedemption.objects.filter(owner=request.user)
    if request.method == "GET":
        with transaction.atomic():
            history = RewardRedemptionSerializer(redemptions.order_by("-id"), many=True).data
            balance = points_balance(request.user, local_today(request))
        return Response({
            "rewards": [{"id": key, **reward} for key, reward in REWARDS.items()],
            "redemptions": history,
            "points_balance": balance,
        })

    serializer = RedeemRewardSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    reward_id = serializer.validated_data["reward_id"]
    request_id = serializer.validated_data["request_id"]
    reward = REWARDS[reward_id]

    response_status = 201
    try:
        with transaction.atomic():
            # Insert first to acquire SQLite's write lock before checking the balance.
            redemption = redemptions.create(
                owner=request.user, request_id=request_id, reward_id=reward_id,
                reward_name=reward["name"], points=reward["points"],
            )
            # Penalties for missed chores count, so lost points can't be spent
            balance = points_balance(request.user, local_today(request))
            if balance < 0:
                transaction.set_rollback(True)
                return Response({"error": "You do not have enough points for this reward."}, status=409)
    except IntegrityError:
        redemption = redemptions.filter(request_id=request_id).first()
        if redemption is None:
            raise
        if redemption.reward_id != reward_id:
            return Response({"error": "This request was already used for a different reward."}, status=409)
        with transaction.atomic():
            balance = points_balance(request.user, local_today(request))
        response_status = 200

    return Response({
        "redemption": RewardRedemptionSerializer(redemption).data,
        "points_balance": balance,
    }, status=response_status)



@api_view(["GET", "POST"])
def reminder_list(request):
    reminders = Reminder.objects.filter(
        owner=request.user
    ).select_related("chore").order_by("id")

    if request.method == "POST":
        serializer = ReminderSerializer(data=request.data)

        if serializer.is_valid():
            chore = serializer.validated_data.get("chore")
            # Another user's chore is reported as missing so its ID is not revealed
            if chore is None or chore.owner_id != request.user.id:
                return Response(
                    {"error": "Chore not found"},
                    status=404
                )

            if chore.status == "done":
                return Response(
                    {"error": "Completed chores cannot have reminders."},
                    status=400
                )

            if Reminder.objects.filter(chore=chore).exists():
                return Response(
                    {"error": "This chore already has a reminder"},
                    status=400
                )

            try:
                with transaction.atomic():
                    serializer.save(owner=request.user)
            except IntegrityError:
                # Another request added a reminder to this chore first
                return Response(
                    {"error": "This chore already has a reminder"},
                    status=400
                )

            return Response(serializer.data, status=201)

        return Response(serializer.errors, status=400)

    serializer = ReminderSerializer(reminders, many=True)
    return Response({"reminders": serializer.data})

@api_view(["GET", "PUT", "DELETE"])
def reminder_detail(request, reminder_id):
    try:
        reminder = Reminder.objects.get(
            id=reminder_id,
            owner=request.user
        )
    except Reminder.DoesNotExist:
        return Response({"error": "Reminder not found"}, status=404)

    if request.method == "GET":
        return Response(ReminderSerializer(reminder).data)

    if request.method == "DELETE":
        reminder.delete()
        return Response(status=204)

    serializer = ReminderSerializer(
        reminder,
        data=request.data,
        partial=False
    )

    if serializer.is_valid():
        # A reminder stays on its chore, so it cannot be moved onto another user's chore
        chore = serializer.validated_data.get("chore", reminder.chore)
        if chore.id != reminder.chore_id:
            return Response(
                {"chore": "A reminder cannot be moved to another chore."},
                status=400
            )
        serializer.save(owner=request.user, chore=reminder.chore)
        return Response(serializer.data)

    return Response(serializer.errors, status=400)

@api_view(["GET", "PUT", "PATCH", "DELETE"])
def chore_detail(request, chore_id):
    try:
        chore = Chore.objects.get(id=chore_id, owner=request.user)
    except Chore.DoesNotExist:
        return Response({"error": "Chore not found"}, status=404)

    if request.method == "GET":
        return Response(ChoreSerializer(chore).data)

    if request.method == "DELETE":
        chore.delete()
        return Response(status=204)

    data = request.data.copy()
    has_reminder = "reminder" in data
    reminder_data = data.pop("reminder", None)
    has_status = "status" in data
    requested_status = data.pop("status", None)

    serializer = ChoreSerializer(
        chore,
        data=data,
        partial=request.method == "PATCH",
    )

    if not serializer.is_valid():
        return Response(serializer.errors, status=400)

    new_status = chore.status

    if has_status:
        allowed_transitions = {"todo": "in_progress", "in_progress": "done",}

        if allowed_transitions.get(chore.status) != requested_status:
            return Response({"status": "Invalid status transition."}, status=400,)

        new_status = requested_status

    reminder_serializer = None

    if has_reminder and reminder_data is not None:
        if not isinstance(reminder_data, dict):
            return Response(
                {"reminder": "Invalid reminder data."},
                status=400,
            )

        if new_status == "done":
            return Response(
                {"reminder": "Completed chores cannot have reminders."},
                status=400,
            )

        reminder_serializer = ReminderSerializer(data=reminder_data)

        if not reminder_serializer.is_valid():
            return Response(
                {"reminder": reminder_serializer.errors},
                status=400,
            )

    with transaction.atomic():
        new_due = serializer.validated_data.get("due_date", chore.due_date)

        if new_due != chore.due_date:
            chore.frozen_by.clear()

        chore = serializer.save()

        if has_status:
            chore.status = requested_status
            chore.save(update_fields=["status"])

        if chore.status == "done":
            chore.reminder.delete() if hasattr(chore, "reminder") else None

        elif has_reminder:
            if reminder_data is None:
                Reminder.objects.filter(chore=chore).delete()

            else:
                reminder = Reminder.objects.filter(chore=chore).first()

                if reminder:
                    reminder.remind_at = reminder_serializer.validated_data["remind_at"]
                    reminder.save(update_fields=["remind_at", "updated_at"])
                else:
                    reminder_serializer.save(
                        owner=request.user,
                        chore=chore,
                    )

    return Response(ChoreSerializer(chore).data)


def shift_due_dates(chores, days):
    for chore in chores:
        chore.due_date += datetime.timedelta(days=days)
        chore.save(update_fields=["due_date"])


def latest_freeze(user):
    return Freeze.objects.filter(owner=user).order_by("start_date").last()


@api_view(["GET", "POST"])
def freeze(request):
    # The signed-in user's latest freeze, or None if they have never started one
    current = latest_freeze(request.user)

    if request.method == "GET":
        # Every freeze, oldest first, so missed chores due during any of them aren't penalized
        history = Freeze.objects.filter(owner=request.user).order_by("start_date")
        return Response({
            "freeze": FreezeSerializer(current).data if current else None,
            "freezes": [{"start_date": f.start_date, "end_date": f.end_date} for f in history],
        })

    # POST starts a freeze
    serializer = FreezeSerializer(data=request.data)
    if not serializer.is_valid():
        return Response(serializer.errors, status=400)
    if current and current.end_date >= serializer.validated_data["start_date"]:
        return Response({"error": "End your current freeze before starting a new one."}, status=400)

    with transaction.atomic():
        # Earlier freezes are kept as history, and their shifted due dates stay as they are
        new_freeze = serializer.save(owner=request.user)
        # Push back every unfinished chore that is due during or after the freeze
        # Chores that were already late before the freeze stay where they are and show as paused
        chores = list(Chore.objects.filter(
            owner=request.user, due_date__gte=new_freeze.start_date
        ).exclude(status="done"))
        shift_due_dates(chores, new_freeze.days)
        new_freeze.shifted_chores.set(chores)
    return Response(FreezeSerializer(new_freeze).data, status=201)


@api_view(["POST"])
def end_freeze(request):
    # Ends the freeze early, moving due dates forward by the days that weren't used
    serializer = EndFreezeSerializer(data=request.data)
    if not serializer.is_valid():
        return Response(serializer.errors, status=400)
    today = serializer.validated_data["today"]

    current = latest_freeze(request.user)
    # Nothing to end if there is no freeze or it has already finished
    if current is None or today > current.end_date:
        return Response(status=204)

    with transaction.atomic():
        # Tracking resumes today, so only the days before today were used
        used = max((today - current.start_date).days, 0)
        unused = current.days - used
        shift_due_dates(current.shifted_chores.all(), -unused)
        if used == 0:
            # Ending on the day it started undoes the freeze completely
            current.delete()
        else:
            # Keep the days that were used, so chores due then still aren't penalized
            current.end_date = today - datetime.timedelta(days=1)
            current.save(update_fields=["end_date"])
    return Response(status=204)


@api_view(["POST"])
# Anyone can create an account, and an old token in the request shouldn't get in the way
@authentication_classes([])
@permission_classes([AllowAny])
def signup(request):
    serializer = SignUpSerializer(data=request.data)
    if not serializer.is_valid():
        return Response(serializer.errors, status=400)
    try:
        with transaction.atomic():
            user = serializer.save()
            token = Token.objects.create(user=user)
    except IntegrityError:
        # Someone else took the username between the check and the save
        return Response({"username": ["That username is already taken."]}, status=400)
    # Return a token so the new user is signed in right away, the same as after logging in
    return Response({"token": token.key, "username": user.username}, status=201)
