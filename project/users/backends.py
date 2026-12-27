from django.contrib.auth.backends import BaseBackend
from django.contrib.auth.hashers import make_password

from users.models import User


class MongoBackend(BaseBackend):
    """
    Authenticates against users.models.User, stored in MongoDB.
    """

    def authenticate(self, request, username=None, password=None):
        if username is None or password is None:
            return None

        user = User.objects(username=username).first()
        if user is None:
            # Hash anyway, so that response time doesn't reveal which usernames exist.
            make_password(password)
            return None

        if user.check_password(password) and user.is_active:
            return user
        return None

    def get_user(self, user_id):
        return User.objects(id=user_id, is_active=True).first()
