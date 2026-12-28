from django.urls import path
from . import views

app_name = 'academics'

urlpatterns = [
    path('', views.dashboard, name='dashboard'),
    path('student/', views.student_academics, name='student-academics'),
    path('intakes/<int:intake_id>/', views.intake_detail, name='intake-detail'),
    path(
        'intakes/<int:intake_id>/assessments/new/',
        views.assessment_create,
        name='assessment-create',
    ),
    path(
        'assessments/<int:assessment_id>/',
        views.assessment_detail,
        name='assessment-detail',
    ),
    path(
        'assessments/<int:assessment_id>/enrollments/<int:enrollment_id>/grade/',
        views.grade_entry,
        name='grade-entry',
    ),
    path(
        'enrollments/<int:enrollment_id>/certificate/issue/',
        views.certificate_issue,
        name='certificate-issue',
    ),
    path(
        'certificates/<int:certificate_id>/',
        views.certificate_download,
        name='certificate-download',
    ),
    path(
        'certificates/<int:certificate_id>/revoke/',
        views.certificate_revoke,
        name='certificate-revoke',
    ),
    path(
        'enrollments/<int:enrollment_id>/attendance/',
        views.attendance_record,
        name='attendance-record',
    ),
]
