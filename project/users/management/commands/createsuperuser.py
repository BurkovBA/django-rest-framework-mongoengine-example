from users.management.commands import createuser


class Command(createuser.Command):
    """
    Replaces the command from django.contrib.auth, which can't write to MongoDB.
    """
    help = createuser.Command.help.replace('a user', 'a superuser')
    extra_fields = {'is_staff': True, 'is_superuser': True}
