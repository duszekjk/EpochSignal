from django.urls import path
from . import views

app_name = 'training_monitor'
urlpatterns = [
    path('', views.home, name='home'),
    path('projects/', views.projects, name='projects'),
    path('projects/<slug:project>/', views.versions, name='versions'),
    path('projects/<slug:project>/<slug:version>/', views.detail, name='detail'),
    path('api/update/', views.update, name='update'),
    path('api/heartbeat/', views.heartbeat, name='heartbeat'),
]
