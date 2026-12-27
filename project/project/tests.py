from django.test import SimpleTestCase, override_settings
from django.urls import include, path

from users.views import ObtainAuthToken, UserViewSet

from project.routers import HybridRouter


router = HybridRouter()
router.register(r'user', UserViewSet, r'user')
router.add_api_view('auth', path('auth/', ObtainAuthToken.as_view(), name='auth'))

api_only_router = HybridRouter()
api_only_router.add_api_view('login', path('login/', ObtainAuthToken.as_view(), name='login'))

urlpatterns = [
    path('api/', include(router.urls)),
    path('api-only/', include(api_only_router.urls)),
]


@override_settings(ROOT_URLCONF=__name__)
class RouterWithoutNamespaceTestCase(SimpleTestCase):
    def test_api_root_lists_viewsets_and_api_views(self):
        self.assertEqual(self.client.get('/api/').json(), {
            'user': 'http://testserver/api/user/',
            'auth': 'http://testserver/api/auth/',
        })

    def test_api_root_with_api_views_only(self):
        self.assertEqual(self.client.get('/api-only/').json(), {
            'login': 'http://testserver/api-only/login/',
        })
