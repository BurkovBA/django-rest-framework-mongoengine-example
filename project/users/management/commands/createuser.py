import getpass
import os

from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from mongoengine.errors import NotUniqueError, ValidationError as MongoValidationError

from users.models import User


class Command(BaseCommand):
    help = (
        'Creates a user in MongoDB. Asks for a password, unless it is set in the '
        'DJANGO_USER_PASSWORD environment variable.'
    )
    extra_fields = {}

    def add_arguments(self, parser):
        parser.add_argument('username')
        parser.add_argument('--email')
        parser.add_argument('--name', help='Human-readable name, e.g. "Martin Taylor".')

    def handle(self, *args, **options):
        username, email = options['username'], options['email']

        password = os.environ.get('DJANGO_USER_PASSWORD')
        if password is None:
            password = getpass.getpass()
            if password != getpass.getpass('Password (again): '):
                raise CommandError("Passwords didn't match.")

        try:
            # Validators need a Django model to compare the password with, so give them an unsaved one.
            validate_password(password, get_user_model()(username=username, email=email or ''))
            user = User.create_user(username, password, email, name=options['name'], **self.extra_fields)
        except ValidationError as error:
            raise CommandError(' '.join(error.messages))
        except (MongoValidationError, NotUniqueError) as error:
            raise CommandError(str(error))

        self.stdout.write(self.style.SUCCESS('Created user "%s" with id %d.' % (user.username, user.id)))
