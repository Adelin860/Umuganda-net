from rest_framework.throttling import ScopedRateThrottle


class LoginThrottle(ScopedRateThrottle):
    scope_attr = "throttle_scope"


class PublicReportThrottle(ScopedRateThrottle):
    scope_attr = "public_report_scope"


class PublicReportBurstThrottle(ScopedRateThrottle):
    scope_attr = "public_report_burst_scope"


class PublicLookupThrottle(ScopedRateThrottle):
    scope_attr = "throttle_scope"
