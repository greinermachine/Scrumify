import datetime

from django.db.models import Sum
from django.utils import timezone

from .models import Chore, ChorePointAward, Freeze, RewardRedemption


REWARDS = {
    "coffee": {"name": "$5 coffee shop gift card", "points": 50},
    "grocery": {"name": "$10 grocery gift card", "points": 100},
    "online": {"name": "$15 online gift card", "points": 150},
}


def local_today(request):
    # The server runs on UTC, so a chore due "today" could look missed early in the evening.
    # The browser sends its own date instead, which is trusted only within a day of the
    # server's, so time zones work but nobody can jump ahead or back to dodge penalties.
    server_today = timezone.localdate()
    try:
        client_today = datetime.date.fromisoformat(request.headers.get("X-Local-Date", ""))
    except ValueError:
        return server_today
    if abs((client_today - server_today).days) <= 1:
        return client_today
    return server_today


def missed_chores(owner, today):
    # A missed chore is unfinished and its due date has passed
    freezes = list(Freeze.objects.filter(owner=owner).values_list("start_date", "end_date"))
    # While a freeze is active, missed chores don't cost anything
    if any(start <= today <= end for start, end in freezes):
        return []
    late = Chore.objects.filter(owner=owner, due_date__lt=today).exclude(status="done").order_by("id")
    # A chore that was due during any freeze, past or current, was never missed
    return [
        chore for chore in late
        if not any(start <= chore.due_date <= end for start, end in freezes)
    ]


def points_summary(owner, today):
    earned = ChorePointAward.objects.filter(owner=owner).aggregate(total=Sum("points", default=0))["total"]
    spent = RewardRedemption.objects.filter(owner=owner).aggregate(total=Sum("points", default=0))["total"]
    missed = missed_chores(owner, today)
    # Each missed chore costs the points it would have earned
    penalty = sum(chore.points for chore in missed)
    return {
        "balance": earned - spent - penalty,
        "penalty": penalty,
        "missed_chore_ids": [chore.id for chore in missed],
    }


def points_balance(owner, today=None):
    return points_summary(owner, today or timezone.localdate())["balance"]
