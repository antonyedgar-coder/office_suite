from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from core.section_hub import (
    documents_sections,
    dsc_sections,
    masters_sections,
    mis_sections,
    reports_sections,
    tasks_sections,
)


class SectionHubTests(TestCase):
    def test_sidebar_sections_open_the_same_screens(self):
        User = get_user_model()
        admin = User.objects.create_superuser(email="section-hub@example.com", password="pass12345")
        masters = {card.title: card.href for card in masters_sections(admin)[0].cards}
        self.assertEqual(masters["Client Master"], reverse("client_list"))
        self.assertEqual(masters["Client approvals"], reverse("client_pending_list"))
        tasks = {card.title: card.href for card in tasks_sections(admin)[0].cards}
        self.assertEqual(tasks["My task"], reverse("task_my_list"))
        self.assertEqual(tasks["All task"], reverse("task_list"))
        documents = {card.title: card.href for card in documents_sections(admin)[0].cards}
        self.assertEqual(documents["Upload file"], reverse("client_document_upload_pick"))
        dsc = {card.title: card.href for card in dsc_sections(admin)[0].cards}
        self.assertEqual(dsc["DSC In-Out"], reverse("dsc_inout_list"))
        mis = {card.title: card.href for card in mis_sections(admin)[0].cards}
        self.assertEqual(mis["Fees Details"], reverse("mis_fees_list"))
        self.assertEqual(mis["Bulk upload"], reverse("mis_bulk_import"))
        reports = {card.title: card.href for card in reports_sections(admin)[0].cards}
        self.assertEqual(reports["Client Master Report"], reverse("reports_client_master"))
        self.assertEqual(reports["MIS Report"], reverse("reports_mis"))

    def test_a_user_without_access_gets_no_cards(self):
        User = get_user_model()
        user = User.objects.create_user(email="section-none@example.com", password="pass12345")
        self.assertEqual(masters_sections(user), [])
        self.assertEqual(documents_sections(user), [])
        self.assertEqual(dsc_sections(user), [])
        self.assertEqual(mis_sections(user), [])
        self.assertEqual(reports_sections(user), [])
        self.assertEqual(
            [card.title for card in tasks_sections(user)[0].cards],
            ["Notification", "My task"],
        )
