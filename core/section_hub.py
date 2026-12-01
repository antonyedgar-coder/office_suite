"""Card landing pages for the sidebar sections."""

from __future__ import annotations

from django.core.exceptions import PermissionDenied
from django.shortcuts import render

from core.settings_hub import SettingsCard, SettingsSection


def render_section_hub(request, *, title, intro, sections):
    sections = [section for section in sections if section and section.cards]
    if not sections:
        raise PermissionDenied
    return render(
        request,
        "includes/section_hub.html",
        {"hub_title": title, "hub_intro": intro, "sections": sections},
    )


def _card(title, description, url_name, icon, icon_bg):
    return SettingsCard(
        title=title,
        description=description,
        url_name=url_name,
        icon=icon,
        icon_bg=icon_bg,
    )


def _section(title, cards):
    cards = tuple(card for card in cards if card)
    if not cards:
        return None
    return SettingsSection(title, cards)


def masters_sections(user):
    from masters.master_request_service import user_can_view_master_requests

    cards = []
    if user_can_view_master_requests(user):
        cards.append(
            _card(
                "Master requests",
                "Requests to add or change master records.",
                "master_request_list",
                "bi-send",
                "settings-icon-blue",
            )
        )
    if user.is_superuser or user.has_perm("masters.view_client"):
        cards.append(
            _card(
                "Client Master",
                "Client records.",
                "client_list",
                "bi-people",
                "settings-icon-teal",
            )
        )
    if user.is_superuser or user.has_perm("masters.approve_client"):
        cards.append(
            _card(
                "Client approvals",
                "Clients waiting for approval.",
                "client_pending_list",
                "bi-patch-check",
                "settings-icon-green",
            )
        )
    if user.is_superuser or user.has_perm("masters.view_clientportalcredential"):
        cards.append(
            _card(
                "Password management",
                "Portal passwords saved for clients.",
                "portal_password_list",
                "bi-key",
                "settings-icon-orange",
            )
        )
    if user.is_superuser or user.has_perm("masters.view_directormapping"):
        cards.append(
            _card(
                "Director Mapping",
                "Directors linked to clients.",
                "director_list",
                "bi-diagram-3",
                "settings-icon-indigo",
            )
        )
    section = _section("Masters", cards)
    return [section] if section else []


def tasks_sections(user):
    cards = [
        _card(
            "Notification",
            "Task alerts.",
            "notification_list",
            "bi-bell",
            "settings-icon-orange",
        ),
        _card(
            "My task",
            "Tasks assigned to you.",
            "task_my_list",
            "bi-person-workspace",
            "settings-icon-blue",
        ),
    ]
    if user.is_superuser or user.has_perm("tasks.add_task"):
        cards.insert(
            1,
            _card(
                "New task",
                "Create a task.",
                "task_create",
                "bi-plus-circle",
                "settings-icon-green",
            ),
        )
    if user.is_superuser or user.has_perm("tasks.view_task"):
        cards.append(
            _card(
                "All task",
                "Every task you can see.",
                "task_list",
                "bi-list-task",
                "settings-icon-teal",
            )
        )
    if user.is_superuser or user.has_perm("tasks.verify_task"):
        cards.append(
            _card(
                "Verify queue",
                "Tasks waiting for verification.",
                "task_verify_queue",
                "bi-patch-check",
                "settings-icon-purple",
            )
        )
    if user.is_superuser or user.has_perm("tasks.check_documents"):
        cards.append(
            _card(
                "Document check",
                "Tasks waiting for a document check.",
                "task_document_check_queue",
                "bi-file-earmark-check",
                "settings-icon-indigo",
            )
        )
    if user.is_superuser or user.has_perm("tasks.view_task"):
        cards.append(
            _card(
                "Task report",
                "Task list for the dates you choose.",
                "task_report",
                "bi-file-earmark-spreadsheet",
                "settings-icon-amber",
            )
        )
    if user.is_superuser or user.has_perm("tasks.manage_task_billing"):
        cards.append(
            _card(
                "Task billing",
                "Fees and billing status for tasks.",
                "task_billing_report",
                "bi-receipt",
                "settings-icon-pink",
            )
        )
    section = _section("Tasks", cards)
    return [section] if section else []


def documents_sections(user):
    if not (user.is_superuser or user.has_perm("documents.view_clientdocument")):
        return []
    cards = []
    if user.is_superuser or user.has_perm("documents.add_clientdocument"):
        cards.append(
            _card(
                "Create folder",
                "Add a document folder for a client.",
                "client_folder_create",
                "bi-folder-plus",
                "settings-icon-blue",
            )
        )
        cards.append(
            _card(
                "Upload file",
                "Upload a file into a client folder.",
                "client_document_upload_pick",
                "bi-cloud-upload",
                "settings-icon-teal",
            )
        )
    cards.append(
        _card(
            "View / download files",
            "Open or download files already saved.",
            "document_file_list",
            "bi-files",
            "settings-icon-green",
        )
    )
    section = _section("Documents", cards)
    return [section] if section else []


def dsc_sections(user):
    cards = []
    if user.is_superuser or user.has_perm("masters.view_clientdsc"):
        cards.append(
            _card(
                "New DSC",
                "DSC records.",
                "dsc_list",
                "bi-plus-circle",
                "settings-icon-blue",
            )
        )
        cards.append(
            _card(
                "Expiry alerts",
                "DSC expiry reminders.",
                "dsc_notification_list",
                "bi-bell",
                "settings-icon-orange",
            )
        )
    if user.is_superuser or user.has_perm("masters.view_dscinout"):
        cards.append(
            _card(
                "DSC In-Out",
                "DSC taken out and returned.",
                "dsc_inout_list",
                "bi-arrow-left-right",
                "settings-icon-teal",
            )
        )
    section = _section("DSC Management", cards)
    return [section] if section else []


def mis_sections(user):
    cards = []
    if user.is_superuser or user.has_perm("mis.view_feesdetail"):
        cards.append(
            _card(
                "Fees Details",
                "Fee records.",
                "mis_fees_list",
                "bi-currency-rupee",
                "settings-icon-blue",
            )
        )
    if user.is_superuser or user.has_perm("mis.view_tenderdetail"):
        cards.append(
            _card(
                "Tender",
                "Tender records.",
                "mis_tender_list",
                "bi-file-earmark-text",
                "settings-icon-teal",
            )
        )
    if user.is_superuser or user.has_perm("mis.view_receipt"):
        cards.append(
            _card(
                "Receipts",
                "Receipts recorded in MIS.",
                "mis_receipt_list",
                "bi-receipt",
                "settings-icon-green",
            )
        )
    if user.is_superuser or user.has_perm("mis.view_expensedetail"):
        cards.append(
            _card(
                "Client Expenses",
                "Expenses recorded against clients.",
                "mis_expense_list",
                "bi-wallet2",
                "settings-icon-orange",
            )
        )
    if user.is_superuser or user.has_perm("mis.add_feesdetail"):
        cards.append(
            _card(
                "Bulk upload",
                "Upload MIS rows from a file.",
                "mis_bulk_import",
                "bi-cloud-upload",
                "settings-icon-purple",
            )
        )
    section = _section("MIS", cards)
    return [section] if section else []


def reports_sections(user):
    cards = []
    if user.is_superuser or user.has_perm("reports.view_client_master_report") or user.has_perm(
        "reports.export_client_master_report"
    ):
        cards.append(
            _card(
                "Client Master Report",
                "Approved clients, with the same filters as the report.",
                "reports_client_master",
                "bi-file-earmark-text",
                "settings-icon-blue",
            )
        )
    if user.is_superuser or user.has_perm("reports.access_reports_menu"):
        cards.append(
            _card(
                "MIS Report",
                "MIS totals for the period you choose.",
                "reports_mis",
                "bi-table",
                "settings-icon-teal",
            )
        )
    if user.is_superuser or user.has_perm("reports.view_director_mapping_report") or user.has_perm(
        "reports.export_director_mapping_report"
    ):
        cards.append(
            _card(
                "Director Mapping Report",
                "Directors linked to clients.",
                "reports_director_mapping",
                "bi-link-45deg",
                "settings-icon-indigo",
            )
        )
    if user.is_superuser or user.has_perm("reports.view_dir3kyc_report") or user.has_perm(
        "reports.export_dir3kyc_report"
    ):
        cards.append(
            _card(
                "DIR-3 KYC Report",
                "DIR-3 KYC filings.",
                "reports_dir3kyc",
                "bi-clipboard-data",
                "settings-icon-purple",
            )
        )
    if user.is_superuser or user.has_perm("reports.view_portal_password_report") or user.has_perm(
        "reports.export_portal_password_report"
    ):
        cards.append(
            _card(
                "Portal password report",
                "Portal passwords recorded for clients.",
                "reports_portal_password",
                "bi-key",
                "settings-icon-orange",
            )
        )
    if user.is_superuser or user.has_perm("reports.view_dsc_report") or user.has_perm("reports.export_dsc_report"):
        cards.append(
            _card(
                "DSC Management report",
                "DSC records in one list.",
                "reports_dsc",
                "bi-shield-lock",
                "settings-icon-green",
            )
        )
    section = _section("Reports", cards)
    return [section] if section else []
