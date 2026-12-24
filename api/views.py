from django.contrib.auth import authenticate
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db.models import Q
from django.shortcuts import get_object_or_404
from rest_framework.authentication import TokenAuthentication
from rest_framework.authtoken.models import Token
from rest_framework.decorators import (
    api_view,
    authentication_classes,
    permission_classes,
    throttle_classes,
)
from rest_framework.pagination import PageNumberPagination
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response

from accounts.services import login_block_reason
from agencies.models import Agency, Category
from agencies.services import (
    approve_agency,
    public_agencies as public_agencies_service,
    public_categories as public_categories_service,
    reject_agency,
    suspend_agency,
)
from collection.models import CollectionSchedule
from collection.services import public_schedules, schedule_waste_report
from dashboard.services import admin_summary
from portal.services import agency_summary
from reports.models import Report
from reports.services import (
    ALLOWED_TRANSITIONS,
    assign_agency,
    change_status,
    geojson_for_reports,
    public_stats as public_stats_service,
    report_item_data,
    route_waiting_reports,
)

from .errors import AccountBlocked, InvalidCredentials, InvalidTransition
from .permissions import IsAgencyStaff, IsSuperAdmin
from .serializers import (
    AgencyCreateSerializer,
    AgencyDetailSerializer,
    AgencyPatchSerializer,
    AgencyRejectSerializer,
    AgencyScheduleCreateSerializer,
    AgencySerializer,
    LoginSerializer,
    PublicAgencySerializer,
    PublicCategorySerializer,
    PublicReportCreateSerializer,
    PublicReportDetailSerializer,
    PublicScheduleListSerializer,
    ReportAssignSerializer,
    ReportDetailSerializer,
    ReportItemSerializer,
    ReportStatusUpdateSerializer,
    ScheduleCreateSerializer,
    SchedulePatchSerializer,
    SchedulePublicSerializer,
    ScheduleSerializer,
    UserSerializer,
    agency_data,
    agency_detail_data,
    public_report_detail_data,
    report_detail_data,
    schedule_data,
)
from .throttles import (
    LoginThrottle,
    PublicLookupThrottle,
    PublicReportBurstThrottle,
    PublicReportThrottle,
)


def _page(request, queryset, serializer_class):
    paginator = PageNumberPagination()
    page = paginator.paginate_queryset(queryset, request)
    serializer = serializer_class(page, many=True)
    return paginator.get_paginated_response(serializer.data)


def _apply_report_query(queryset, request):
    search = request.query_params.get("search", "").strip()
    if search:
        queryset = queryset.filter(
            Q(tracking_code__icontains=search)
            | Q(location_text__icontains=search)
            | Q(district__icontains=search)
            | Q(description__icontains=search)
            | Q(category__name__icontains=search)
        )

    ordering = request.query_params.get("ordering", "-created_at")
    if ordering not in {
        "created_at",
        "-created_at",
        "updated_at",
        "-updated_at",
    }:
        ordering = "-created_at"
    return queryset.order_by(ordering)


def _report(pk, agency=None):
    # get_object_or_404 gives agency staff a 404 for foreign reports.
    queryset = Report.objects.select_related("category", "agency")
    if agency is not None:
        queryset = queryset.filter(agency=agency)
    return get_object_or_404(queryset, pk=pk)


def _schedule(pk, agency=None):
    queryset = CollectionSchedule.objects.select_related("agency")
    if agency is not None:
        queryset = queryset.filter(agency=agency)
    return get_object_or_404(queryset, pk=pk)


def _status_error(error):
    message = "; ".join(error.messages)
    if "schedule" in message.lower():
        raise DjangoValidationError(message)
    raise InvalidTransition(message)


@api_view(["POST"])
@authentication_classes([])
@permission_classes([AllowAny])
@throttle_classes([LoginThrottle])
def auth_login(request):
    serializer = LoginSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    user = authenticate(
        username=serializer.validated_data["username"],
        password=serializer.validated_data["password"],
    )
    if user is None:
        raise InvalidCredentials(
            "Username or password is incorrect. Use your username, not your email."
        )

    reason = login_block_reason(user)
    if reason:
        raise AccountBlocked(reason)

    # get_or_create reuses the existing token for this user.
    token, _created = Token.objects.get_or_create(user=user)
    return Response(
        {
            "token": token.key,
            "user": UserSerializer(user).data,
        }
    )


@api_view(["POST"])
@authentication_classes([TokenAuthentication])
@permission_classes([IsAuthenticated])
def auth_logout(request):
    request.auth.delete()
    return Response(status=204)


@api_view(["GET"])
@authentication_classes([TokenAuthentication])
@permission_classes([IsAuthenticated])
def me(request):
    return Response(UserSerializer(request.user).data)


@api_view(["GET"])
@authentication_classes([])
@permission_classes([AllowAny])
def public_stats(request):
    return Response(public_stats_service())


@api_view(["GET"])
@authentication_classes([])
@permission_classes([AllowAny])
def public_categories(request):
    return Response(
        PublicCategorySerializer(public_categories_service(), many=True).data
    )


@api_view(["GET"])
@authentication_classes([])
@permission_classes([AllowAny])
def public_agencies(request):
    return Response(
        PublicAgencySerializer(public_agencies_service(), many=True).data
    )


@api_view(["POST"])
@authentication_classes([])
@permission_classes([AllowAny])
@throttle_classes([PublicReportThrottle, PublicReportBurstThrottle])
def public_report_create(request):
    if request.data.get("website"):
        return Response({"tracking_code": "UMG-HONEYPOT"}, status=201)

    serializer = PublicReportCreateSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    report = serializer.save()
    return Response({"tracking_code": report.tracking_code}, status=201)


@api_view(["GET"])
@authentication_classes([])
@permission_classes([AllowAny])
@throttle_classes([PublicLookupThrottle])
def public_report_lookup(request, code):
    report = get_object_or_404(
        Report.objects.select_related("category", "agency"),
        tracking_code__iexact=code,
    )
    data = public_report_detail_data(report, request)
    return Response(PublicReportDetailSerializer(data).data)


@api_view(["GET"])
@authentication_classes([])
@permission_classes([AllowAny])
def public_schedule_list(request):
    queryset = public_schedules(
        district=request.query_params.get("district", ""),
        weekday=request.query_params.get("weekday", ""),
    )
    return Response(
        PublicScheduleListSerializer(queryset, many=True).data
    )


@api_view(["GET"])
@authentication_classes([TokenAuthentication])
@permission_classes([IsAgencyStaff])
def agency_summary_view(request):
    agency = request.user.profile.agency
    data = agency_summary(
        agency,
        request.query_params.get("range", "30d"),
    )
    return Response(data)


@api_view(["GET"])
@authentication_classes([TokenAuthentication])
@permission_classes([IsAgencyStaff])
def agency_report_list(request):
    agency = request.user.profile.agency
    queryset = Report.objects.filter(agency=agency)
    status = request.query_params.get("status")
    category = request.query_params.get("category")
    if status in dict(Report.STATUS_CHOICES):
        queryset = queryset.filter(status=status)
    if category:
        queryset = queryset.filter(category_id=category)
    queryset = _apply_report_query(
        queryset.select_related("category", "agency"),
        request,
    )
    return _page(request, queryset, ReportItemSerializer)


@api_view(["GET"])
@authentication_classes([TokenAuthentication])
@permission_classes([IsAgencyStaff])
def agency_report_detail(request, pk):
    agency = request.user.profile.agency
    report = _report(pk, agency=agency)
    data = report_detail_data(report, request)
    return Response(ReportDetailSerializer(data).data)


@api_view(["POST"])
@authentication_classes([TokenAuthentication])
@permission_classes([IsAgencyStaff])
def agency_report_status(request, pk):
    agency = request.user.profile.agency
    report = _report(pk, agency=agency)
    serializer = ReportStatusUpdateSerializer(
        data=request.data,
        context={"report": report},
    )
    serializer.is_valid(raise_exception=True)
    status = serializer.validated_data["status"]
    note = serializer.validated_data.get("note", "")
    try:
        if status == "scheduled":
            schedule = get_object_or_404(
                CollectionSchedule,
                pk=serializer.validated_data["schedule_id"],
                agency=agency,
                district=report.district,
                active=True,
            )
            schedule_waste_report(report, schedule, request.user)
        else:
            change_status(report, status, request.user, note=note)
    except DjangoValidationError as error:
        _status_error(error)
    data = report_detail_data(report, request)
    return Response(ReportDetailSerializer(data).data)


@api_view(["GET"])
@authentication_classes([TokenAuthentication])
@permission_classes([IsAgencyStaff])
def agency_report_map(request):
    agency = request.user.profile.agency
    queryset = Report.objects.filter(agency=agency)
    return Response(
        geojson_for_reports(
            queryset,
            bbox=request.query_params.get("bbox"),
        )
    )


@api_view(["GET", "POST"])
@authentication_classes([TokenAuthentication])
@permission_classes([IsAgencyStaff])
def agency_schedule_list(request):
    agency = request.user.profile.agency
    if request.method == "POST":
        serializer = AgencyScheduleCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        schedule = CollectionSchedule.objects.create(
            agency=agency,
            **serializer.validated_data,
        )
        return Response(
            ScheduleSerializer(schedule_data(schedule)).data,
            status=201,
        )

    queryset = CollectionSchedule.objects.filter(agency=agency)
    district = request.query_params.get("district")
    if district:
        queryset = queryset.filter(district__icontains=district)
    return _page(request, queryset, ScheduleSerializer)


@api_view(["POST"])
@authentication_classes([TokenAuthentication])
@permission_classes([IsAgencyStaff])
def agency_schedule_create(request):
    agency = request.user.profile.agency
    serializer = AgencyScheduleCreateSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    schedule = CollectionSchedule.objects.create(
        agency=agency,
        **serializer.validated_data,
    )
    return Response(
        ScheduleSerializer(schedule_data(schedule)).data,
        status=201,
    )


@api_view(["GET", "PATCH"])
@authentication_classes([TokenAuthentication])
@permission_classes([IsAgencyStaff])
def agency_schedule_detail(request, pk):
    agency = request.user.profile.agency
    schedule = _schedule(pk, agency=agency)
    if request.method == "PATCH":
        serializer = SchedulePatchSerializer(data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        for field, value in serializer.validated_data.items():
            setattr(schedule, field, value)
        schedule.save()
    return Response(ScheduleSerializer(schedule_data(schedule)).data)


@api_view(["GET"])
@authentication_classes([TokenAuthentication])
@permission_classes([IsSuperAdmin])
def admin_summary_view(request):
    data = admin_summary(request.query_params.get("range", "30d"))
    return Response(data)


@api_view(["GET"])
@authentication_classes([TokenAuthentication])
@permission_classes([IsSuperAdmin])
def admin_report_list(request):
    queryset = Report.objects.select_related("category", "agency")
    status = request.query_params.get("status")
    agency = request.query_params.get("agency")
    category = request.query_params.get("category")
    district = request.query_params.get("district")
    unassigned = request.query_params.get("unassigned")
    if status in dict(Report.STATUS_CHOICES):
        queryset = queryset.filter(status=status)
    if agency:
        queryset = queryset.filter(agency_id=agency)
    if category:
        queryset = queryset.filter(category_id=category)
    if district:
        queryset = queryset.filter(district__icontains=district)
    if unassigned == "true":
        queryset = queryset.filter(agency__isnull=True)
    queryset = _apply_report_query(queryset, request)
    return _page(request, queryset, ReportItemSerializer)


@api_view(["GET"])
@authentication_classes([TokenAuthentication])
@permission_classes([IsSuperAdmin])
def admin_report_detail(request, pk):
    report = _report(pk)
    return Response(
        ReportDetailSerializer(report_detail_data(report, request)).data
    )


@api_view(["POST"])
@authentication_classes([TokenAuthentication])
@permission_classes([IsSuperAdmin])
def admin_report_status(request, pk):
    report = _report(pk)
    serializer = ReportStatusUpdateSerializer(
        data=request.data,
        context={"report": report},
    )
    serializer.is_valid(raise_exception=True)
    status = serializer.validated_data["status"]
    note = serializer.validated_data.get("note", "")
    try:
        if status == "scheduled":
            schedule = get_object_or_404(
                CollectionSchedule,
                pk=serializer.validated_data["schedule_id"],
                agency=report.agency,
                district=report.district,
                active=True,
            )
            schedule_waste_report(report, schedule, request.user)
        else:
            change_status(report, status, request.user, note=note)
    except DjangoValidationError as error:
        _status_error(error)
    return Response(
        ReportDetailSerializer(report_detail_data(report, request)).data
    )


@api_view(["POST"])
@authentication_classes([TokenAuthentication])
@permission_classes([IsSuperAdmin])
def admin_report_assign(request, pk):
    report = _report(pk)
    serializer = ReportAssignSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    assign_agency(
        report,
        serializer.validated_data["agency"],
        request.user,
    )
    return Response(
        ReportDetailSerializer(report_detail_data(report, request)).data
    )


@api_view(["POST"])
@authentication_classes([TokenAuthentication])
@permission_classes([IsSuperAdmin])
def admin_route_waiting(request, agency_pk):
    agency = get_object_or_404(Agency, pk=agency_pk)
    count = route_waiting_reports(agency, request.user)
    return Response({"assigned": count})


@api_view(["GET"])
@authentication_classes([TokenAuthentication])
@permission_classes([IsSuperAdmin])
def admin_report_map(request):
    queryset = Report.objects.select_related("category", "agency")
    status = request.query_params.get("status")
    agency = request.query_params.get("agency")
    category = request.query_params.get("category")
    district = request.query_params.get("district")
    unassigned = request.query_params.get("unassigned")
    if status in dict(Report.STATUS_CHOICES):
        queryset = queryset.filter(status=status)
    if agency:
        queryset = queryset.filter(agency_id=agency)
    if category:
        queryset = queryset.filter(category_id=category)
    if district:
        queryset = queryset.filter(district__icontains=district)
    if unassigned == "true":
        queryset = queryset.filter(agency__isnull=True)
    return Response(
        geojson_for_reports(
            queryset,
            bbox=request.query_params.get("bbox"),
        )
    )


@api_view(["GET", "POST"])
@authentication_classes([TokenAuthentication])
@permission_classes([IsSuperAdmin])
def admin_agency_list(request):
    if request.method == "POST":
        serializer = AgencyCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        agency = Agency.objects.create(
            status="pending",
            **serializer.validated_data,
        )
        return Response(
            AgencySerializer(agency_data(agency)).data,
            status=201,
        )

    queryset = Agency.objects.all()
    status = request.query_params.get("status")
    if status in dict(Agency.STATUS_CHOICES):
        queryset = queryset.filter(status=status)
    data = [agency_data(agency) for agency in queryset.order_by("short_name")]
    return Response(AgencySerializer(data, many=True).data)


@api_view(["POST"])
@authentication_classes([TokenAuthentication])
@permission_classes([IsSuperAdmin])
def admin_agency_create(request):
    serializer = AgencyCreateSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    agency = Agency.objects.create(
        status="pending",
        **serializer.validated_data,
    )
    return Response(
        AgencySerializer(agency_data(agency)).data,
        status=201,
    )


@api_view(["GET", "PATCH"])
@authentication_classes([TokenAuthentication])
@permission_classes([IsSuperAdmin])
def admin_agency_detail(request, pk):
    agency = get_object_or_404(Agency, pk=pk)
    if request.method == "PATCH":
        serializer = AgencyPatchSerializer(data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        for field, value in serializer.validated_data.items():
            setattr(agency, field, value)
        agency.save()
    return Response(
        AgencyDetailSerializer(agency_detail_data(agency)).data
    )


@api_view(["POST"])
@authentication_classes([TokenAuthentication])
@permission_classes([IsSuperAdmin])
def admin_agency_approve(request, pk):
    agency = get_object_or_404(Agency, pk=pk)
    approve_agency(agency, request.user)
    return Response(AgencySerializer(agency_data(agency)).data)


@api_view(["POST"])
@authentication_classes([TokenAuthentication])
@permission_classes([IsSuperAdmin])
def admin_agency_reject(request, pk):
    agency = get_object_or_404(Agency, pk=pk)
    serializer = AgencyRejectSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    reject_agency(agency, request.user, serializer.validated_data["reason"])
    return Response(AgencySerializer(agency_data(agency)).data)


@api_view(["POST"])
@authentication_classes([TokenAuthentication])
@permission_classes([IsSuperAdmin])
def admin_agency_suspend(request, pk):
    agency = get_object_or_404(Agency, pk=pk)
    suspend_agency(agency, request.user)
    return Response(AgencySerializer(agency_data(agency)).data)


@api_view(["GET", "POST"])
@authentication_classes([TokenAuthentication])
@permission_classes([IsSuperAdmin])
def admin_schedule_list(request):
    if request.method == "POST":
        serializer = ScheduleCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        schedule = CollectionSchedule.objects.create(
            **serializer.validated_data
        )
        return Response(
            ScheduleSerializer(schedule_data(schedule)).data,
            status=201,
        )
    queryset = CollectionSchedule.objects.select_related("agency").order_by(
        "district", "weekday", "time_window"
    )
    return _page(request, queryset, ScheduleSerializer)


@api_view(["GET", "PATCH"])
@authentication_classes([TokenAuthentication])
@permission_classes([IsSuperAdmin])
def admin_schedule_detail(request, pk):
    schedule = _schedule(pk)
    if request.method == "PATCH":
        serializer = SchedulePatchSerializer(data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        for field, value in serializer.validated_data.items():
            setattr(schedule, field, value)
        schedule.save()
    return Response(ScheduleSerializer(schedule_data(schedule)).data)


auth_login.cls.throttle_scope = "login"
public_report_create.cls.public_report_scope = "public_report"
public_report_create.cls.public_report_burst_scope = "public_report_burst"
public_report_lookup.cls.throttle_scope = "public_lookup"
