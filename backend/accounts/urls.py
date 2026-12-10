from django.urls import path

from accounts.views import LoginView, RefreshView

urlpatterns = [
    path("api/auth/login", LoginView.as_view(), name="auth-login"),
    path("api/auth/login/", LoginView.as_view(), name="auth-login-slash"),
    path("api/auth/refresh", RefreshView.as_view(), name="auth-refresh"),
    path("api/auth/refresh/", RefreshView.as_view(), name="auth-refresh-slash"),
]
