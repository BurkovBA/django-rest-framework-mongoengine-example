from rest_framework import status
from rest_framework.reverse import reverse
from rest_framework.test import APITestCase

from app.models import Author, Book, Tool
from users.models import Token, User


class AccessPolicyTestCase(APITestCase):
    """
    Anyone can read tools, authors and books, but only authenticated users can write.
    """
    def setUp(self):
        user = User(id=1, username="user@example.com")
        user.set_password("foobar")
        self.auth = {"HTTP_AUTHORIZATION": "Token " + Token(user=user).save().key}
        self.author = Author(name="Leo Tolstoy").save()
        self.list_url = reverse("api:author-list")
        self.detail_url = reverse("api:author-detail", kwargs={"id": str(self.author.id)})

    def doCleanups(self):
        for document in (Author, Book, Tool, Token, User):
            document.drop_collection()

    def test_anonymous_can_read(self):
        for name in ("tool", "author", "book"):
            response = self.client.get(reverse("api:%s-list" % name))
            self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(self.client.get(self.detail_url).data["name"], "Leo Tolstoy")

    def test_anonymous_cannot_write(self):
        for name in ("tool", "author", "book"):
            response = self.client.post(reverse("api:%s-list" % name), {}, format="json")
            self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)
        for method in (self.client.put, self.client.patch, self.client.delete):
            response = method(self.detail_url, {"name": "Hacked"}, format="json")
            self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)
        self.assertEqual(Author.objects.get().name, "Leo Tolstoy")

    def test_authenticated_crud(self):
        response = self.client.post(self.list_url, {"name": "A"}, format="json", **self.auth)
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)

        url = reverse("api:author-detail", kwargs={"id": response.data["id"]})
        response = self.client.patch(url, {"name": "B"}, format="json", **self.auth)
        self.assertEqual(response.data["name"], "B")

        response = self.client.delete(url, **self.auth)
        self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)
        self.assertEqual(self.client.get(url).status_code, status.HTTP_404_NOT_FOUND)

    def test_book_reference(self):
        response = self.client.post(
            reverse("api:book-list"), {"name": "War and Peace", "author": str(self.author.id)},
            format="json", **self.auth)

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(Book.objects.get().author, self.author)

    def test_tool_with_embedded_documents(self):
        tool = {
            "id": "sort", "class": "CommandLineTool", "label": "sort", "description": "Sorts lines",
            "owner": [], "contributor": [], "baseCommand": ["sort"], "arguments": ["-r"],
            "requirements": [{"class": "DockerRequirement"}],
            "inputs": [{"id": "in", "type": ["File"], "label": "in", "inputBinding": {"position": 1}}],
            "outputs": [{"id": "out", "type": ["File"]}],
        }

        response = self.client.post(reverse("api:tool-list"), tool, format="json", **self.auth)

        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        self.assertEqual(Tool.objects.get().inputs[0].inputBinding, {"position": 1})


class PagesTestCase(APITestCase):
    def test_index(self):
        self.assertContains(self.client.get("/"), "Welcome")

    def test_api_root_lists_every_endpoint(self):
        response = self.client.get(reverse("api:api-root"))

        self.assertEqual(set(response.data), {"tool", "author", "book", "user", "auth"})
