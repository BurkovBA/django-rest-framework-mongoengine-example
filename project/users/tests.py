from django.core.cache import cache
from rest_framework.test import APIClient, APITestCase
from rest_framework import status
from rest_framework.reverse import reverse

from users.models import *


def create_superuser():
    """
    Creates and retuns a superuser - instance of settings.MONGOENGINE_USER_DOCUMENT
    """
    new_admin = User(
        id=1,
        username="admin@example.com",
        email="admin@example.com",
        name="admin",
        is_active=True,
        is_staff=True
    )
    new_admin.set_password('foobar')
    new_admin.save()
    return new_admin


def create_user():
    """
    Creates and returns a regular user - object of settings.MONGOENGINE_USER_DOCUMENT
    """
    new_user = User(
        id=10,
        username="user@example.com",
        email="user@example.com",
        name="user",
        is_active=True,
        is_staff=False
    )
    new_user.set_password('foobar')
    new_user.save()
    return new_user


class ObtainAuthTokenTestCase(APITestCase):
    def setUp(self):
        cache.clear()  # throttling counters
        self.new_user = create_user()
        self.url = reverse("api:auth")

    def doCleanups(self):
        User.drop_collection()
        Token.drop_collection()

    def test_post_correct_credentials(self):
        c = APIClient()

        response = c.post(self.url, {"username": "user@example.com", "password": "foobar"})

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertRegex(response.content.decode('UTF-8'), r'{"token":"\S+"}')

        token = Token.objects.get(user=self.new_user)
        self.assertRegex(token.key, r"\S+")

    def test_post_incorrect_credentials(self):
        c = APIClient()

        response = c.post(self.url, {"username": "user@example.com", "password": ""})

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_post_reuses_token(self):
        c = APIClient()
        credentials = {"username": "user@example.com", "password": "foobar"}

        first = c.post(self.url, credentials)
        second = c.post(self.url, credentials)

        self.assertEqual(first.data, second.data)
        self.assertEqual(Token.objects.count(), 1)

    def test_post_unknown_user(self):
        response = APIClient().post(self.url, {"username": "nobody", "password": "foobar"})

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_post_inactive_user(self):
        self.new_user.is_active = False
        self.new_user.save()

        response = APIClient().post(self.url, {"username": "user@example.com", "password": "foobar"})

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_post_query_injection(self):
        response = APIClient().post(
            self.url, {"username": {"$ne": ""}, "password": "foobar"}, format="json")

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_post_is_throttled(self):
        c = APIClient()

        # a forged X-Forwarded-For must not get around the limit
        codes = [
            c.post(self.url, {"username": "user@example.com", "password": "wrong"},
                   HTTP_X_FORWARDED_FOR="10.0.0.%d" % i).status_code
            for i in range(11)
        ]

        self.assertEqual(codes, [status.HTTP_400_BAD_REQUEST] * 10 + [status.HTTP_429_TOO_MANY_REQUESTS])


class UserViewSetTestCase(APITestCase):
    def setUp(self):
        self.new_user = create_user()
        self.url = reverse("api:user-list")
        self.auth_header = 'Token 2c7e9e9465e917dcd34e620193ed2a7447140e5b'

        Token.objects.create(key='2c7e9e9465e917dcd34e620193ed2a7447140e5b', user=self.new_user)

    def doCleanups(self):
        User.drop_collection()
        Token.drop_collection()

    def test_get_unauthorized(self):
        c = APIClient()

        response = c.get(self.url)
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_get_authorized(self):
        c = APIClient()

        response = c.get(self.url, HTTP_AUTHORIZATION=self.auth_header)
        self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_get_invalid_token(self):
        response = APIClient().get(self.url, HTTP_AUTHORIZATION='Token wrong')

        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_get_inactive_user(self):
        self.new_user.is_active = False
        self.new_user.save()

        response = APIClient().get(self.url, HTTP_AUTHORIZATION=self.auth_header)

        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_sensitive_fields_are_not_exposed(self):
        c = APIClient()
        detail_url = reverse("api:user-detail", kwargs={"id": self.new_user.id})

        users = c.get(self.url, HTTP_AUTHORIZATION=self.auth_header).data
        users.append(c.get(detail_url, HTTP_AUTHORIZATION=self.auth_header).data)

        for user in users:
            self.assertEqual(set(user), {"id", "username", "email", "name"})


class UserPermissionsTestCase(APITestCase):
    def doCleanups(self):
        User.drop_collection()

    def test_permissions(self):
        user = create_user()

        self.assertTrue(user.is_authenticated)
        self.assertFalse(user.is_anonymous)
        self.assertFalse(user.has_perm("app.change_tool"))
        self.assertFalse(user.has_module_perms("app"))
        self.assertEqual(user.get_all_permissions(), set())
        self.assertEqual(user.get_group_permissions(), set())

        user.is_superuser = True
        self.assertTrue(user.has_perm("app.change_tool"))
