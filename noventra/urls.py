from django.urls import path
from hr import views
urlpatterns=[path('',views.index),path('app.js',views.asset,{'name':'app.js'}),path('style.css',views.asset,{'name':'style.css'}),path('health',views.health),path('api/<path:action>',views.api)]
