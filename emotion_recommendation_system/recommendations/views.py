from django.shortcuts import render, get_object_or_404, redirect
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from .models import RecommendationItem, UserRecommendation, UserFeedback
from .recommendation_engine import RecommendationEngine

@login_required
def recommendations_list(request):
    """Display personalized recommendations"""
    engine = RecommendationEngine(request.user)
    recommendations = engine.get_recommendations(limit=10)
    return render(request, 'recommendations/list.html', {'recommendations': recommendations})

@login_required
def recommendation_history(request):
    """User's recommendation history"""
    history = UserRecommendation.objects.filter(user=request.user).order_by('-recommended_at')[:50]
    return render(request, 'recommendations/history.html', {'history': history})

@login_required
def open_recommendation(request, rec_id):
    """Mark a recommendation as viewed/clicked and redirect to its destination URL."""
    rec = get_object_or_404(UserRecommendation, id=rec_id, user=request.user)
    if not rec.viewed or not rec.clicked:
        rec.viewed = True
        rec.clicked = True
        rec.save(update_fields=['viewed', 'clicked'])
    return redirect(rec.item.content_url)


@login_required
def feedback_view(request, item_id):
    """Submit feedback for a recommendation"""
    item = get_object_or_404(RecommendationItem, id=item_id)
    if request.method == 'POST':
        try:
            rating = int(request.POST.get('rating', 0))
        except (TypeError, ValueError):
            rating = 0

        if not 1 <= rating <= 5:
            messages.error(request, 'Please select a rating between 1 and 5.')
            return render(request, 'recommendations/feedback.html', {'item': item})

        comment = request.POST.get('comment', '').strip()
        user_rec = UserRecommendation.objects.filter(
            user=request.user,
            item=item,
        ).order_by('-recommended_at').first()

        UserFeedback.objects.create(
            user=request.user,
            recommendation=user_rec,
            rating=rating,
            comment=comment,
            feedback_type='recommendation'
        )
        messages.success(request, 'Feedback submitted successfully!')
        return redirect('recommendations:list')
    return render(request, 'recommendations/feedback.html', {'item': item})
