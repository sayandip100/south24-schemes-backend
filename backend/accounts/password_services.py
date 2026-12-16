from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from rest_framework.exceptions import PermissionDenied, ValidationError

from .models import User


def change_own_password(actor, current_password, new_password):
    with transaction.atomic():
        user = User.objects.select_for_update().get(pk=actor.pk)
        if not user.is_active or user.password != actor.password:
            raise PermissionDenied("Your credentials changed. Log in again before changing your password.")
        if not user.check_password(current_password):
            raise ValidationError({"current_password": "The current password is incorrect."})
        if user.check_password(new_password):
            raise ValidationError({"new_password": "Choose a password different from your current password."})
        try:
            validate_password(new_password, user=user)
        except DjangoValidationError as exc:
            raise ValidationError({"new_password": exc.messages}) from exc
        user.set_password(new_password)
        user.must_change_password = False
        user.save(update_fields=["password", "must_change_password"])
        return user
