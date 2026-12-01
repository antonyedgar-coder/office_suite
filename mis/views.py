import base64
import json
from decimal import Decimal

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.db.models import Q
from django.http import HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse

from core.branch_access import approved_clients_for_user, filter_mis_qs
from core.ui_breadcrumbs import breadcrumbs as ui_breadcrumbs
from core.decorators import require_perm
from masters.client_activity import log_client_activity
from masters.models import Client, ClientActivityLog, ExpenseCategory

from .forms import ExpenseDetailForm, FeesDetailForm, ReceiptForm, TenderDetailForm
from .models import ExpenseDetail, FeesDetail, Receipt, TenderDetail
from .xlsx_import import (
    parse_expenses_csv,
    parse_expenses_xlsx,
    parse_fees_csv,
    parse_fees_xlsx,
    parse_mis_combined_csv,
    parse_receipts_csv,
    parse_receipts_xlsx,
)


def _default_expense_category() -> ExpenseCategory:
    cat = ExpenseCategory.objects.filter(is_active=True).order_by("name").first()
    if not cat:
        cat, _ = ExpenseCategory.objects.get_or_create(name="General", defaults={"is_active": True})
    return cat


def _client_search_q(request):
    return (request.GET.get("q") or "").strip().upper()


def _mis_activity_date_label(d) -> str:
    return d.strftime("%d-%m-%Y") if d else "unknown date"


def _mis_client_picker_label(client: Client) -> str:
    name = (client.client_name or "").strip()
    pan = (client.pan or "").strip().upper()
    if pan:
        return f"{name} — {pan}"
    return name


def _mis_client_picker_option(client: Client) -> dict[str, str]:
    return {
        "id": str(client.pk),
        "label": _mis_client_picker_label(client),
        "branch": client.branch or "",
    }


def _mis_client_picker_seed(user, instance=None) -> list[dict[str, str]]:
    """Embed only the saved client on edit — full search uses mis_client_search."""
    if instance is None or not getattr(instance, "pk", None) or not getattr(instance, "client_id", None):
        return []
    client = getattr(instance, "client", None)
    if client is None:
        client = Client.objects.filter(pk=instance.client_id).only("pk", "client_name", "pan", "branch").first()
    if not client:
        return []
    return [_mis_client_picker_option(client)]


def _mis_form_page_context(user, form, **extra):
    extra["form"] = form
    extra["clients_json"] = json.dumps(_mis_client_picker_seed(user, form.instance))
    return extra


@login_required
def mis_client_search(request):
    if not (
        request.user.is_superuser
        or request.user.has_perm("mis.view_feesdetail")
        or request.user.has_perm("mis.add_feesdetail")
        or request.user.has_perm("mis.change_feesdetail")
        or request.user.has_perm("mis.view_receipt")
        or request.user.has_perm("mis.add_receipt")
        or request.user.has_perm("mis.change_receipt")
        or request.user.has_perm("mis.view_expensedetail")
        or request.user.has_perm("mis.add_expensedetail")
        or request.user.has_perm("mis.change_expensedetail")
        or request.user.has_perm("mis.view_tenderdetail")
        or request.user.has_perm("mis.add_tenderdetail")
        or request.user.has_perm("mis.change_tenderdetail")
    ):
        return JsonResponse({"results": []}, status=403)
    q = (request.GET.get("q") or "").strip()
    if len(q) < 2:
        return JsonResponse({"results": []})
    q_upper = q.upper()
    qs = (
        approved_clients_for_user(request.user)
        .filter(
            Q(client_name__icontains=q)
            | Q(pan__icontains=q_upper)
            | Q(client_id__icontains=q_upper)
        )
        .only("pk", "client_name", "pan", "branch")
        .order_by("client_name")[:50]
    )
    return JsonResponse({"results": [_mis_client_picker_option(c) for c in qs]})


@require_perm("mis.view_feesdetail")
def fees_list(request):
    q = _client_search_q(request)
    qs = filter_mis_qs(FeesDetail.objects.select_related("client").all(), request.user)
    if q:
        qs = qs.filter(
            Q(client__client_name__icontains=q)
            | Q(client__client_id__icontains=q)
            | Q(pan_no__icontains=q)
        )
    qs = qs.order_by("-date", "-id")[:500]
    return render(
        request,
        "mis/fees_list.html",
        {"rows": qs, "q": q, "breadcrumbs": ui_breadcrumbs(("Fees Details",))},
    )


@require_perm("mis.add_feesdetail")
def fees_create(request):
    if request.method == "POST":
        form = FeesDetailForm(request.POST, user=request.user)
        if form.is_valid():
            obj = form.save()
            log_client_activity(
                client=obj.client,
                user=request.user,
                category=ClientActivityLog.CATEGORY_MIS,
                activity=f"MIS fees entry saved for {_mis_activity_date_label(obj.date)}.",
                remarks=obj.remarks,
            )
            messages.success(request, f"Fees saved for {obj.client.client_name}.")
            return redirect("mis_fees_list")
    else:
        form = FeesDetailForm(user=request.user)
    return render(
        request,
        "mis/fees_form.html",
        _mis_form_page_context(
            request.user,
            form,
            mode="create",
            cancel_url=reverse("mis_fees_list"),
            breadcrumbs=ui_breadcrumbs(("Fees Details", "mis_fees_list"), ("New fees entry",)),
        ),
    )


@require_perm("mis.change_feesdetail")
def fees_edit(request, pk: int):
    obj = get_object_or_404(
        filter_mis_qs(FeesDetail.objects.select_related("client"), request.user),
        pk=pk,
    )
    if request.method == "POST":
        form = FeesDetailForm(request.POST, instance=obj, user=request.user)
        if form.is_valid():
            obj = form.save()
            log_client_activity(
                client=obj.client,
                user=request.user,
                category=ClientActivityLog.CATEGORY_MIS,
                activity=f"MIS fees entry updated for {_mis_activity_date_label(obj.date)}.",
                remarks=obj.remarks,
            )
            messages.success(request, f"Fees updated for {obj.client.client_name}.")
            return redirect("mis_fees_list")
    else:
        form = FeesDetailForm(instance=obj, user=request.user)
    return render(
        request,
        "mis/fees_form.html",
        _mis_form_page_context(
            request.user,
            form,
            mode="edit",
            obj=obj,
            cancel_url=reverse("mis_fees_list"),
            breadcrumbs=ui_breadcrumbs(("Fees Details", "mis_fees_list"), ("Edit fees entry",)),
        ),
    )


@require_perm("mis.delete_feesdetail")
def fees_delete(request, pk: int):
    obj = get_object_or_404(
        filter_mis_qs(FeesDetail.objects.select_related("client"), request.user),
        pk=pk,
    )
    if request.method == "POST":
        label = f"{obj.client.client_name} ({obj.date})"
        log_client_activity(
            client=obj.client,
            user=request.user,
            category=ClientActivityLog.CATEGORY_MIS,
            activity=f"MIS fees entry deleted for {_mis_activity_date_label(obj.date)}.",
            remarks=obj.remarks,
        )
        obj.delete()
        messages.success(request, f"Fees entry deleted: {label}.")
        return redirect("mis_fees_list")
    return render(request, "mis/fees_confirm_delete.html", {"obj": obj})


@require_perm("mis.view_tenderdetail")
def tender_list(request):
    q = _client_search_q(request)
    qs = filter_mis_qs(TenderDetail.objects.select_related("client").all(), request.user)
    if q:
        qs = qs.filter(
            Q(client__client_name__icontains=q)
            | Q(client__client_id__icontains=q)
            | Q(pan_no__icontains=q)
        )
    qs = qs.order_by("-date", "-id")[:500]
    return render(request, "mis/tender_list.html", {"rows": qs, "q": q})


@require_perm("mis.add_tenderdetail")
def tender_create(request):
    if request.method == "POST":
        form = TenderDetailForm(request.POST, user=request.user)
        if form.is_valid():
            obj = form.save()
            log_client_activity(
                client=obj.client,
                user=request.user,
                category=ClientActivityLog.CATEGORY_MIS,
                activity=f"MIS tender entry saved for {_mis_activity_date_label(obj.date)}.",
                remarks=obj.remarks,
            )
            messages.success(request, f"Tender entry saved for {obj.client.client_name}.")
            return redirect("mis_tender_list")
    else:
        form = TenderDetailForm(user=request.user)
    return render(
        request,
        "mis/tender_form.html",
        _mis_form_page_context(
            request.user,
            form,
            mode="create",
            cancel_url=reverse("mis_tender_list"),
            breadcrumbs=ui_breadcrumbs(("Tender", "mis_tender_list"), ("New tender entry",)),
        ),
    )


@require_perm("mis.change_tenderdetail")
def tender_edit(request, pk: int):
    obj = get_object_or_404(
        filter_mis_qs(TenderDetail.objects.select_related("client"), request.user),
        pk=pk,
    )
    if request.method == "POST":
        form = TenderDetailForm(request.POST, instance=obj, user=request.user)
        if form.is_valid():
            obj = form.save()
            log_client_activity(
                client=obj.client,
                user=request.user,
                category=ClientActivityLog.CATEGORY_MIS,
                activity=f"MIS tender entry updated for {_mis_activity_date_label(obj.date)}.",
                remarks=obj.remarks,
            )
            messages.success(request, f"Tender entry updated for {obj.client.client_name}.")
            return redirect("mis_tender_list")
    else:
        form = TenderDetailForm(instance=obj, user=request.user)
    return render(
        request,
        "mis/tender_form.html",
        _mis_form_page_context(
            request.user,
            form,
            mode="edit",
            obj=obj,
            cancel_url=reverse("mis_tender_list"),
            breadcrumbs=ui_breadcrumbs(("Tender", "mis_tender_list"), ("Edit tender entry",)),
        ),
    )


@require_perm("mis.delete_tenderdetail")
def tender_delete(request, pk: int):
    obj = get_object_or_404(
        filter_mis_qs(TenderDetail.objects.select_related("client"), request.user),
        pk=pk,
    )
    if request.method == "POST":
        label = f"{obj.client.client_name} ({obj.date})"
        log_client_activity(
            client=obj.client,
            user=request.user,
            category=ClientActivityLog.CATEGORY_MIS,
            activity=f"MIS tender entry deleted for {_mis_activity_date_label(obj.date)}.",
            remarks=obj.remarks,
        )
        obj.delete()
        messages.success(request, f"Tender entry deleted: {label}.")
        return redirect("mis_tender_list")
    return render(request, "mis/tender_confirm_delete.html", {"obj": obj})


@require_perm("mis.view_receipt")
def receipt_list(request):
    q = _client_search_q(request)
    qs = filter_mis_qs(Receipt.objects.select_related("client").all(), request.user)
    if q:
        qs = qs.filter(
            Q(client__client_name__icontains=q)
            | Q(client__client_id__icontains=q)
            | Q(pan_no__icontains=q)
        )
    qs = qs.order_by("-date", "-id")[:500]
    return render(request, "mis/receipt_list.html", {"rows": qs, "q": q})


@require_perm("mis.add_receipt")
def receipt_create(request):
    if request.method == "POST":
        form = ReceiptForm(request.POST, user=request.user)
        if form.is_valid():
            obj = form.save()
            log_client_activity(
                client=obj.client,
                user=request.user,
                category=ClientActivityLog.CATEGORY_MIS,
                activity=f"MIS receipt saved for {_mis_activity_date_label(obj.date)}.",
                remarks=obj.remarks,
            )
            messages.success(request, f"Receipt saved for {obj.client.client_name}.")
            return redirect("mis_receipt_list")
    else:
        form = ReceiptForm(user=request.user)
    return render(
        request,
        "mis/receipt_form.html",
        _mis_form_page_context(
            request.user,
            form,
            mode="create",
            cancel_url=reverse("mis_receipt_list"),
            breadcrumbs=ui_breadcrumbs(("Receipts", "mis_receipt_list"), ("New receipt",)),
        ),
    )


@require_perm("mis.change_receipt")
def receipt_edit(request, pk: int):
    obj = get_object_or_404(
        filter_mis_qs(Receipt.objects.select_related("client"), request.user),
        pk=pk,
    )
    if request.method == "POST":
        form = ReceiptForm(request.POST, instance=obj, user=request.user)
        if form.is_valid():
            obj = form.save()
            log_client_activity(
                client=obj.client,
                user=request.user,
                category=ClientActivityLog.CATEGORY_MIS,
                activity=f"MIS receipt updated for {_mis_activity_date_label(obj.date)}.",
                remarks=obj.remarks,
            )
            messages.success(request, f"Receipt updated for {obj.client.client_name}.")
            return redirect("mis_receipt_list")
    else:
        form = ReceiptForm(instance=obj, user=request.user)
    return render(
        request,
        "mis/receipt_form.html",
        _mis_form_page_context(
            request.user,
            form,
            mode="edit",
            obj=obj,
            cancel_url=reverse("mis_receipt_list"),
            breadcrumbs=ui_breadcrumbs(("Receipts", "mis_receipt_list"), ("Edit receipt",)),
        ),
    )


@require_perm("mis.delete_receipt")
def receipt_delete(request, pk: int):
    obj = get_object_or_404(
        filter_mis_qs(Receipt.objects.select_related("client"), request.user),
        pk=pk,
    )
    if request.method == "POST":
        label = f"{obj.client.client_name} ({obj.date})"
        log_client_activity(
            client=obj.client,
            user=request.user,
            category=ClientActivityLog.CATEGORY_MIS,
            activity=f"MIS receipt deleted for {_mis_activity_date_label(obj.date)}.",
            remarks=obj.remarks,
        )
        obj.delete()
        messages.success(request, f"Receipt deleted: {label}.")
        return redirect("mis_receipt_list")
    return render(request, "mis/receipt_confirm_delete.html", {"obj": obj})


@require_perm("mis.view_expensedetail")
def expense_list(request):
    q = _client_search_q(request)
    qs = filter_mis_qs(ExpenseDetail.objects.select_related("client", "category").all(), request.user)
    if q:
        qs = qs.filter(
            Q(client__client_name__icontains=q)
            | Q(client__client_id__icontains=q)
            | Q(pan_no__icontains=q)
        )
    qs = qs.order_by("-date", "-id")[:500]
    return render(request, "mis/expense_list.html", {"rows": qs, "q": q})


@require_perm("mis.add_expensedetail")
def expense_create(request):
    if request.method == "POST":
        form = ExpenseDetailForm(request.POST, user=request.user)
        if form.is_valid():
            obj = form.save()
            log_client_activity(
                client=obj.client,
                user=request.user,
                category=ClientActivityLog.CATEGORY_MIS,
                activity=f"MIS expense saved for {_mis_activity_date_label(obj.date)}.",
                remarks=obj.remarks,
            )
            messages.success(request, f"Expense saved for {obj.client.client_name}.")
            return redirect("mis_expense_list")
    else:
        form = ExpenseDetailForm(user=request.user)
    return render(
        request,
        "mis/expense_form.html",
        _mis_form_page_context(
            request.user,
            form,
            mode="create",
            cancel_url=reverse("mis_expense_list"),
            breadcrumbs=ui_breadcrumbs(("Client Expenses", "mis_expense_list"), ("New expense",)),
        ),
    )


@require_perm("mis.change_expensedetail")
def expense_edit(request, pk: int):
    obj = get_object_or_404(
        filter_mis_qs(ExpenseDetail.objects.select_related("client", "category"), request.user),
        pk=pk,
    )
    if request.method == "POST":
        form = ExpenseDetailForm(request.POST, instance=obj, user=request.user)
        if form.is_valid():
            obj = form.save()
            log_client_activity(
                client=obj.client,
                user=request.user,
                category=ClientActivityLog.CATEGORY_MIS,
                activity=f"MIS expense updated for {_mis_activity_date_label(obj.date)}.",
                remarks=obj.remarks,
            )
            messages.success(request, f"Expense updated for {obj.client.client_name}.")
            return redirect("mis_expense_list")
    else:
        form = ExpenseDetailForm(instance=obj, user=request.user)
    return render(
        request,
        "mis/expense_form.html",
        _mis_form_page_context(
            request.user,
            form,
            mode="edit",
            obj=obj,
            cancel_url=reverse("mis_expense_list"),
            breadcrumbs=ui_breadcrumbs(("Client Expenses", "mis_expense_list"), ("Edit expense",)),
        ),
    )


@require_perm("mis.delete_expensedetail")
def expense_delete(request, pk: int):
    obj = get_object_or_404(
        filter_mis_qs(ExpenseDetail.objects.select_related("client", "category"), request.user),
        pk=pk,
    )
    if request.method == "POST":
        label = f"{obj.client.client_name} ({obj.date})"
        log_client_activity(
            client=obj.client,
            user=request.user,
            category=ClientActivityLog.CATEGORY_MIS,
            activity=f"MIS expense deleted for {_mis_activity_date_label(obj.date)}.",
            remarks=obj.remarks,
        )
        obj.delete()
        messages.success(request, f"Expense entry deleted: {label}.")
        return redirect("mis_expense_list")
    return render(request, "mis/expense_confirm_delete.html", {"obj": obj})


def _xlsx_template_response(filename: str, header: list[str], sample_rows: list[list[str]]):
    # Minimal XML-free template: just provide CSV-like content in xlsx is overkill.
    # We'll send a simple HTML table as .xlsx isn't trivial without generating binary.
    # Instead, provide CSV download as a template that opens in Excel.
    lines = []
    lines.append(",".join(header))
    for r in sample_rows:
        lines.append(",".join(str(c) for c in r))
    content = "\r\n".join(lines) + "\r\n"
    resp = HttpResponse(content, content_type="text/csv; charset=utf-8")
    resp["Content-Disposition"] = f'attachment; filename="{filename}"'
    return resp


def _session_put_file(request, key: str, raw_bytes: bytes) -> None:
    request.session[key] = base64.b64encode(raw_bytes).decode("ascii")


def _session_get_file(request, key: str) -> bytes | None:
    s = request.session.get(key)
    if not s:
        return None
    try:
        return base64.b64decode(s.encode("ascii"))
    except Exception:
        return None


@require_perm("mis.add_feesdetail")
def fees_import_template(request):
    header = [
        "DATE",
        "CLIENT_ID",
        "CLIENT_NAME",
        "FEES_AMOUNT",
        "EXPENSES_INVOICE_AMOUNT",
        "GST_AMOUNT",
    ]
    sample = [["2026-05-10", "A00001", "ABC PRIVATE LIMITED", "10000", "500", "1800"]]
    return _xlsx_template_response("mis-fees-template.csv", header, sample)


@require_perm("mis.add_receipt")
def receipts_import_template(request):
    # kept for backward compatibility; use combined template
    return fees_import_template(request)


@require_perm("mis.add_expensedetail")
def expenses_import_template(request):
    # kept for backward compatibility; use combined template
    return fees_import_template(request)


def _client_by_id(client_id: str, user=None):
    return approved_clients_for_user(user).filter(client_id__iexact=client_id.strip()).first()


@require_perm("mis.add_feesdetail")
def mis_bulk_import_template(request):
    header = [
        "DATE",
        "CLIENT_ID",
        "CLIENT_NAME",
        "FEES_AMOUNT",
        "EXPENSES_INVOICE_AMOUNT",
        "GST_AMOUNT",
        "FEES_RECEIVED_AMOUNT",
        "EXPENSES_RECEIVED_AMOUNT",
        "EXPENSES_AMOUNT",
    ]
    sample = [
        ["2026-05-10", "A00001", "ABC PRIVATE LIMITED", "10000", "500", "1800", "11800", "500"],
        ["2026-05-11", "B00002", "XYZ LLP", "5000", "0", "900", "", ""],
    ]
    return _xlsx_template_response("mis-bulk-template.csv", header, sample)


@require_perm("mis.add_feesdetail")
def mis_bulk_import(request):
    # Requires at least add_feesdetail; superuser can do all. You can grant add_receipt/add_expensedetail too,
    # but this combined importer will only create those rows if you have the corresponding add permission.
    if request.method == "POST" and request.POST.get("confirm") == "1":
        raw = _session_get_file(request, "mis_bulk_import_file")
        if not raw:
            messages.error(request, "Nothing to import. Please upload the file again.")
            return redirect("mis_bulk_import")
        rows, file_errors = parse_mis_combined_csv(raw)
        if file_errors:
            messages.error(request, file_errors[0])
            return redirect("mis_bulk_import")
        bad = [r for r in rows if r.errors]
        if bad:
            messages.error(request, "File has errors. Fix and re-upload.")
            return render(
                request,
                "mis/import_preview_combined.html",
                {"rows": rows, "file_errors": file_errors, "can_import": False},
            )

        with transaction.atomic():
            for r in rows:
                c = _client_by_id(r.data["client_id"], request.user)
                if not c:
                    raise ValueError(f"Client not found for Client ID {r.data['client_id']}")
                if (c.client_name or "").strip().upper() != (r.data.get("client_name") or "").strip().upper():
                    raise ValueError(f"Client name mismatch for {r.data['client_id']}")

                fees = r.data.get("fees_amount")
                expenses_invoice = r.data.get("expenses_invoice_amount")
                gst = r.data.get("gst_amount")
                fees_received = r.data.get("fees_received_amount")
                expenses_received = r.data.get("expenses_received_amount")
                expenses = r.data.get("expenses_amount")

                if request.user.is_superuser or request.user.has_perm("mis.add_feesdetail"):
                    if fees is not None or expenses_invoice is not None or gst is not None:
                        FeesDetail.objects.create(
                            date=r.data["date"],
                            client=c,
                            fees_amount=fees or Decimal("0.00"),
                            expenses_invoice_amount=expenses_invoice or Decimal("0.00"),
                            gst_amount=gst or Decimal("0.00"),
                        )

                if request.user.is_superuser or request.user.has_perm("mis.add_receipt"):
                    if fees_received is not None or expenses_received is not None:
                        Receipt.objects.create(
                            date=r.data["date"],
                            client=c,
                            fees_received=fees_received or Decimal("0.00"),
                            expenses_received=expenses_received or Decimal("0.00"),
                        )

                if request.user.is_superuser or request.user.has_perm("mis.add_expensedetail"):
                    if expenses is not None:
                        ExpenseDetail.objects.create(
                            date=r.data["date"],
                            client=c,
                            category=_default_expense_category(),
                            payment_mode=ExpenseDetail.PaymentMode.CASH,
                            expenses_paid=expenses,
                        )

        request.session.pop("mis_bulk_import_file", None)
        messages.success(request, f"Imported {len(rows)} row(s) into MIS.")
        return redirect("mis_fees_list")

    if request.method == "POST":
        f = request.FILES.get("upload_file")
        if not f:
            messages.error(request, "Please choose a CSV file (.csv).")
            return redirect("mis_bulk_import")
        raw = f.read()
        _session_put_file(request, "mis_bulk_import_file", raw)
        rows, file_errors = parse_mis_combined_csv(raw)
        for r in rows:
            cid = (r.data.get("client_id") or "").strip()
            c = _client_by_id(cid, request.user) if cid else None
            if cid and not c:
                r.errors.append("CLIENT_ID not found in Client Master.")
            elif c and (c.client_name or "").strip().upper() != (r.data.get("client_name") or "").strip().upper():
                r.errors.append("CLIENT_NAME does not match Client Master for this CLIENT_ID.")
        can_import = bool(rows) and all(not r.errors for r in rows) and not file_errors
        return render(
            request,
            "mis/import_preview_combined.html",
            {"rows": rows, "file_errors": file_errors, "can_import": can_import},
        )

    return render(request, "mis/import_combined.html")


@require_perm("mis.add_feesdetail")
def fees_import(request):
    if request.method == "POST" and request.POST.get("confirm") == "1":
        raw = _session_get_file(request, "mis_fees_import_xlsx")
        if not raw:
            messages.error(request, "Nothing to import. Please upload the file again.")
            return redirect("mis_fees_import")
        kind = request.session.get("mis_fees_import_kind") or "csv"
        rows, file_errors = (parse_fees_csv(raw) if kind == "csv" else parse_fees_xlsx(raw))
        if file_errors:
            messages.error(request, file_errors[0])
            return redirect("mis_fees_import")
        bad = [r for r in rows if r.errors]
        if bad:
            messages.error(request, "File has errors. Fix and re-upload.")
            return render(
                request,
                "mis/import_preview.html",
                {"rows": rows, "file_errors": file_errors, "mode": "fees", "can_import": False},
            )
        with transaction.atomic():
            for r in rows:
                c = _client_by_id(r.data["client_id"], request.user)
                if not c:
                    raise ValueError(f"Client not found for Client ID {r.data['client_id']}")
                if (c.client_name or "").strip().upper() != (r.data.get("client_name") or "").strip().upper():
                    raise ValueError(f"Client name mismatch for {r.data['client_id']}")
                FeesDetail.objects.create(
                    date=r.data["date"],
                    client=c,
                    fees_amount=r.data["fees_amount"],
                    expenses_invoice_amount=r.data.get("expenses_invoice_amount") or Decimal("0.00"),
                    gst_amount=r.data["gst_amount"],
                )
        request.session.pop("mis_fees_import_xlsx", None)
        messages.success(request, f"Imported {len(rows)} fee row(s).")
        return redirect("mis_fees_list")

    if request.method == "POST":
        f = request.FILES.get("upload_file")
        if not f:
            messages.error(request, "Please choose a file (.csv or .xlsx).")
            return redirect("mis_fees_import")
        raw = f.read()
        _session_put_file(request, "mis_fees_import_xlsx", raw)
        name = (getattr(f, "name", "") or "").lower()
        kind = "xlsx" if name.endswith(".xlsx") else "csv"
        request.session["mis_fees_import_kind"] = kind
        rows, file_errors = (parse_fees_xlsx(raw) if kind == "xlsx" else parse_fees_csv(raw))
        for r in rows:
            cid = (r.data.get("client_id") or "").strip()
            c = _client_by_id(cid, request.user) if cid else None
            if cid and not c:
                r.errors.append("CLIENT_ID not found in Client Master.")
            elif c and (c.client_name or "").strip().upper() != (r.data.get("client_name") or "").strip().upper():
                r.errors.append("CLIENT_NAME does not match Client Master for this CLIENT_ID.")
        can_import = bool(rows) and all(not r.errors for r in rows) and not file_errors
        return render(
            request,
            "mis/import_preview.html",
            {"rows": rows, "file_errors": file_errors, "mode": "fees", "can_import": can_import},
        )

    return render(request, "mis/import.html", {"mode": "fees"})


@require_perm("mis.add_receipt")
def receipts_import(request):
    if request.method == "POST" and request.POST.get("confirm") == "1":
        raw = _session_get_file(request, "mis_receipts_import_xlsx")
        if not raw:
            messages.error(request, "Nothing to import. Please upload the file again.")
            return redirect("mis_receipts_import")
        kind = request.session.get("mis_receipts_import_kind") or "csv"
        rows, file_errors = (parse_receipts_csv(raw) if kind == "csv" else parse_receipts_xlsx(raw))
        if file_errors:
            messages.error(request, file_errors[0])
            return redirect("mis_receipts_import")
        bad = [r for r in rows if r.errors]
        if bad:
            messages.error(request, "File has errors. Fix and re-upload.")
            return render(
                request,
                "mis/import_preview.html",
                {"rows": rows, "file_errors": file_errors, "mode": "receipts", "can_import": False},
            )
        with transaction.atomic():
            for r in rows:
                c = _client_by_id(r.data["client_id"], request.user)
                if not c:
                    raise ValueError(f"Client not found for Client ID {r.data['client_id']}")
                if (c.client_name or "").strip().upper() != (r.data.get("client_name") or "").strip().upper():
                    raise ValueError(f"Client name mismatch for {r.data['client_id']}")
                Receipt.objects.create(
                    date=r.data["date"],
                    client=c,
                    fees_received=r.data["fees_received"],
                    expenses_received=r.data["expenses_received"],
                )
        request.session.pop("mis_receipts_import_xlsx", None)
        messages.success(request, f"Imported {len(rows)} receipt row(s).")
        return redirect("mis_receipt_list")

    if request.method == "POST":
        f = request.FILES.get("upload_file")
        if not f:
            messages.error(request, "Please choose a file (.csv or .xlsx).")
            return redirect("mis_receipts_import")
        raw = f.read()
        _session_put_file(request, "mis_receipts_import_xlsx", raw)
        name = (getattr(f, "name", "") or "").lower()
        kind = "xlsx" if name.endswith(".xlsx") else "csv"
        request.session["mis_receipts_import_kind"] = kind
        rows, file_errors = (parse_receipts_xlsx(raw) if kind == "xlsx" else parse_receipts_csv(raw))
        for r in rows:
            cid = (r.data.get("client_id") or "").strip()
            c = _client_by_id(cid, request.user) if cid else None
            if cid and not c:
                r.errors.append("CLIENT_ID not found in Client Master.")
            elif c and (c.client_name or "").strip().upper() != (r.data.get("client_name") or "").strip().upper():
                r.errors.append("CLIENT_NAME does not match Client Master for this CLIENT_ID.")
        can_import = bool(rows) and all(not r.errors for r in rows) and not file_errors
        return render(
            request,
            "mis/import_preview.html",
            {"rows": rows, "file_errors": file_errors, "mode": "receipts", "can_import": can_import},
        )

    return render(request, "mis/import.html", {"mode": "receipts"})


@require_perm("mis.add_expensedetail")
def expenses_import(request):
    if request.method == "POST" and request.POST.get("confirm") == "1":
        raw = _session_get_file(request, "mis_expenses_import_xlsx")
        if not raw:
            messages.error(request, "Nothing to import. Please upload the file again.")
            return redirect("mis_expenses_import")
        kind = request.session.get("mis_expenses_import_kind") or "csv"
        rows, file_errors = (parse_expenses_csv(raw) if kind == "csv" else parse_expenses_xlsx(raw))
        if file_errors:
            messages.error(request, file_errors[0])
            return redirect("mis_expenses_import")
        bad = [r for r in rows if r.errors]
        if bad:
            messages.error(request, "File has errors. Fix and re-upload.")
            return render(
                request,
                "mis/import_preview.html",
                {"rows": rows, "file_errors": file_errors, "mode": "expenses", "can_import": False},
            )
        with transaction.atomic():
            for r in rows:
                c = _client_by_id(r.data["client_id"], request.user)
                if not c:
                    raise ValueError(f"Client not found for Client ID {r.data['client_id']}")
                if (c.client_name or "").strip().upper() != (r.data.get("client_name") or "").strip().upper():
                    raise ValueError(f"Client name mismatch for {r.data['client_id']}")
                ExpenseDetail.objects.create(
                    date=r.data["date"],
                    client=c,
                    category=_default_expense_category(),
                    payment_mode=ExpenseDetail.PaymentMode.CASH,
                    expenses_paid=r.data["expenses_paid"],
                    notes=(
                        f"Fees Amount: {r.data.get('fees_amount')} | "
                        if r.data.get("fees_amount") is not None
                        else ""
                    ),
                )
        request.session.pop("mis_expenses_import_xlsx", None)
        messages.success(request, f"Imported {len(rows)} expense row(s).")
        return redirect("mis_expense_list")

    if request.method == "POST":
        f = request.FILES.get("upload_file")
        if not f:
            messages.error(request, "Please choose a file (.csv or .xlsx).")
            return redirect("mis_expenses_import")
        raw = f.read()
        _session_put_file(request, "mis_expenses_import_xlsx", raw)
        name = (getattr(f, "name", "") or "").lower()
        kind = "xlsx" if name.endswith(".xlsx") else "csv"
        request.session["mis_expenses_import_kind"] = kind
        rows, file_errors = (parse_expenses_xlsx(raw) if kind == "xlsx" else parse_expenses_csv(raw))
        for r in rows:
            cid = (r.data.get("client_id") or "").strip()
            c = _client_by_id(cid, request.user) if cid else None
            if cid and not c:
                r.errors.append("CLIENT_ID not found in Client Master.")
            elif c and (c.client_name or "").strip().upper() != (r.data.get("client_name") or "").strip().upper():
                r.errors.append("CLIENT_NAME does not match Client Master for this CLIENT_ID.")
        can_import = bool(rows) and all(not r.errors for r in rows) and not file_errors
        return render(
            request,
            "mis/import_preview.html",
            {"rows": rows, "file_errors": file_errors, "mode": "expenses", "can_import": can_import},
        )

    return render(request, "mis/import.html", {"mode": "expenses"})


@login_required
def mis_home(request):
    from core.section_hub import mis_sections, render_section_hub

    return render_section_hub(
        request,
        title="MIS",
        intro="Open fees, tenders, receipts, and client expenses. Each card opens the same screen as before.",
        sections=mis_sections(request.user),
    )

