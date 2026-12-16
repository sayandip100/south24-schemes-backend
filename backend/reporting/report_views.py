from config.api import api_response
from .report_exports import export_report
from .report_serializers import ReportExportSerializer, ReportFilterSerializer
from .report_services import entry_report, filtered_entries, report_entries, report_snapshot, summary
from .views import AdminAPIView, paginated, validated


class ReportSummaryView(AdminAPIView):
    def get(self, request):
        filters = validated(ReportFilterSerializer, request.query_params)
        with report_snapshot():
            return api_response("Report summary generated successfully", summary(filtered_entries(filters), filters))


class ReportEntryListView(AdminAPIView):
    module = None

    def get(self, request):
        filters = validated(ReportFilterSerializer, request.query_params)
        with report_snapshot():
            entries = filtered_entries(filters, self.module)
            return paginated(request, report_entries(entries), entry_report, "Report generated successfully")


class ReportExportView(AdminAPIView):
    module = None

    def perform_content_negotiation(self, request, force=False):
        # The file_type query selects the download type; errors stay JSON.
        renderer = self.get_renderers()[0]
        return renderer, renderer.media_type

    def get(self, request):
        filters = validated(ReportExportSerializer, request.query_params)
        with report_snapshot():
            return export_report(filtered_entries(filters, self.module), filters)
