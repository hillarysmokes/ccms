# CCMS 2.0 - Phase 2 (Public Website) Getting Started Guide

## Foundation Phase ✅ Complete

The Django project foundation is fully established and validated. All infrastructure, models, and configuration are in place. The database is initialized and the application passes all Django system checks.

### What Was Accomplished in Phase 1

- ✅ Django 5.1 project with proper settings management
- ✅ 14 application modules scaffolded and configured
- ✅ Core models created (Settings, AuditLog, base classes)
- ✅ Database configuration (SQLite dev, MySQL production-ready)
- ✅ Audit trail infrastructure for compliance
- ✅ Security configuration and CSRF/XSS protection
- ✅ DirectAdmin/Passenger WSGI compatibility
- ✅ Environment-based configuration framework
- ✅ Initial migrations applied
- ✅ Superuser created for testing

### Current Project State

**Database:** SQLite (db.sqlite3) with schema applied  
**Admin User:** `admin` / password prompt  
**Running:** `python manage.py runserver` starts the dev server  
**Project Root:** `/workspaces/ccms/`

## Phase 2: Public Website - Implementation Roadmap

The public-facing website module will implement the college's web presence: courses, announcements, intakes, and student access to registration/login.

### Models to Create

Create in `apps/website/models.py`:

```python
# CourseCategory
- name: CharField
- slug: SlugField (unique)
- description: TextField
- created_at, updated_at: auto timestamps

# Announcement
- title: CharField
- slug: SlugField
- category: CharField (announcements, news, events)
- excerpt: CharField
- body: TextField
- published: BooleanField
- featured: BooleanField
- published_date: DateTimeField (can be future-dated)
- created_at, updated_at: auto timestamps

# ContactSubmission
- name: CharField
- email: EmailField
- phone: CharField (optional)
- subject: CharField
- message: TextField
- created_at: auto
- responded: BooleanField (default=False)
```

### Views to Implement

Create in `apps/website/views.py`:

1. **Homepage** (/)
   - Display college name, tagline, logo
   - Feature carousel/banner
   - Upcoming intakes preview
   - Latest announcements
   - Quick links to login/registration
   - Call-to-action buttons

2. **About Page** (/about/)
   - College information from Settings model
   - Contact details
   - College mission/vision

3. **Courses Catalogue** (/courses/)
   - List all published courses
   - Filter by category
   - Search functionality
   - Pagination
   - Course cards with:
     - Course name, description
     - Duration, mode (online/physical/hybrid)
     - Price/fee
     - Link to course detail

4. **Course Detail** (/courses/<slug>/)
   - Full course information
   - Syllabus
   - Target audience
   - Entry requirements
   - Learning outcomes
   - Available intakes
   - "Apply Now" button

5. **Intakes & Timetable** (/intakes/)
   - List open/available intakes
   - Filter by course, date range
   - Intake details:
     - Course name
     - Start/end dates
     - Training times
     - Venue
     - Available spots/capacity
     - Apply button

6. **Announcements** (/announcements/)
   - Published announcements only
   - Featured announcements highlighted
   - Pagination
   - Category filtering
   - Detail view for each announcement

7. **Contact Page** (/contact/)
   - Contact form with:
     - Name, email, phone, subject, message
     - Validation and CSRF protection
   - Stored contact submissions to database
   - Success message after submission
   - Display college contact info from Settings

8. **Student Login** (/login/)
   - Direct students to accounts app
   - Or implement simple redirect

9. **Admin Login** (/admin/)
   - Redirect to Django admin

### Templates to Create

Create in `templates/`:

```
base/
├── base.html                # Main template with navbar, footer
├── navbar.html             # Navigation bar
├── footer.html             # Footer with contact info
└── messages.html           # Django messages display

public/
├── home.html               # Homepage
├── about.html              # About page
├── courses_list.html       # Courses catalogue
├── course_detail.html      # Individual course
├── intakes.html            # Intakes & timetable
├── announcements_list.html # Announcements
├── announcement_detail.html# Individual announcement
└── contact.html            # Contact form
```

### Static Files

Create in `static/`:

```
css/
├── bootstrap-custom.css    # Custom Bootstrap overrides
├── styles.css              # Main stylesheet
└── responsive.css          # Mobile-first responsive

js/
├── main.js                 # General utilities
├── form-validation.js      # Client-side validation
└── ui.js                   # UI interactions

images/
├── logo.png                # College logo placeholder
├── banner.jpg              # Homepage banner
└── icons/                  # UI icons
```

### URL Patterns

Add to `apps/website/urls.py`:

```python
from django.urls import path
from . import views

app_name = 'website'

urlpatterns = [
    # Public pages
    path('', views.HomePage.as_view(), name='home'),
    path('about/', views.AboutPage.as_view(), name='about'),
    path('contact/', views.ContactPage.as_view(), name='contact'),
    
    # Courses
    path('courses/', views.CoursesListView.as_view(), name='courses'),
    path('courses/<slug:slug>/', views.CourseDetailView.as_view(), name='course-detail'),
    
    # Course categories
    path('categories/', views.CategoriesListView.as_view(), name='categories'),
    path('categories/<slug:slug>/', views.CategoryDetailView.as_view(), name='category-detail'),
    
    # Intakes & timetable
    path('intakes/', views.IntakesListView.as_view(), name='intakes'),
    
    # Announcements
    path('announcements/', views.AnnouncementsListView.as_view(), name='announcements'),
    path('announcements/<slug:slug>/', views.AnnouncementDetailView.as_view(), name='announcement-detail'),
]
```

### Design Considerations

1. **Responsive Design:** Mobile-first Bootstrap 5 implementation
2. **Performance:** Template caching, database query optimization
3. **Accessibility:** ARIA labels, semantic HTML, keyboard navigation
4. **SEO:** Proper titles, meta descriptions, URL slugs
5. **Professional Look:** Avoid generic Bootstrap appearance
   - Custom color scheme (education-focused)
   - Professional typography
   - Appropriate imagery
   - Clear call-to-action buttons
   - Good spacing and visual hierarchy

### Admin Configuration

Add to `apps/website/admin.py`:

```python
from django.contrib import admin
from .models import CourseCategory, Announcement, ContactSubmission

@admin.register(CourseCategory)
class CourseCategoryAdmin(admin.ModelAdmin):
    prepopulated_fields = {'slug': ('name',)}
    list_display = ('name', 'created_at')

@admin.register(Announcement)
class AnnouncementAdmin(admin.ModelAdmin):
    prepopulated_fields = {'slug': ('title',)}
    list_display = ('title', 'category', 'published_date', 'featured', 'published')
    list_filter = ('category', 'published', 'featured', 'published_date')
    search_fields = ('title', 'body')

@admin.register(ContactSubmission)
class ContactSubmissionAdmin(admin.ModelAdmin):
    readonly_fields = ('created_at',)
    list_display = ('name', 'email', 'subject', 'created_at', 'responded')
    list_filter = ('responded', 'created_at')
```

## Implementation Steps

### 1. Create Models (1-2 hours)
- Create CourseCategory, Announcement, ContactSubmission in website app
- Run migrations
- Create admin configuration

### 2. Create Templates (2-3 hours)
- Build base template with navbar and footer
- Create all public page templates
- Add Bootstrap 5 styling and responsive design
- Create form templates for contact page

### 3. Implement Views (2-3 hours)
- Create class-based views for each page
- Add context processors for dynamic content
- Implement search/filter functionality
- Add pagination

### 4. URL Configuration (30 minutes)
- Configure all URL patterns
- Test all routes

### 5. Static Files & Styling (1-2 hours)
- Create custom CSS
- Add responsive breakpoints
- Professional design refinement

### 6. Testing (1-2 hours)
- Test all pages load correctly
- Test announcements filtering
- Test course listing and detail views
- Test contact form submission

### 7. Admin Interface (1 hour)
- Register models in Django admin
- Configure inline editing
- Set up list filters and search

## Important Notes

**Do Not Implement Yet:**
- Student registration (Phase 3: Admissions)
- Payment processing (Phase 4: Finance)
- Student portal (Phase 5)
- Academic records (Phase 6)

**Link to These Later:**
- Registration/Login buttons → apps/accounts/ (Phase 2+)
- Apply Now → apps/admissions/ (Phase 3)
- Payment → apps/payments/ (Phase 4)

**Data Dependencies:**
- Courses must exist before Phase 2 is complete
- Intakes depend on courses existing (might defer to Phase 3)
- Announcements can be created by admin immediately

## Expected Outcome

By end of Phase 2:

✅ Fully functional public website
✅ Course listing and filtering
✅ Announcement management
✅ Contact form with database storage
✅ Professional responsive design
✅ Admin interface for managing content
✅ Ready for Phase 3 (student admissions)

**Phase 2 Duration:** 1-2 weeks (depending on design complexity)
**Next Phase:** Phase 3 - Student Registration and Admissions

---

**To Start Phase 2:**

1. Review this guide thoroughly
2. Run `python manage.py startapp website` (already done)
3. Create models in apps/website/models.py
4. Create views in apps/website/views.py
5. Create templates in templates/ directory
6. Configure URLs
7. Test all pages

Questions? Refer to:
- Django documentation: https://docs.djangoproject.com/
- Bootstrap 5: https://getbootstrap.com/docs/5.0/
- Project specification: See pasted project spec
