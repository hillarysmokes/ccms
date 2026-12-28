import os
from datetime import date, time, timedelta
from decimal import Decimal

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from django.db import connection, transaction
from django.utils import timezone

from apps.admissions.models import RegistrationDraft
from apps.courses.models import Course, Intake


DEMO_GROUP = 'CCMS Demo Students'
USERNAME = 'tendai.demo'
EMAIL = 'tendai.demo@clyixcollege.co.zw'
COURSES = (
    {
        'name': 'Computer Literacy', 'code': 'CLY-CL001', 'months': 3, 'fee': '60.00',
        'requirements': 'Basic reading and writing skills.',
        'modules': ('Introduction to Computers', 'Windows Operating System', 'Microsoft Word',
                    'Microsoft Excel', 'Microsoft PowerPoint', 'Internet and Email'),
        'modes': ('physical', 'online'),
    },
    {
        'name': 'Web Development', 'code': 'CLY-WD002', 'months': 6, 'fee': '150.00',
        'requirements': 'Basic computer literacy.',
        'modules': ('HTML5', 'CSS3', 'JavaScript', 'PHP Fundamentals', 'MySQL',
                    'Website Deployment'),
        'modes': ('physical', 'online'),
    },
    {
        'name': 'Graphic Design', 'code': 'CLY-GD003', 'months': 4, 'fee': '100.00',
        'requirements': 'Basic computer literacy.',
        'modules': ('Design Fundamentals', 'Colour Theory', 'Typography', 'Adobe Photoshop',
                    'CorelDRAW', 'Branding and Visual Identity'),
        'modes': ('physical', 'online'),
    },
    {
        'name': 'Python Programming', 'code': 'CLY-PY004', 'months': 6, 'fee': '120.00',
        'requirements': 'Basic computer literacy.',
        'modules': ('Python Fundamentals', 'Data Types and Structures', 'Control Flow',
                    'Functions and Modules', 'Object-Oriented Programming',
                    'Database Integration', 'Practical Projects'),
        'modes': ('physical', 'online'),
    },
    {
        'name': 'Computer Hardware and Networking', 'code': 'CLY-CH005', 'months': 5,
        'fee': '120.00', 'requirements': 'Basic computer literacy.',
        'modules': ('Computer Hardware', 'Computer Assembly', 'Operating System Installation',
                    'Network Fundamentals', 'IP Addressing', 'Network Configuration',
                    'Troubleshooting'),
        'modes': ('physical', 'hybrid'),
    },
)
MODE_CODES = {'physical': 'PHYS', 'online': 'ONLINE', 'hybrid': 'HYBRID'}


def _end_date(start, months):
    month_index = start.year * 12 + start.month - 1 + months
    return date(month_index // 12, month_index % 12 + 1, start.day) - timedelta(days=1)


class Command(BaseCommand):
    help = 'Create isolated development demo courses, intakes and an applicant draft.'

    def add_arguments(self, parser):
        parser.add_argument('--year', type=int, default=2027, help='Intake year (default: 2027).')

    def handle(self, *args, **options):
        database_name = str(connection.settings_dict['NAME'])
        if not settings.DEBUG or os.environ.get('CCMS_ALLOW_DEMO_DATA') != '1':
            raise CommandError('Demo seeding requires DEBUG=True and CCMS_ALLOW_DEMO_DATA=1.')
        if os.environ.get('CCMS_DEMO_ALLOWED_DATABASE') != database_name:
            raise CommandError(
                'Set CCMS_DEMO_ALLOWED_DATABASE to the exact target database name or path.'
            )
        password = os.environ.get('CCMS_DEMO_PASSWORD')
        if not password:
            raise CommandError('Set CCMS_DEMO_PASSWORD before running this command.')
        year = options['year']
        if not 2000 <= year <= 9998:
            raise CommandError('The intake year must be between 2000 and 9998.')
        user_model = get_user_model()
        try:
            validate_password(password, user_model(username=USERNAME, email=EMAIL))
        except ValidationError as error:
            raise CommandError('Demo password rejected: ' + ' '.join(error.messages)) from error

        with transaction.atomic():
            group, _ = Group.objects.get_or_create(name=DEMO_GROUP)
            student_group, _ = Group.objects.get_or_create(name='Student')
            for role in (group, student_group):
                if role.permissions.exists():
                    raise CommandError(f'The {role.name} group has permissions; refusing to proceed.')
            user = self._get_user(user_model, group, student_group, password)
            courses, intakes = self._get_courses_and_intakes(year)
            draft, created = RegistrationDraft.objects.get_or_create(
                user=user,
                defaults={
                    'full_name': 'Tendai Moyo',
                    'email': EMAIL,
                    'phone': '+263 771 000 001',
                    'gender': 'M',
                    'residential_area': 'Mutoko',
                    'address': 'Mutoko, Zimbabwe',
                    'education_level': 'Ordinary Level',
                    'selected_course': courses['CLY-CL001'],
                    'selected_intake': intakes[('CLY-CL001', 'JAN', 'online')],
                },
            )

        self.stdout.write(self.style.SUCCESS(f'Demo account: {USERNAME} ({EMAIL}).'))
        self.stdout.write('Password: supplied through CCMS_DEMO_PASSWORD (not printed).')
        for data in COURSES:
            self.stdout.write(f"Course: {data['name']} ({data['code']})")
        self.stdout.write(f'Intakes: January and April {year}, per course and delivery mode.')
        self.stdout.write(f"Application draft: {'created' if created else 'preserved'} (ID {draft.pk}).")
        self.stdout.write(
            'No application was submitted and no payment or invoice was created. '
            'The first-deposit requirement remains in force.'
        )
        self.stdout.write(
            'Academic year and nationality are not supported by the current models.'
        )
        if date(year, 1, 10) < timezone.localdate():
            self.stderr.write(
                self.style.WARNING('January intake applications are closed; use --year for a future demo.')
            )
        if not user.check_password(password):
            self.stderr.write(
                self.style.WARNING('The existing demo password was preserved and differs from the supplied value.')
            )

    def _get_user(self, user_model, group, student_group, password):
        matches = list(user_model.objects.filter(username__iexact=USERNAME)[:2])
        if len(matches) > 1:
            raise CommandError('Multiple accounts match the demo username; no records were changed.')
        user = matches[0] if matches else None
        if user:
            if (
                user.username != USERNAME or user.email.lower() != EMAIL
                or not user.is_active or user.is_staff or user.is_superuser
                or not user.groups.filter(pk=group.pk).exists()
                or not user.groups.filter(pk=student_group.pk).exists()
                or user.groups.exclude(pk__in=(group.pk, student_group.pk)).exists()
                or user.user_permissions.exists()
            ):
                raise CommandError('The demo username belongs to an unrelated or privileged account.')
        else:
            if user_model.objects.filter(email__iexact=EMAIL).exists():
                raise CommandError('The demo email is already used by another account.')
            user = user_model.objects.create_user(
                username=USERNAME,
                email=EMAIL,
                first_name='Tendai',
                last_name='Moyo',
                password=password,
            )
            user.groups.add(group, student_group)
        return user

    def _get_courses_and_intakes(self, year):
        courses = {}
        intakes = {}
        for data in COURSES:
            slug = f"demo-{data['code'].lower()}"
            if Course.objects.filter(name__iexact=data['name']).exclude(slug=slug).exists():
                raise CommandError(f"Course name already exists outside the demo: {data['name']}.")
            course, _ = Course.objects.get_or_create(
                slug=slug,
                defaults={
                    'name': data['name'],
                    'short_description': f"Practical {data['name'].lower()} training.",
                    'description': (
                        f"Demo course code: {data['code']}. Duration: {data['months']} months. "
                        'A verified USD 10 first-course deposit is required before submission; '
                        'online payment verification is not yet available.'
                    ),
                    'duration_days': data['months'] * 30,
                    'fee': Decimal(data['fee']),
                    'training_mode': 'hybrid',
                    'entry_requirements': data['requirements'],
                    'syllabus': '\n'.join(data['modules']),
                    'published': True,
                },
            )
            if course.name != data['name']:
                raise CommandError(f'Demo course slug belongs to another course: {slug}.')
            courses[data['code']] = course
            for label, month in (('JAN', 1), ('APR', 4)):
                start = date(year, month, 11)
                opens = date(year - 1, 12, 1) if month == 1 else date(year, 1, 1)
                for mode in data['modes']:
                    code = f"{data['code']}-{year}-{label}-{MODE_CODES[mode]}"
                    intake, _ = Intake.objects.get_or_create(
                        code=code,
                        defaults={
                            'course': course,
                            'start_date': start,
                            'end_date': _end_date(start, data['months']),
                            'training_days': 'Monday-Friday',
                            'start_time': time(9),
                            'end_time': time(12),
                            'venue': 'Online' if mode == 'online' else 'Clyix campus',
                            'max_capacity': 30,
                            'application_open_date': opens,
                            'application_closing_date': start - timedelta(days=1),
                            'training_mode': mode,
                            'status': 'open',
                        },
                    )
                    if intake.course_id != course.pk or intake.training_mode != mode:
                        raise CommandError(f'Demo intake code belongs to another intake: {code}.')
                    intakes[(data['code'], label, mode)] = intake
        return courses, intakes
