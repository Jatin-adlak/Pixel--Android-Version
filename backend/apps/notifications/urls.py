from django.urls import path

from . import views

urlpatterns = [
    path("notifications/", views.InboxView.as_view()),
    path("notifications/read-all/", views.ReadAllView.as_view()),
    path("notifications/preferences/", views.PreferencesView.as_view()),
    path("notifications/devices/<uuid:installation_id>/", views.DeviceView.as_view()),
    path("notifications/<uuid:pk>/", views.NotificationView.as_view()),
    path("spotlights/<uuid:pk>/reminder/", views.ReminderView.as_view()),
]
