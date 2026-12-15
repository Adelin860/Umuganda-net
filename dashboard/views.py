from django.shortcuts import render
from accounts.decorators import superadmin_required
from agencies.models import Agency, Category


@superadmin_required
def home(request):
    context = {
        'pending': Agency.objects.filter(status='pending').count(),
        'approved': Agency.objects.filter(status='approved').count(),
        'suspended': Agency.objects.filter(status='suspended').count(),
        'categories': Category.objects.count(),
        'recent_agencies': Agency.objects.order_by('-created_at')[:5],
    }
    return render(request, 'dashboard/home.html', context)