from django.shortcuts import render, redirect
from django.http import JsonResponse
from django.db import connection
from django.contrib import messages
from recommendations.models import UserFeedback


def home_view(request):
    """Main landing page, visible to both guests and signed-in users."""
    return render(request, 'home.html')


def about_view(request):
    """Public about page explaining how EmotionReco works."""
    return render(request, 'pages/about.html')


def privacy_policy_view(request):
    """Public privacy policy page."""
    return render(request, 'pages/privacy_policy.html')


def terms_view(request):
    """Public terms of use page."""
    return render(request, 'pages/terms.html')


def contact_view(request):
    """Public contact and feedback page."""
    if request.method == 'POST':
        message_text = (request.POST.get('message') or '').strip()
        if not message_text:
            messages.error(request, 'Please write a short message before sending.')
        else:
            if request.user.is_authenticated:
                UserFeedback.objects.create(
                    user=request.user,
                    rating=5,
                    comment=message_text,
                    feedback_type='contact',
                )
            messages.success(request, 'Thanks for reaching out. Your message has been received.')
            return redirect('contact')
    return render(request, 'pages/contact.html')


def health_view(request):
    """Readiness probe endpoint verifying database connectivity."""
    try:
        with connection.cursor() as cursor:
            cursor.execute('SELECT 1')
        return JsonResponse({'status': 'ok', 'database': 'connected'})
    except Exception as exc:
        return JsonResponse({'status': 'error', 'database': str(exc)}, status=503)
