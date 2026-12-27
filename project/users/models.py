import binascii
import os

from django.utils import timezone
from django.utils.translation import gettext_lazy as _
from django.contrib.auth import get_backends
from django.contrib.auth.hashers import check_password, make_password
from django.contrib.auth.models import _user_get_permissions, _user_has_module_perms, _user_has_perm

import mongoengine
from mongoengine import fields, Document, NotUniqueError


class ContentType(Document):
    """
    Same schema and collection as the former mongoengine.django.auth.ContentType.
    """
    name = fields.StringField(max_length=100)
    app_label = fields.StringField(max_length=100)
    model = fields.StringField(max_length=100, unique_with='app_label')

    def __str__(self):
        return self.name


class Permission(Document):
    """
    Same schema and collection as the former mongoengine.django.auth.Permission.
    """
    name = fields.StringField(max_length=50)
    content_type = fields.ReferenceField(ContentType)
    codename = fields.StringField(max_length=100)

    def __str__(self):
        return self.name


class User(Document):
    """
    User document, compatible with the parts of Django's user API that we need.

    Mongoengine >= 0.10 no longer ships the mongoengine.django subpackage, so the
    documents and the authentication backend (see users.backends) live in this app.
    """
    id = fields.IntField(primary_key=True)
    username = fields.StringField(required=True)
    email = fields.EmailField()

    # name is a human-readable name used to refer to user e.g. "Martin Taylor"
    # longest full name registered in guinness book is 744 letters-long
    name = fields.StringField()
    password = fields.StringField(
        max_length=128,
        verbose_name=_('password'),
        help_text=_("Use '[algo]$[iterations]$[salt]$[hexdigest]' or use the <a href=\"password/\">change password form</a>.")
    )

    # the following DjangoORM-like fields are defined
    # just like in django.contrib.auth.models.User
    is_staff = fields.BooleanField(default=False)
    is_active = fields.BooleanField(default=True)
    is_superuser = fields.BooleanField(default=False)

    last_login = fields.DateTimeField(default=timezone.now, verbose_name=_('last login'))
    date_joined = fields.DateTimeField(default=timezone.now, verbose_name=_('date joined'))
    user_permissions = fields.ListField(
        fields.ReferenceField(Permission),
        verbose_name=_('user permissions'),
        help_text=_('Permissions for the user.')
    )

    USERNAME_FIELD = 'username'
    REQUIRED_FIELDS = ['email']

    def __str__(self):
        return self.username

    def get_short_name(self):
        return self.username

    def get_full_name(self):
        return self.username

    @property
    def is_anonymous(self):
        return False

    @property
    def is_authenticated(self):
        return True

    def set_password(self, raw_password):
        """
        Sets the user's password - always use this rather than directly
        assigning to :attr:`password` as the
        password is hashed before storage.
        """
        self.password = make_password(raw_password)
        self.save()
        return self

    def check_password(self, raw_password):
        """
        Checks the user's password against a provided password - always use
        this rather than directly comparing to
        the :attr:`password` attribute as the password is
        hashed before storage.
        """
        return check_password(raw_password, self.password)

    @classmethod
    def create_user(cls, username, password, email=None, **extra_fields):
        """
        Create (and save) a new user with the given username, password and
        email address. Unless given, id is the next free integer.
        """
        if cls.objects(username=username).first():
            raise NotUniqueError('User "%s" already exists.' % username)

        # Normalize the address by lowercasing the domain part of the email
        # address.
        if email is not None:
            try:
                email_name, domain_part = email.strip().split('@', 1)
            except ValueError:
                pass
            else:
                email = '@'.join([email_name, domain_part.lower()])

        user = cls(username=username, email=email, password=make_password(password), **extra_fields)
        if user.id is not None:
            return user.save(force_insert=True)

        while True:
            last = cls.objects.order_by('-id').first()
            user.id = last.id + 1 if last else 1
            try:
                # a plain save() would overwrite a user, created with the same id in the meantime
                return user.save(force_insert=True)
            except NotUniqueError:
                if not cls.objects(id=user.id).first():
                    raise

    def get_group_permissions(self, obj=None):
        """
        Returns a list of permission strings that this user has through his/her
        groups. This method queries all available auth backends. If an object
        is passed in, only permissions matching this object are returned.
        """
        permissions = set()
        for backend in get_backends():
            if hasattr(backend, "get_group_permissions"):
                permissions.update(backend.get_group_permissions(self, obj))
        return permissions

    def get_all_permissions(self, obj=None):
        return _user_get_permissions(self, obj, "all")

    def has_perm(self, perm, obj=None):
        """
        Returns True if the user has the specified permission. This method
        queries all available auth backends, but returns immediately if any
        backend returns True. Thus, a user who has permission from a single
        auth backend is assumed to have permission in general. If an object is
        provided, permissions for this specific object are checked.
        """

        # Active superusers have all permissions.
        if self.is_active and self.is_superuser:
            return True

        # Otherwise we need to check the backends.
        return _user_has_perm(self, perm, obj)

    def has_module_perms(self, app_label):
        """
        Returns True if the user has any permissions in the given app label.
        Uses pretty much the same logic as has_perm, above.
        """
        # Active superusers have all permissions.
        if self.is_active and self.is_superuser:
            return True

        return _user_has_module_perms(self, app_label)

    def email_user(self, subject, message, from_email=None):
        "Sends an e-mail to this User."
        from django.core.mail import send_mail
        send_mail(subject, message, from_email, [self.email])


class Token(Document):
    """
    This is a mongoengine adaptation of DRF's default Token.

    The default authorization token model.
    """
    key = fields.StringField(required=True)
    user = fields.ReferenceField(User, reverse_delete_rule=mongoengine.CASCADE)
    created = fields.DateTimeField(default=timezone.now)

    def save(self, *args, **kwargs):
        if not self.key:
            self.key = self.generate_key()
        return super(Token, self).save(*args, **kwargs)

    def generate_key(self):
        return binascii.hexlify(os.urandom(20)).decode()

    def __str__(self):
        return self.key
