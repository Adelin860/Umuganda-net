from django.contrib import admin, messages
from .models import Agency, Category
from . import services


class CategoryInline(admin.TabularInline):
    model = Category
    extra = 1


@admin.register(Agency)
class AgencyAdmin(admin.ModelAdmin):
    list_display = ("short_name", "name", "status", "approved_by", "approved_at")
    list_filter = ("status",)
    search_fields = ("name", "short_name")
    # status can only change through the actions below
    readonly_fields = ("status", "approved_by", "approved_at", "created_at")
    inlines = [CategoryInline]
    actions = ["approve_selected", "reject_selected", "suspend_selected"]

    def has_approve_permission(self, request):
        return request.user.is_superuser

    @admin.action(description="Approve selected agencies", permissions=["approve"])
    def approve_selected(self, request, queryset):
        for agency in queryset:
            services.approve_agency(agency, request.user)
        self.message_user(request, f"{queryset.count()} agency(ies) approved.", messages.SUCCESS)

    @admin.action(description="Reject selected agencies", permissions=["approve"])
    def reject_selected(self, request, queryset):
        for agency in queryset:
            services.reject_agency(agency, request.user)
        self.message_user(request, f"{queryset.count()} agency(ies) rejected.", messages.WARNING)

    @admin.action(description="Suspend selected agencies", permissions=["approve"])
    def suspend_selected(self, request, queryset):
        for agency in queryset:
            services.suspend_agency(agency, request.user)
        self.message_user(request, f"{queryset.count()} agency(ies) suspended.", messages.WARNING)


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ("name", "kind", "agency")
    list_filter = ("kind", "agency")
    search_fields = ("name",)