import hashlib

from django.core.cache import cache
from django.core.paginator import Paginator
from django.db.models import Count, F, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_GET, require_http_methods

from apps.courses.models import Course, Intake

from .forms import ContactForm
from .models import Announcement, CollegePage, CourseCategory, FAQ


def _published_announcements():
    now = timezone.now()
    return Announcement.objects.filter(
        published=True,
    ).filter(
        Q(published_date__isnull=True) | Q(published_date__lte=now)
    )


def _available_intakes():
    today = timezone.localdate()
    return Intake.objects.filter(
        course__published=True,
        status__in=('open', 'almost_full'),
        application_closing_date__gte=today,
    ).filter(
        Q(application_open_date__isnull=True)
        | Q(application_open_date__lte=today)
    ).annotate(
        enrolled_count=Count(
            'enrollments',
            filter=Q(enrollments__status='enrolled'),
        )
    ).filter(
        max_capacity__gt=F('enrolled_count')
    ).select_related('course', 'course__category', 'instructor').order_by(
        'start_date'
    )


@require_GET
def home(request):
    context = {
        'featured_courses': Course.objects.filter(
            published=True
        ).select_related('category').order_by('-featured', 'name')[:3],
        'upcoming_intakes': _available_intakes()[:3],
        'announcements': _published_announcements()[:3],
        'course_count': Course.objects.filter(published=True).count(),
    }
    return render(request, 'public/home.html', context)


@require_GET
def about(request):
    page = CollegePage.objects.filter(slug='about', published=True).first()
    return render(request, 'public/content_page.html', {
        'page': page,
        'title': page.title if page else 'About the College',
    })


@require_GET
def course_list(request):
    courses = Course.objects.filter(published=True).select_related('category')
    query = request.GET.get('q', '').strip()[:100]
    category_slug = request.GET.get('category', '').strip()[:100]
    if query:
        courses = courses.filter(
            Q(name__icontains=query)
            | Q(short_description__icontains=query)
            | Q(description__icontains=query)
        )
    if category_slug:
        courses = courses.filter(category__slug=category_slug)
    paginator = Paginator(courses.order_by('name'), 9)
    return render(request, 'public/course_list.html', {
        'page_obj': paginator.get_page(request.GET.get('page')),
        'categories': CourseCategory.objects.filter(
            courses__published=True
        ).distinct(),
        'query': query,
        'selected_category': category_slug,
    })


@require_GET
def course_detail(request, slug):
    course = get_object_or_404(
        Course.objects.filter(published=True).select_related('category'),
        slug=slug,
    )
    return render(request, 'public/course_detail.html', {
        'course': course,
        'intakes': _available_intakes().filter(course=course),
    })


@require_GET
def category_list(request):
    categories = CourseCategory.objects.filter(
        courses__published=True
    ).distinct().order_by('name')
    return render(request, 'public/category_list.html', {
        'categories': categories,
    })


@require_GET
def category_detail(request, slug):
    category = get_object_or_404(CourseCategory, slug=slug)
    courses = Course.objects.filter(
        category=category,
        published=True,
    ).order_by('name')
    return render(request, 'public/category_detail.html', {
        'category': category,
        'page_obj': Paginator(courses, 9).get_page(request.GET.get('page')),
    })


@require_GET
def intake_list(request):
    query = _available_intakes()
    course_id = request.GET.get('course', '').strip()
    if course_id.isdigit():
        query = query.filter(course_id=int(course_id))
    return render(request, 'public/intake_list.html', {
        'page_obj': Paginator(query, 12).get_page(request.GET.get('page')),
        'courses': Course.objects.filter(
            published=True
        ).order_by('name'),
        'selected_course': course_id,
    })


@require_GET
def announcement_list(request):
    query = _published_announcements()
    category = request.GET.get('category', '').strip()
    if category in dict(Announcement.CATEGORY_CHOICES):
        query = query.filter(category=category)
    return render(request, 'public/announcement_list.html', {
        'page_obj': Paginator(
            query.select_related().order_by('-published_date', '-created_at'),
            10,
        ).get_page(request.GET.get('page')),
        'selected_category': category,
        'categories': Announcement.CATEGORY_CHOICES,
    })


@require_GET
def announcement_detail(request, slug):
    announcement = get_object_or_404(
        _published_announcements(),
        slug=slug,
    )
    return render(request, 'public/announcement_detail.html', {
        'announcement': announcement,
    })


@require_GET
def faq_list(request):
    return render(request, 'public/faq_list.html', {
        'faqs': FAQ.objects.filter(published=True),
    })


@require_GET
def content_page(request, slug):
    page = CollegePage.objects.filter(slug=slug, published=True).first()
    titles = {
        'admissions': 'Admissions',
        'application-instructions': 'Application instructions',
        'privacy': 'Privacy policy',
        'terms': 'Terms and conditions',
    }
    return render(request, 'public/content_page.html', {
        'page': page,
        'title': page.title if page else titles.get(slug, 'College information'),
        'page_slug': slug,
    })


def _contact_limit_exceeded(request):
    address = request.META.get('REMOTE_ADDR', 'unknown')
    digest = hashlib.sha256(address.encode('utf-8')).hexdigest()
    key = f'contact-form:{digest}'
    if cache.add(key, 1, timeout=300):
        return False
    try:
        count = cache.incr(key)
    except ValueError:
        cache.add(key, 1, timeout=300)
        return False
    return count > 5


@require_http_methods(['GET', 'POST'])
def contact(request):
    form = ContactForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        if _contact_limit_exceeded(request):
            form.add_error(
                None,
                'Too many messages have been sent. Please try again later.',
            )
        else:
            form.save()
            return redirect('website:contact-success')
    return render(request, 'public/contact.html', {'form': form})


@require_GET
def contact_success(request):
    return render(request, 'public/contact_success.html')
