

# django-axes ko authenticate() mein request chahiye; Django ka test client.login() request nahi deta.
# Yahan sirf test ke login ko request di jati hai; lockout ke qawaid waise hi lagte hain.
def _client_login(self, **credentials):
    from django.contrib.auth import authenticate
    from django.http import HttpRequest
    request = HttpRequest()
    request.META['REMOTE_ADDR'] = '127.0.0.1'
    user = authenticate(request, **credentials)
    if user:
        self._login(user)
        return True
    return False


from django.test import Client  # noqa: E402

Client.login = _client_login
