Django-REST-Framework-Mongoengine example
=========================================

This is a complete example of a working project in Django-REST-Framework-Mongoengine.

It requires Python 3.12 and MongoDB 4.4 or newer.


How to use it
-------------

In the toplevel directory of the project there is a requirements.txt file with all the python dependencies, required for this project to run. Install them with

`pip install -r requirements.txt`

You'll also need a working instance of MongoDB, listening on `localhost:27017` - see the [installation instructions](https://www.mongodb.com/docs/manual/installation/).

This project's collections are stored in a database, called `project`. You don't need to create it: MongoDB does that, when the first document is saved.

To run this project with django development server, just go to `project` folder and say:

`DJANGO_DEBUG=1 python manage.py runserver`

and visit http://localhost:8000/api/ url, where you'll find the root of your REST api.

To run the tests, say `python manage.py test` in the same folder. They need MongoDB, too, and use a separate database, called `test_project`.


Configuration
-------------

The project is configured with environment variables:

| Variable | Default | Meaning |
| --- | --- | --- |
| `DJANGO_SECRET_KEY` | random, new in every process | Signing key. Set it to a stable, private value in every real deployment. |
| `DJANGO_DEBUG` | `False` | Set it to `1` for development only. The development server serves static files only in this mode. |
| `DJANGO_ALLOWED_HOSTS` | `localhost,127.0.0.1,[::1]` | Comma-separated host names the site can be reached at. |
| `DJANGO_NUM_PROXIES` | `0` | Number of trusted reverse proxies in front of the site, used to find the client address for throttling. |


Access to the API
-----------------

Anyone can read tools, authors and books, but creating, changing and deleting them requires a token. Users can only be listed with a token.

First create a user (it asks for a password):

`python manage.py createuser martin --email martin@example.com --name "Martin Taylor"`

There's also `python manage.py createsuperuser <username>`. Then log in to get a token (at most 10 requests per minute from an address):

`curl -d "username=martin" --data-urlencode "password=<your password>" http://localhost:8000/api/auth/`

and pass it in a header of each request:

`curl -H "Authorization: Token <your token>" http://localhost:8000/api/user/`

Django admin is not available, because it can't work with users, stored in MongoDB.

Tokens don't expire, so serve the API over HTTPS only.


Project structure
-----------------

The toplevel directory contains a single django project, called, ahem, `project`. Within it there are a per-project folder called `project`, where global settings are stored, and two django app, called `users` and `app`. `users` contains the user model and an example of authentication implementation, while `app` contains several API endpoints, demonstrating DRF-Mongoengine capabilities.
