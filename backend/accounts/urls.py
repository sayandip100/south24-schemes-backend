from django.urls import path

from .views import (
    csrf_view,
    KeepAliveView,
    CurrentUserView,
    LoginView,
    LogoutView,
    PasswordChangeView,
)

urlpatterns = [
    path("keepalive/", KeepAliveView.as_view(), name="keepalive"),
    path("change-password/", PasswordChangeView.as_view(), name="change-password"),
    path("csrf/", csrf_view, name="csrf"),
    path("login/", LoginView.as_view(), name="login"),
    path("logout/", LogoutView.as_view(), name="logout"),
    path("about/", CurrentUserView.as_view(), name="current-user"),
]