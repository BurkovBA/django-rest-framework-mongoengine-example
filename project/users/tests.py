import os
from io import StringIO
from unittest import mock

from django.core.cache import cache
from django.core.management import call_command
from django.core.management.base import CommandError
from mongoengine import NotUniqueError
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


class CreateUserTestCase(APITestCase):
    def setUp(self):
        cache.clear()  # throttling counters

    def doCleanups(self):
        User.drop_collection()
        Token.drop_collection()

    def run_command(self, *args, password="correct horse battery", **kwargs):
        with mock.patch.dict(os.environ, {"DJANGO_USER_PASSWORD": password}):
            call_command(*args, stdout=StringIO(), **kwargs)

    def test_ids_are_generated(self):
        self.assertEqual(User.create_user("first", "foobar").id, 1)
        create_user()  # has id=10
        self.assertEqual(User.create_user("second", "foobar").id, 11)

    def test_existing_users_are_not_overwritten(self):
        create_user()

        with self.assertRaises(NotUniqueError):
            User.create_user("user@example.com", "foobar")
        with self.assertRaises(NotUniqueError):
            User.create_user("other", "foobar", id=10)

        self.assertEqual(User.objects.get().username, "user@example.com")

    def test_id_taken_in_the_meantime(self):
        create_user()  # has id=10
        original_save, attempts = User.save, []

        def save(user, *args, **kwargs):
            if not attempts:
                original_save(User(id=user.id, username="faster"))
            attempts.append(user.id)
            return original_save(user, *args, **kwargs)

        with mock.patch.object(User, "save", save):
            User.create_user("slower", "foobar")

        self.assertEqual(attempts, [11, 12])
        self.assertEqual(User.objects.get(id=11).username, "faster")
        self.assertEqual(User.objects.get(id=12).username, "slower")

    def test_createuser_can_log_in(self):
        self.run_command("createuser", "martin", email="martin@EXAMPLE.com", name="Martin Taylor")

        user = User.objects.get()
        self.assertEqual((user.email, user.name), ("martin@example.com", "Martin Taylor"))
        self.assertFalse(user.is_staff or user.is_superuser)
        response = APIClient().post(
            reverse("api:auth"), {"username": "martin", "password": "correct horse battery"})
        self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_createsuperuser(self):
        self.run_command("createsuperuser", "admin")

        user = User.objects.get()
        self.assertTrue(user.is_staff and user.is_superuser)

    def test_invalid_input(self):
        self.run_command("createuser", "martin")

        with self.assertRaisesMessage(CommandError, "already exists"):
            self.run_command("createuser", "martin")
        with self.assertRaisesMessage(CommandError, "too common"):
            self.run_command("createuser", "other", password="password")
        with self.assertRaisesMessage(CommandError, "too similar to the username"):
            self.run_command("createuser", "wolfeschlegel", password="wolfeschlegel1")
        with self.assertRaisesMessage(CommandError, "email"):
            self.run_command("createuser", "other", email="nonsense")

        self.assertEqual(User.objects.count(), 1)
