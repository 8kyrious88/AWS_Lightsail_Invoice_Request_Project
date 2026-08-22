from django.contrib.auth import get_user_model
from django.contrib.auth.backends import ModelBackend


class CaseInsensitiveModelBackend(ModelBackend):
    def authenticate(self, request, username=None, password=None, **kwargs):
        UserModel = get_user_model()
        if username is None:
            username = kwargs.get(UserModel.USERNAME_FIELD)
        if username is None or password is None:
            return None

        lookup = {f'{UserModel.USERNAME_FIELD}__iexact': username}
        try:
            user = UserModel._default_manager.get(**lookup)
        except UserModel.DoesNotExist:
            # Run the hasher anyway to mitigate timing attacks against unknown usernames.
            UserModel().set_password(password)
            return None
        except UserModel.MultipleObjectsReturned:
            # Two accounts differing only by case (e.g. "John" and "john").
            # Prefer an exact case match; otherwise fall back to the oldest account.
            user = (
                UserModel._default_manager.filter(**lookup, **{UserModel.USERNAME_FIELD: username}).first()
                or UserModel._default_manager.filter(**lookup).order_by('pk').first()
            )

        if user and self.user_can_authenticate(user) and user.check_password(password):
            return user
        return None
