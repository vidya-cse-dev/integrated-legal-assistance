import json
import os
import tempfile
import unittest
from datetime import date, timedelta
from io import BytesIO
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient
from openpyxl import Workbook
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.security import create_access_token, hash_password
from app.db.database import Base, get_db
from app.main import app
from app.models.admin_services import AuditLog
from app.models.auth_user import AuthUser
from app.models.court_access_request import CourtAccessRequest
from app.models.court_case import CourtCase
from app.models.dataset_upload import DatasetUpload
from app.models.uploaded_case_status import UploadedCaseStatus
from app.court import document_routes
from app.admin import dataset_routes
from app.auth import routes as auth_routes
from app.user import auth_routes as user_auth_routes
from app.scripts import create_admin, provision_dev_staff


class AdminWorkflowTests(unittest.TestCase):
    def setUp(self):
        self.secret_patch = patch.dict(
            os.environ,
            {
                "AUTH_TOKEN_SECRET": "workflow-test-secret-longer-than-32-bytes",
            },
        )
        self.secret_patch.start()
        self.addCleanup(self.secret_patch.stop)
        self.engine = create_engine(
            "sqlite://",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        Base.metadata.create_all(self.engine)
        self.Session = sessionmaker(bind=self.engine)
        self.session = self.Session()

        approved = CourtAccessRequest(
            court_name="North Court",
            court_type="District",
            email="staff@example.com",
            contact_person="Court Staff",
            address="1 Justice Road",
            status="approved",
        )
        another = CourtAccessRequest(
            court_name="South Court",
            court_type="District",
            email="other@example.com",
            contact_person="Other Staff",
            address="2 Justice Road",
            status="approved",
        )
        pending = CourtAccessRequest(
            court_name="Pending Court",
            court_type="District",
            email="pending@example.com",
            contact_person="Pending Staff",
            address="3 Justice Road",
            status="pending",
        )
        rejected = CourtAccessRequest(
            court_name="Rejected Court",
            court_type="District",
            email="rejected@example.com",
            contact_person="Rejected Staff",
            address="4 Justice Road",
            status="rejected",
        )
        self.session.add_all([approved, another, pending, rejected])
        self.session.flush()
        self.admin = AuthUser(
            email="admin@example.com",
            password_hash=hash_password("admin-password-long"),
            role="admin",
            is_active=True,
        )
        self.staff = AuthUser(
            email="staff@example.com",
            password_hash=hash_password("staff-password-long"),
            role="court_staff",
            access_request_id=approved.id,
            is_active=True,
        )
        self.other_staff = AuthUser(
            email="other@example.com",
            password_hash=hash_password("other-password-long"),
            role="court_staff",
            access_request_id=another.id,
            is_active=True,
        )
        self.pending_staff = AuthUser(
            email="pending@example.com",
            password_hash=hash_password("pending-password-long"),
            role="court_staff",
            access_request_id=pending.id,
            is_active=True,
        )
        self.rejected_staff = AuthUser(
            email="rejected@example.com",
            password_hash=hash_password("rejected-password-long"),
            role="court_staff",
            access_request_id=rejected.id,
            is_active=True,
        )
        self.session.add_all([
            self.admin,
            self.staff,
            self.other_staff,
            self.pending_staff,
            self.rejected_staff,
        ])
        self.session.flush()
        self.north_case = CourtCase(
            case_number="N-001",
            title="North matter",
            case_type="Civil",
            court_name="North Court",
            status="pending",
            filing_date=date(2026, 1, 1),
        )
        self.south_case = CourtCase(
            case_number="S-001",
            title="South matter",
            case_type="Civil",
            court_name="South Court",
            status="pending",
            filing_date=date(2026, 1, 1),
        )
        disposed_case = CourtCase(
            case_number="N-002",
            title="North disposed matter",
            case_type="Civil",
            court_name="North Court",
            status="disposed",
            filing_date=date(2026, 1, 2),
            decision_date=date(2026, 3, 2),
        )
        dataset = DatasetUpload(
            filename="valid.csv",
            stored_filename="valid.csv",
            uploaded_by="staff@example.com",
            uploaded_by_id=self.staff.id,
            validation_status="valid",
            approval_status="pending",
            validation_report='{"row_count":1,"columns":["case_number"],"errors":[]}',
        )
        self.session.add_all([
            self.north_case,
            self.south_case,
            disposed_case,
            dataset,
        ])
        self.session.commit()
        self.dataset = dataset

        def override_get_db():
            db = self.Session()
            try:
                yield db
            finally:
                db.close()

        app.dependency_overrides[get_db] = override_get_db
        self.addCleanup(app.dependency_overrides.clear)
        self.client = TestClient(app)
        self.admin_headers = {
            "Authorization": f"Bearer {create_access_token(self.admin)}"
        }
        self.staff_headers = {
            "Authorization": f"Bearer {create_access_token(self.staff)}"
        }
        self.other_headers = {
            "Authorization": f"Bearer {create_access_token(self.other_staff)}"
        }
        self.pending_headers = {
            "Authorization": f"Bearer {create_access_token(self.pending_staff)}"
        }
        self.rejected_headers = {
            "Authorization": f"Bearer {create_access_token(self.rejected_staff)}"
        }
        self.temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)
        self.document_dir_patch = patch.object(
            document_routes, "DOCUMENT_DIR", Path(self.temp_dir.name) / "documents"
        )
        self.document_dir_patch.start()
        self.addCleanup(self.document_dir_patch.stop)
        self.dataset_dir_patch = patch.object(
            dataset_routes, "UPLOAD_DIR", Path(self.temp_dir.name) / "datasets"
        )
        self.dataset_dir_patch.start()
        self.addCleanup(self.dataset_dir_patch.stop)

    def tearDown(self):
        self.session.close()
        Base.metadata.drop_all(self.engine)
        self.engine.dispose()

    def test_admin_only_dataset_review_and_repeat_guard(self):
        path = f"/admin/datasets/{self.dataset.id}/review"
        archive_path = f"/admin/datasets/{self.dataset.id}/archive"
        self.assertEqual(
            self.client.patch(archive_path, headers=self.admin_headers).status_code,
            409,
        )
        self.assertEqual(
            self.client.patch(
                path,
                data={"status": "approved"},
                headers=self.staff_headers,
            ).status_code,
            403,
        )
        approved = self.client.patch(
            path,
            data={"status": "approved", "review_notes": "Checked"},
            headers=self.admin_headers,
        )
        self.assertEqual(approved.status_code, 200)
        self.assertEqual(approved.json()["approval_status"], "approved")
        repeated = self.client.patch(
            path, data={"status": "rejected"}, headers=self.admin_headers
        )
        self.assertEqual(repeated.status_code, 409        )
        denied_list = self.client.get("/admin/datasets", headers=self.staff_headers)
        self.assertEqual(denied_list.status_code, 403)
        self.assertEqual(
            self.client.patch(archive_path, headers=self.staff_headers).status_code,
            403,
        )
        archived = self.client.patch(archive_path, headers=self.admin_headers)
        self.assertEqual(archived.status_code, 200)
        self.assertIsNotNone(archived.json()["validation_report"]["archived_at"])
        report = self.client.get(
            f"/admin/datasets/{self.dataset.id}/report",
            headers=self.admin_headers,
        )
        self.assertEqual(report.status_code, 200)
        self.assertIsNotNone(report.json()["archived_at"])
        self.assertEqual(
            self.session.query(AuditLog)
            .filter_by(action="dataset_archived", record_id=self.dataset.id)
            .count(),
            1,
        )
        self.assertEqual(
            self.client.patch(archive_path, headers=self.admin_headers).status_code,
            409,
        )

        invalid_dataset = DatasetUpload(
            filename="invalid.csv",
            stored_filename="invalid.csv",
            uploaded_by="staff@example.com",
            uploaded_by_id=self.staff.id,
            validation_status="invalid",
            approval_status="pending",
            validation_report='{"row_count":0,"columns":[],"errors":["empty"]}',
        )
        self.session.add(invalid_dataset)
        self.session.commit()
        invalid_approval = self.client.patch(
            f"/admin/datasets/{invalid_dataset.id}/review",
            data={"status": "approved"},
            headers=self.admin_headers,
        )
        self.assertEqual(invalid_approval.status_code, 400)

    def test_admin_overview_and_notifications_use_database_records(self):
        overview = self.client.get("/admin/overview", headers=self.admin_headers)
        self.assertEqual(overview.status_code, 200)
        payload = overview.json()
        self.assertEqual(payload["court_registrations"]["pending"], 1)
        self.assertEqual(payload["court_registrations"]["approved"], 2)
        self.assertEqual(payload["datasets"]["total"], 1)
        self.assertEqual(payload["datasets"]["pending"], 1)

        notifications = self.client.get(
            "/admin/notifications", headers=self.admin_headers
        )
        self.assertEqual(notifications.status_code, 200)
        self.assertEqual(
            {item["type"] for item in notifications.json()},
            {"court_registration", "dataset_upload"},
        )
        health = self.client.get(
            "/admin/system/health", headers=self.admin_headers
        )
        self.assertEqual(health.json()["database"], "healthy")
        self.assertNotIn("SMTP_PASSWORD", health.text)

    def test_dataset_upload_uses_authenticated_identity(self):
        file = {
            "file": (
                "new.csv",
                b"case_number,title,case_type,court_name,filing_date\nC-1,Test,Civil,North Court,2026-01-01",
                "text/csv",
            )
        }
        anonymous = self.client.post("/admin/datasets/upload", files=file)
        self.assertEqual(anonymous.status_code, 401)
        unapproved = self.client.post(
            "/admin/datasets/upload",
            files=file,
            headers=self.pending_headers,
        )
        self.assertEqual(unapproved.status_code, 403)
        unapproved_history = self.client.get(
            "/admin/datasets/mine", headers=self.pending_headers
        )
        self.assertEqual(unapproved_history.status_code, 403)

        response = self.client.post(
            "/admin/datasets/upload",
            files=file,
            data={
                "uploaded_by": "forged@example.test",
                "uploaded_by_id": str(self.other_staff.id),
            },
            headers=self.staff_headers,
        )
        self.assertEqual(response.status_code, 200)
        record = self.session.query(DatasetUpload).filter_by(id=response.json()["id"]).one()
        self.assertEqual(record.uploaded_by, "staff@example.com")
        self.assertEqual(record.uploaded_by_id, self.staff.id)
        self.assertEqual(response.json()["dataset_id"], record.id)
        self.assertEqual(response.json()["uploaded_by_id"], self.staff.id)
        self.assertEqual(response.json()["source_type"], "court_cases")
        self.assertEqual(response.json()["processing_status"], "awaiting_approval")
        self.assertEqual(record.validation_status, "valid")
        uploaded_status = (
            self.session.query(UploadedCaseStatus)
            .filter_by(dataset_id=record.id, case_key="0")
            .one()
        )
        self.assertEqual(uploaded_status.case_number, "C-1")
        self.assertEqual(uploaded_status.status, "pending")
        self.assertEqual(uploaded_status.status_source, "defaulted_pending")

    def test_dataset_deletion_enforces_authenticated_uploader_ownership(self):
        stored_filename = "owned-upload.csv"
        canonical_filename = "owned-upload.canonical.csv"
        dataset_dir = dataset_routes.UPLOAD_DIR
        dataset_dir.mkdir(parents=True, exist_ok=True)
        (dataset_dir / stored_filename).write_text("original upload", encoding="utf-8")
        (dataset_dir / canonical_filename).write_text(
            "case_number,title,case_type,court_name,filing_date,status\n"
            "N-001,Uploaded duplicate,Civil,North Court,2026-01-01,pending\n",
            encoding="utf-8",
        )
        owned_dataset = DatasetUpload(
            filename=stored_filename,
            stored_filename=stored_filename,
            uploaded_by=self.staff.email,
            uploaded_by_id=self.staff.id,
            source_type="court_cases",
            processing_status="approved",
            validation_status="valid",
            approval_status="approved",
            validation_report=json.dumps({
                "invalid_rows": 0,
                "dataset_type": "court_cases",
                "canonical_filename": canonical_filename,
            }),
        )
        other_dataset = DatasetUpload(
            filename="other-owner.csv",
            stored_filename="other-owner.csv",
            uploaded_by=self.other_staff.email,
            uploaded_by_id=self.other_staff.id,
            source_type="court_cases",
            processing_status="approved",
            validation_status="valid",
            approval_status="approved",
            validation_report='{"invalid_rows":0,"dataset_type":"court_cases"}',
        )
        (dataset_dir / "other-owner.csv").write_text(
            "case_number,title,case_type,court_name,filing_date,status\n"
            "S-101,Other uploader case,Civil,South Court,2026-03-01,pending\n",
            encoding="utf-8",
        )
        self.session.add_all([owned_dataset, other_dataset])
        self.session.commit()
        dataset_id = owned_dataset.id

        self.assertEqual(
            self.client.delete(f"/admin/datasets/{dataset_id}").status_code,
            401,
        )
        self.assertEqual(
            self.client.delete(
                f"/admin/datasets/{dataset_id}",
                headers=self.other_headers,
            ).status_code,
            403,
        )
        self.assertEqual(
            self.client.delete(
                f"/admin/datasets/{dataset_id}",
                headers=self.admin_headers,
            ).status_code,
            204,
        )
        self.session.expire_all()
        self.assertIsNone(self.session.get(DatasetUpload, dataset_id))
        replacement = DatasetUpload(
            filename=stored_filename,
            stored_filename=stored_filename,
            uploaded_by=self.staff.email,
            uploaded_by_id=self.staff.id,
            source_type="court_cases",
            processing_status="approved",
            validation_status="valid",
            approval_status="approved",
            validation_report=json.dumps({
                "invalid_rows": 0,
                "dataset_type": "court_cases",
                "canonical_filename": canonical_filename,
            }),
        )
        self.session.add(replacement)
        self.session.commit()
        dataset_id = replacement.id
        public_user = AuthUser(
            email="public@example.com",
            password_hash=hash_password("public-password-long"),
            role="public_user",
            is_active=True,
        )
        self.session.add(public_user)
        self.session.commit()
        public_headers = {
            "Authorization": f"Bearer {create_access_token(public_user)}"
        }
        self.assertEqual(
            self.client.delete(
                f"/admin/datasets/{dataset_id}",
                headers=public_headers,
            ).status_code,
            403,
        )
        self.assertIsNotNone(self.session.get(DatasetUpload, dataset_id))

        removed = self.client.delete(
            f"/admin/datasets/{dataset_id}",
            headers=self.staff_headers,
        )
        self.assertEqual(removed.status_code, 204)
        self.session.expire_all()
        self.assertIsNone(self.session.get(DatasetUpload, dataset_id))
        self.assertFalse((dataset_dir / stored_filename).exists())
        self.assertFalse((dataset_dir / canonical_filename).exists())
        self.assertIsNotNone(self.session.get(DatasetUpload, other_dataset.id))
        self.assertIsNotNone(self.session.get(CourtCase, self.north_case.id))
        audit = self.session.query(AuditLog).filter_by(
            action="dataset_deleted",
            record_id=str(dataset_id),
        ).one()
        self.assertEqual(audit.actor_id, self.staff.id)

        listed = self.client.get("/admin/datasets/mine", headers=self.staff_headers)
        self.assertNotIn(dataset_id, {item["id"] for item in listed.json()})
        other_listed = self.client.get("/admin/datasets/mine", headers=self.other_headers)
        self.assertIn(other_dataset.id, {item["id"] for item in other_listed.json()})
        other_analytics = self.client.get(
            "/admin/datasets/analytics/mine?scope=all",
            headers=self.other_headers,
        )
        self.assertEqual(other_analytics.status_code, 200)
        self.assertEqual(other_analytics.json()["dataset_wide"]["total_cases"], 2)

        analytics = self.client.get(
            "/admin/datasets/analytics/mine?scope=all",
            headers=self.staff_headers,
        )
        self.assertEqual(analytics.status_code, 200)
        self.assertEqual(analytics.json()["dataset_wide"]["total_cases"], 2)
        self.assertEqual(analytics.json()["source_breakdown"], [{"source": "manual", "count": 2}])

    def test_five_row_dataset_report_persists_and_admin_can_preview(self):
        content = (
            b"case_number,title,case_type,court_name,filing_date\n"
            b"T-001,Property dispute,Civil,North Court,2026-01-01\n"
            b"T-002,Contract dispute,Civil,North Court,2026-01-02\n"
            b"T-003,Criminal matter,Criminal,North Court,2026-01-03\n"
            b"T-004,Family matter,Family,North Court,2026-01-04\n"
            b"T-005,Appeal,Appeal,North Court,2026-01-05\n"
        )
        with patch("app.admin.dataset_routes.send_admin_email", return_value=False):
            response = self.client.post(
                "/admin/datasets/upload",
                files={"file": ("five-cases.csv", content, "text/csv")},
                headers=self.staff_headers,
            )
        self.assertEqual(response.status_code, 200)
        result = response.json()
        self.assertEqual(result["validation_status"], "valid")
        self.assertEqual(result["approval_status"], "pending")
        self.assertEqual(result["validation_report"]["total_rows"], 5)
        self.assertEqual(result["validation_report"]["valid_rows"], 5)
        self.assertEqual(result["validation_report"]["invalid_rows"], 0)
        self.assertEqual(result["validation_report"]["file_size_bytes"], len(content))
        self.assertIsNotNone(result["created_at"])

        mine = self.client.get("/admin/datasets/mine", headers=self.staff_headers)
        self.assertEqual(mine.status_code, 200)
        self.assertEqual(mine.json()[0]["id"], result["id"])
        preview = self.client.get(
            f"/admin/datasets/{result['id']}/preview",
            headers=self.admin_headers,
        )
        self.assertEqual(preview.status_code, 200)
        self.assertEqual(len(preview.json()["preview_rows"]), 5)
        denied_preview = self.client.get(
            f"/admin/datasets/{result['id']}/preview",
            headers=self.staff_headers,
        )
        self.assertEqual(denied_preview.status_code, 403)

        with patch("app.admin.dataset_routes.send_admin_email", return_value=False):
            rejected_upload = self.client.post(
                "/admin/datasets/upload",
                files={
                    "file": (
                        "to-reject.csv",
                        content,
                        "text/csv",
                    )
                },
                headers=self.staff_headers,
            )
        rejection = self.client.patch(
            f"/admin/datasets/{rejected_upload.json()['id']}/review",
            data={"status": "rejected", "review_notes": "Out of scope."},
            headers=self.admin_headers,
        )
        self.assertEqual(rejection.status_code, 200)
        self.assertEqual(rejection.json()["approval_status"], "rejected")
        self.assertEqual(rejection.json()["review_notes"], "Out of scope.")

        live_analytics = self.client.get(
            "/admin/analytics/cases", headers=self.admin_headers
        )
        self.assertEqual(live_analytics.json()["total_cases"], 3)

    def test_court_model_run_is_authenticated_and_uploads_are_owner_scoped(self):
        endpoint = "/admin/datasets/analytics/models/run"
        self.assertEqual(self.client.post(endpoint, json={"mode": "demo"}).status_code, 401)

        demo_response = self.client.post(
            endpoint,
            json={"mode": "demo"},
            headers=self.staff_headers,
        )
        self.assertEqual(demo_response.status_code, 200)
        demo_payload = demo_response.json()
        self.assertEqual(demo_payload["source"]["mode"], "demo")
        self.assertTrue(demo_payload["executed_at"])
        self.assertEqual(len(demo_payload["results"]), 6)
        self.assertTrue(all(result["status"] == "ran" for result in demo_payload["results"]))

        dataset_dir = dataset_routes.UPLOAD_DIR
        dataset_dir.mkdir(parents=True, exist_ok=True)
        stored_filename = "approved-model-input.csv"
        (dataset_dir / stored_filename).write_bytes(
            dataset_routes.DEMO_COURT_DATASET.read_bytes()
        )
        uploaded = DatasetUpload(
            filename="approved-model-input.csv",
            stored_filename=stored_filename,
            uploaded_by="staff@example.com",
            uploaded_by_id=self.staff.id,
            validation_status="valid",
            approval_status="approved",
            validation_report='{"dataset_type":"court_cases","invalid_rows":0}',
        )
        self.session.add(uploaded)
        self.session.commit()

        own_response = self.client.post(
            endpoint,
            json={"mode": "upload", "dataset_id": uploaded.id},
            headers=self.staff_headers,
        )
        self.assertEqual(own_response.status_code, 200)
        own_payload = own_response.json()
        self.assertEqual(own_payload["source"]["dataset_id"], uploaded.id)
        self.assertTrue(all(result["status"] == "ran" for result in own_payload["results"]))

        other_response = self.client.post(
            endpoint,
            json={"mode": "upload", "dataset_id": uploaded.id},
            headers=self.other_headers,
        )
        self.assertEqual(other_response.status_code, 404)

    def test_approved_staff_can_close_only_cases_at_their_approved_court(self):
        endpoint = f"/court/cases/{self.north_case.id}/close"
        self.assertEqual(self.client.post(endpoint).status_code, 401)

        foreign_case_response = self.client.post(
            f"/court/cases/{self.north_case.id}/close",
            headers=self.other_headers,
        )
        self.assertEqual(foreign_case_response.status_code, 404)

        closed = self.client.post(endpoint, headers=self.staff_headers)
        self.assertEqual(closed.status_code, 200)
        payload = closed.json()
        self.assertEqual(payload["status"], "disposed")
        self.assertEqual(payload["decision_date"], date.today().isoformat())
        self.assertIsNone(payload["next_hearing_date"])

        audit = self.session.query(AuditLog).filter_by(
            action="court_case_closed",
            record_id=str(self.north_case.id),
        ).one()
        self.assertEqual(audit.actor_id, self.staff.id)
        self.assertIn('"new_status":"disposed"', audit.details)

        self.assertEqual(
            self.client.post(endpoint, headers=self.staff_headers).status_code,
            409,
        )

    def test_uploaded_case_closure_is_shared_only_with_linked_accounts(self):
        public_user = AuthUser(
            email="client@example.com",
            full_name="Linked Client",
            password_hash=hash_password("client-password-long"),
            role="public_user",
            is_active=True,
        )
        other_user = AuthUser(
            email="unlinked@example.com",
            password_hash=hash_password("unlinked-password-long"),
            role="public_user",
            is_active=True,
        )
        lawyer = AuthUser(
            email="linked-lawyer@example.com",
            full_name="Linked Lawyer",
            password_hash=hash_password("lawyer-password-long"),
            role="lawyer",
            is_active=True,
        )
        other_lawyer = AuthUser(
            email="unlinked-lawyer@example.com",
            password_hash=hash_password("unlinked-lawyer-password-long"),
            role="lawyer",
            is_active=True,
        )
        self.session.add_all([public_user, other_user, lawyer, other_lawyer])
        self.session.flush()
        self.session.execute(text(
            "CREATE TABLE lawyers (id INTEGER PRIMARY KEY, auth_user_id INTEGER)"
        ))
        self.session.execute(
            text("INSERT INTO lawyers (id, auth_user_id) VALUES (1, :user_id)"),
            {"user_id": lawyer.id},
        )

        dataset_dir = dataset_routes.UPLOAD_DIR
        dataset_dir.mkdir(parents=True, exist_ok=True)
        stored_filename = "linked-cases.csv"
        (dataset_dir / stored_filename).write_text(
            "case_number,title,case_type,court_name,status,filing_date,decision_date,next_hearing_date\n"
            "UP-001,Uploaded matter,Civil,North Court,pending,2026-01-01,,2026-12-01\n",
            encoding="utf-8",
        )
        dataset = DatasetUpload(
            filename=stored_filename,
            stored_filename=stored_filename,
            uploaded_by="staff@example.com",
            uploaded_by_id=self.staff.id,
            source_type="court_cases",
            validation_status="valid",
            approval_status="approved",
            validation_report=json.dumps({
                "dataset_type": "court_cases",
                "invalid_rows": 0,
                "columns": [
                    "case_number",
                    "title",
                    "case_type",
                    "court_name",
                    "status",
                    "filing_date",
                    "decision_date",
                    "next_hearing_date",
                ],
            }),
        )
        self.session.add(dataset)
        self.session.commit()

        dataset_cases = self.client.get(
            f"/admin/datasets/{dataset.id}/cases",
            headers=self.staff_headers,
        )
        self.assertEqual(dataset_cases.status_code, 200)
        self.assertEqual(dataset_cases.json()["cases"][0]["status"], "pending")
        self.assertEqual(
            self.client.get(
                f"/admin/datasets/{dataset.id}/cases",
                headers=self.other_headers,
            ).status_code,
            404,
        )

        ongoing = self.client.patch(
            f"/admin/datasets/{dataset.id}/case-status",
            json={
                "row_index": 0,
                "case_number": "UP-001",
                "status": "ongoing",
            },
            headers=self.staff_headers,
        )
        self.assertEqual(ongoing.status_code, 200, ongoing.text)
        self.assertEqual(ongoing.json()["status"], "ongoing")
        self.assertEqual(ongoing.json()["status_source"], "manual_verification")

        rejected_close = self.client.patch(
            f"/admin/datasets/{dataset.id}/case-status",
            json={
                "row_index": 0,
                "case_number": "UP-001",
                "status": "closed",
            },
            headers=self.staff_headers,
        )
        self.assertEqual(rejected_close.status_code, 422)

        updated = self.client.patch(
            f"/admin/datasets/{dataset.id}/case-status",
            json={
                "row_index": 0,
                "case_number": "UP-001",
                "status": "closed",
                "public_user_id": public_user.id,
                "lawyer_user_id": lawyer.id,
                "decision_date": date.today().isoformat(),
                "status_remarks": "Final judgement entered by the court.",
            },
            headers=self.staff_headers,
        )
        self.assertEqual(updated.status_code, 200, updated.text)
        self.assertEqual(updated.json()["status"], "closed")
        self.assertEqual(updated.json()["decision_date"], date.today().isoformat())
        self.assertEqual(
            updated.json()["status_remarks"],
            "Final judgement entered by the court.",
        )
        uploaded_analytics = self.client.get(
            "/admin/datasets/analytics/mine?scope=all&data_source=uploaded",
            headers=self.staff_headers,
        )
        self.assertEqual(uploaded_analytics.status_code, 200, uploaded_analytics.text)
        self.assertEqual(uploaded_analytics.json()["dataset_wide"]["disposed_cases"], 1)
        distribution = self.client.get(
            "/admin/datasets/analytics/status-distribution/mine",
            headers=self.staff_headers,
        )
        self.assertEqual(distribution.status_code, 200, distribution.text)
        self.assertEqual(distribution.json()["statuses"], [
            {"status": "pending", "count": 1},
            {"status": "ongoing", "count": 0},
            {"status": "closed", "count": 2},
        ])
        self.assertEqual(distribution.json()["unverified_cases"], 0)
        history = (
            self.session.query(AuditLog)
            .filter(AuditLog.action == "uploaded_case_status_changed")
            .order_by(AuditLog.id)
            .all()
        )
        self.assertEqual([json.loads(item.details)["new_status"] for item in history], [
            "ongoing",
            "closed",
        ])

        token_patch = patch.object(
            user_auth_routes,
            "JWT_SECRET",
            "workflow-test-secret-longer-than-32-bytes",
        )
        token_patch.start()
        self.addCleanup(token_patch.stop)
        public_headers = {
            "Authorization": f"Bearer {user_auth_routes.create_token(public_user.id, 'public_user', 'auth_users')}"
        }
        other_user_headers = {
            "Authorization": f"Bearer {user_auth_routes.create_token(other_user.id, 'public_user', 'auth_users')}"
        }
        lawyer_headers = {
            "Authorization": f"Bearer {user_auth_routes.create_token(lawyer.id, 'lawyer', 'auth_users')}"
        }
        other_lawyer_headers = {
            "Authorization": f"Bearer {user_auth_routes.create_token(other_lawyer.id, 'lawyer', 'auth_users')}"
        }
        self.assertEqual(
            self.client.get("/api/v1/cases/my-uploaded", headers=public_headers)
            .json()["cases"][0]["status"],
            "closed",
        )
        self.assertEqual(
            self.client.get("/api/v1/cases/my-uploaded", headers=other_user_headers)
            .json()["cases"],
            [],
        )
        self.assertEqual(
            self.client.get("/api/v1/lawyer/cases", headers=lawyer_headers)
            .json()["cases"][0]["status"],
            "closed",
        )
        self.assertEqual(
            self.client.get("/api/v1/lawyer/cases", headers=other_lawyer_headers)
            .json()["cases"],
            [],
        )

        admin_statuses = self.client.get(
            "/admin/datasets/case-statuses",
            headers=self.admin_headers,
        )
        self.assertEqual(admin_statuses.status_code, 200)
        self.assertEqual(admin_statuses.json()["cases"][0]["status"], "closed")

    def test_staff_dataset_analytics_use_approved_valid_court_scoped_uploads(self):
        temporary_uploads = tempfile.TemporaryDirectory()
        self.addCleanup(temporary_uploads.cleanup)
        upload_dir_patch = patch.object(
            dataset_routes,
            "UPLOAD_DIR",
            Path(temporary_uploads.name),
        )
        upload_dir_patch.start()
        self.addCleanup(upload_dir_patch.stop)
        dataset_dir = dataset_routes.UPLOAD_DIR
        stored_filename = "approved-north.csv"
        today = date.today()
        future_hearing = today + timedelta(days=30)
        past_hearing = today - timedelta(days=30)
        (dataset_dir / stored_filename).write_text(
            "case_number,title,case_type,court_name,filing_date,status,next_hearing_date\n"
            f"U-001,One,Civil,North Court,2026-01-01,pending,{future_hearing.isoformat()}\n"
            "U-002,Two,Civil,North Court,2026-02-01,disposed,\n"
            f"U-003,Three,Criminal,North Court,2026-02-03,pending,{today.isoformat()}\n"
            f"U-004,Four,Civil,South Court,2026-03-01,pending,{past_hearing.isoformat()}\n",
            encoding="utf-8",
        )
        approved_upload = DatasetUpload(
            filename="approved-north.csv",
            stored_filename=stored_filename,
            uploaded_by="staff@example.com",
            uploaded_by_id=self.staff.id,
            validation_status="valid",
            approval_status="approved",
            validation_report=json.dumps(
                {
                    "total_rows": 4,
                    "valid_rows": 4,
                    "invalid_rows": 0,
                    "columns": [
                        "case_number",
                        "title",
                        "case_type",
                        "court_name",
                        "filing_date",
                        "status",
                        "next_hearing_date",
                    ],
                }
            ),
        )
        other_staff_upload = DatasetUpload(
            filename="other-staff.csv",
            stored_filename="other-staff.csv",
            uploaded_by="other@example.com",
            uploaded_by_id=self.other_staff.id,
            validation_status="valid",
            approval_status="approved",
            validation_report='{"invalid_rows":0}',
        )
        pending_upload = DatasetUpload(
            filename="pending.csv",
            stored_filename="pending.csv",
            uploaded_by="staff@example.com",
            uploaded_by_id=self.staff.id,
            validation_status="valid",
            approval_status="pending",
            validation_report='{"invalid_rows":0}',
        )
        self.session.add_all([approved_upload, other_staff_upload, pending_upload])
        self.session.commit()

        response = self.client.get(
            "/admin/datasets/analytics/mine",
            headers=self.staff_headers,
        )
        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertEqual(payload["selected_dataset"]["id"], approved_upload.id)
        self.assertEqual(payload["approved_court_name"], "North Court")
        self.assertEqual(payload["dataset_cases"], 4)
        self.assertEqual(payload["total_cases"], 3)
        self.assertEqual(payload["dataset_wide"]["total_cases"], 4)
        self.assertEqual(
            payload["dataset_wide"]["by_court"],
            [
                {"label": "North Court", "count": 3, "percentage": 75.0},
                {"label": "South Court", "count": 1, "percentage": 25.0},
            ],
        )
        self.assertEqual(payload["total_rows"], 4)
        self.assertEqual(payload["valid_rows"], 4)
        self.assertEqual(payload["invalid_rows"], 0)
        self.assertEqual(
            next(item for item in payload["column_profile"] if item["column"] == "status"),
            {"column": "status", "non_empty": 4, "empty": 0},
        )
        self.assertEqual(payload["pending_cases"], 2)
        self.assertEqual(payload["disposed_cases"], 1)
        self.assertEqual(payload["upcoming_hearings"], 2)
        self.assertTrue(payload["status_available"])
        self.assertTrue(payload["hearing_dates_available"])
        self.assertEqual(
            payload["by_status"],
            [
                {"label": "pending", "count": 2},
                {"label": "ongoing", "count": 0},
                {"label": "closed", "count": 1},
                {"label": "unverified", "count": 0},
            ],
        )
        self.assertEqual(
            payload["by_type"],
            [
                {"label": "Civil", "count": 2, "percentage": 66.7},
                {"label": "Criminal", "count": 1, "percentage": 33.3},
                {"label": "Writ Petition", "count": 0, "percentage": 0},
                {"label": "Appeal", "count": 0, "percentage": 0},
                {"label": "Other", "count": 0, "percentage": 0},
            ],
        )
        self.assertEqual(
            payload["by_court"],
            [{"label": "North Court", "count": 3, "percentage": 100.0}],
        )
        february = next(
            item for item in payload["by_month"] if item["month"] == "2026-02"
        )
        self.assertEqual(february["count"], 2)
        filtered = self.client.get(
            f"/admin/datasets/analytics/mine?dataset_id={approved_upload.id}&case_type=Civil&status=disposed&date_from=2026-02-01&date_to=2026-02-28",
            headers=self.staff_headers,
        )
        self.assertEqual(filtered.status_code, 200)
        self.assertEqual(filtered.json()["total_cases"], 1)
        self.assertEqual(filtered.json()["dataset_wide"]["total_cases"], 1)
        self.assertEqual(filtered.json()["pending_cases"], 0)
        self.assertEqual(filtered.json()["disposed_cases"], 1)
        self.assertNotIn(
            other_staff_upload.id,
            {item["id"] for item in payload["available_datasets"]},
        )
        self.assertNotIn(
            pending_upload.id,
            {item["id"] for item in payload["available_datasets"]},
        )

        selected = self.client.get(
            f"/admin/datasets/analytics/mine?dataset_id={approved_upload.id}",
            headers=self.staff_headers,
        )
        self.assertEqual(selected.status_code, 200)
        archived = self.client.patch(
            f"/admin/datasets/{approved_upload.id}/archive",
            headers=self.admin_headers,
        )
        self.assertEqual(archived.status_code, 200)
        after_archive = self.client.get(
            "/admin/datasets/analytics/mine",
            headers=self.staff_headers,
        )
        self.assertNotIn(
            approved_upload.id,
            {item["id"] for item in after_archive.json()["available_datasets"]},
        )
        archived_selection = self.client.get(
            f"/admin/datasets/analytics/mine?dataset_id={approved_upload.id}",
            headers=self.staff_headers,
        )
        self.assertEqual(archived_selection.status_code, 404)
        hidden_upload = self.client.get(
            f"/admin/datasets/analytics/mine?dataset_id={other_staff_upload.id}",
            headers=self.staff_headers,
        )
        self.assertEqual(hidden_upload.status_code, 404)

        mismatch_filename = "approved-other-court.csv"
        (dataset_dir / mismatch_filename).write_text(
            "case_number,title,case_type,court_name,filing_date\n"
            "S-101,One,Civil,South Court,2026-01-01\n",
            encoding="utf-8",
        )
        mismatch_upload = DatasetUpload(
            filename=mismatch_filename,
            stored_filename=mismatch_filename,
            uploaded_by="staff@example.com",
            uploaded_by_id=self.staff.id,
            validation_status="valid",
            approval_status="approved",
            validation_report=json.dumps(
                {
                    "total_rows": 1,
                    "valid_rows": 1,
                    "invalid_rows": 0,
                    "columns": [
                        "case_number",
                        "title",
                        "case_type",
                        "court_name",
                        "filing_date",
                    ],
                }
            ),
        )
        self.session.add(mismatch_upload)
        self.session.commit()
        mismatch = self.client.get(
            f"/admin/datasets/analytics/mine?dataset_id={mismatch_upload.id}",
            headers=self.staff_headers,
        )
        self.assertEqual(mismatch.status_code, 200)
        self.assertEqual(mismatch.json()["dataset_cases"], 1)
        self.assertEqual(mismatch.json()["total_cases"], 0)
        self.assertTrue(all(item["count"] == 0 for item in mismatch.json()["by_type"]))

        legacy_filename = "approved-without-optional-fields.csv"
        (dataset_dir / legacy_filename).write_text(
            "case_number,title,case_type,court_name,filing_date\n"
            "N-101,Legacy Matter,Civil,North Court,2026-05-12\n",
            encoding="utf-8",
        )
        legacy_upload = DatasetUpload(
            filename=legacy_filename,
            stored_filename=legacy_filename,
            uploaded_by="staff@example.com",
            uploaded_by_id=self.staff.id,
            validation_status="valid",
            approval_status="approved",
            validation_report=json.dumps(
                {
                    "total_rows": 1,
                    "valid_rows": 1,
                    "invalid_rows": 0,
                    "columns": [
                        "case_number",
                        "title",
                        "case_type",
                        "court_name",
                        "filing_date",
                    ],
                }
            ),
        )
        self.session.add(legacy_upload)
        self.session.commit()
        legacy = self.client.get(
            f"/admin/datasets/analytics/mine?dataset_id={legacy_upload.id}",
            headers=self.staff_headers,
        )
        self.assertEqual(legacy.status_code, 200)
        self.assertFalse(legacy.json()["status_available"])
        self.assertFalse(legacy.json()["hearing_dates_available"])
        self.assertIsNone(legacy.json()["pending_cases"])
        self.assertIsNone(legacy.json()["disposed_cases"])
        self.assertIsNone(legacy.json()["upcoming_hearings"])

    def test_central_analytics_combines_manual_and_approved_uploads_without_duplicates(self):
        temporary_uploads = tempfile.TemporaryDirectory()
        self.addCleanup(temporary_uploads.cleanup)
        upload_dir_patch = patch.object(
            dataset_routes,
            "UPLOAD_DIR",
            Path(temporary_uploads.name),
        )
        upload_dir_patch.start()
        self.addCleanup(upload_dir_patch.stop)

        filename = "combined.canonical.csv"
        (dataset_routes.UPLOAD_DIR / filename).write_text(
            "case_number,title,case_type,court_name,filing_date,decision_date,status,next_hearing_date\n"
            "N-001,Duplicate manual case,Civil,North Court,2026-01-01,,pending,\n"
            "N-003,Uploaded criminal case,Criminal,North Court,2026-03-01,2026-04-15,disposed,\n"
            "S-101,Uploaded other court case,Civil,South Court,2026-05-01,,pending,2026-12-01\n",
            encoding="utf-8",
        )
        dataset = DatasetUpload(
            filename="combined.csv",
            stored_filename="combined.csv",
            uploaded_by="staff@example.com",
            uploaded_by_id=self.staff.id,
            validation_status="valid",
            approval_status="approved",
            validation_report=json.dumps(
                {
                    "total_rows": 3,
                    "valid_rows": 3,
                    "invalid_rows": 0,
                    "columns": [
                        "case_number",
                        "title",
                        "case_type",
                        "court_name",
                        "filing_date",
                        "decision_date",
                        "status",
                        "next_hearing_date",
                    ],
                    "canonical_filename": filename,
                }
            ),
        )
        self.session.add(dataset)
        self.session.commit()

        response = self.client.get(
            "/admin/datasets/analytics/mine?scope=all",
            headers=self.staff_headers,
        )
        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertEqual(payload["scope"], "all_sources")
        self.assertEqual(payload["dataset_wide"]["total_cases"], 4)
        self.assertEqual(payload["duplicate_records_removed"], 1)
        self.assertEqual(payload["source_breakdown"], [
            {"source": "manual", "count": 2},
            {"source": "uploaded", "count": 2},
        ])
        self.assertEqual(payload["court_specific"]["total_cases"], 3)
        self.assertEqual(payload["court_specific"]["pending_cases"], 1)
        self.assertEqual(payload["court_specific"]["disposed_cases"], 2)
        status_distribution = self.client.get(
            "/admin/datasets/analytics/status-distribution/mine",
            headers=self.staff_headers,
        )
        self.assertEqual(status_distribution.status_code, 200, status_distribution.text)
        self.assertEqual(status_distribution.json()["total_cases"], 3)
        self.assertEqual(status_distribution.json()["statuses"], [
            {"status": "pending", "count": 1},
            {"status": "ongoing", "count": 0},
            {"status": "closed", "count": 2},
        ])
        self.assertFalse(payload["document_analytics"]["available"])
        self.assertIn("metadata only", payload["document_analytics"]["reason"])
        self.assertIn(
            "duration_random_forest",
            {model["key"] for model in payload["model_inventory"]},
        )
        self.assertEqual(
            payload["model_inventory"][0]["execution_status"],
            "candidate_selection_on_dataset",
        )
        self.assertIn(
            "GradientBoostingRegressor",
            payload["model_inventory"][0]["candidate_algorithms"],
        )
        self.assertIn(
            "DummyRegressor",
            payload["model_inventory"][0]["candidate_algorithms"],
        )
        self.assertIn("duration_distribution", payload["dataset_wide"])
        self.assertIn("average_duration_days", payload["court_specific"])

        self.session.execute(text("DROP TABLE uploaded_case_statuses"))
        self.session.commit()
        analytics_without_status_migration = self.client.get(
            "/admin/datasets/analytics/mine?scope=all",
            headers=self.staff_headers,
        )
        self.assertEqual(
            analytics_without_status_migration.status_code,
            200,
            analytics_without_status_migration.text,
        )
        self.assertEqual(
            analytics_without_status_migration.json()["dataset_wide"]["total_cases"],
            4,
        )

        manual_only = self.client.get(
            "/admin/datasets/analytics/mine?scope=all&data_source=manual",
            headers=self.staff_headers,
        )
        self.assertEqual(manual_only.status_code, 200)
        self.assertEqual(manual_only.json()["dataset_wide"]["total_cases"], 2)

        uploaded_only = self.client.get(
            "/admin/datasets/analytics/mine?scope=all&data_source=uploaded",
            headers=self.staff_headers,
        )
        self.assertEqual(uploaded_only.status_code, 200)
        self.assertEqual(uploaded_only.json()["dataset_wide"]["total_cases"], 3)

        filtered = self.client.get(
            "/admin/datasets/analytics/mine?scope=all&case_type=Criminal&date_from=2026-03-01&date_to=2026-03-31",
            headers=self.staff_headers,
        )
        self.assertEqual(filtered.status_code, 200)
        self.assertEqual(filtered.json()["dataset_wide"]["total_cases"], 1)

        other_court = self.client.get(
            "/admin/datasets/analytics/mine?scope=all&data_source=manual",
            headers=self.other_headers,
        )
        self.assertEqual(other_court.status_code, 200)
        self.assertEqual(other_court.json()["dataset_wide"]["total_cases"], 1)
        self.assertEqual(
            other_court.json()["dataset_wide"]["by_court"][0]["label"],
            "South Court",
        )

    def test_dataset_analytics_profile_and_metrics_work_without_optional_columns(self):
        temporary_uploads = tempfile.TemporaryDirectory()
        self.addCleanup(temporary_uploads.cleanup)
        upload_dir_patch = patch.object(
            dataset_routes,
            "UPLOAD_DIR",
            Path(temporary_uploads.name),
        )
        upload_dir_patch.start()
        self.addCleanup(upload_dir_patch.stop)

        filename = "sparse-columns.csv"
        (dataset_routes.UPLOAD_DIR / filename).write_text(
            "status,notes\npending,First record\ndisposed,\n",
            encoding="utf-8",
        )
        dataset = DatasetUpload(
            filename=filename,
            stored_filename=filename,
            uploaded_by="staff@example.com",
            uploaded_by_id=self.staff.id,
            validation_status="valid",
            approval_status="approved",
            validation_report=json.dumps(
                {
                    "total_rows": 2,
                    "valid_rows": 2,
                    "invalid_rows": 0,
                    "columns": ["status", "notes"],
                }
            ),
        )
        self.session.add(dataset)
        self.session.commit()

        response = self.client.get(
            f"/admin/datasets/analytics/mine?dataset_id={dataset.id}",
            headers=self.staff_headers,
        )
        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertEqual(payload["dataset_wide"]["total_cases"], 2)
        self.assertEqual(
            payload["dataset_wide"]["by_status"],
            [
                {"label": "pending", "count": 1},
                {"label": "ongoing", "count": 0},
                {"label": "closed", "count": 1},
                {"label": "unverified", "count": 0},
            ],
        )
        self.assertEqual(payload["dataset_wide"]["by_type"], [])
        self.assertEqual(payload["dataset_wide"]["by_court"], [])
        self.assertEqual(payload["dataset_wide"]["by_month"], [])
        self.assertFalse(payload["filters"]["case_type_available"])
        self.assertFalse(payload["filters"]["court_available"])
        self.assertFalse(payload["filters"]["filing_date_available"])
        self.assertEqual(
            payload["column_profile"],
            [
                {"column": "status", "non_empty": 2, "empty": 0},
                {"column": "notes", "non_empty": 1, "empty": 1},
            ],
        )
        self.assertEqual(payload["court_specific"]["total_cases"], 0)

    def test_repository_dataset_upload_sample_validates_through_api(self):
        sample_path = (
            Path(__file__).resolve().parents[2]
            / "datasets"
            / "court"
            / "test_upload.csv"
        )
        self.assertTrue(sample_path.is_file())
        with patch("app.admin.dataset_routes.send_admin_email", return_value=False):
            response = self.client.post(
                "/admin/datasets/upload",
                files={
                    "file": (
                        sample_path.name,
                        sample_path.read_bytes(),
                        "text/csv",
                    )
                },
                headers=self.staff_headers,
            )
        self.assertEqual(response.status_code, 200)
        report = response.json()["validation_report"]
        self.assertEqual(report["total_rows"], 2)
        self.assertEqual(report["valid_rows"], 2)
        self.assertEqual(report["invalid_rows"], 0)

    def test_dataset_validation_captures_missing_empty_bad_date_and_duplicate_rows(self):
        content = (
            b"case_number,title,court_name,filing_date,status\n"
            b"D-001,First,North Court,not-a-date,wrong\n"
            b"D-001,,North Court,2026-01-02,pending\n"
        )
        with patch("app.admin.dataset_routes.send_admin_email", return_value=False):
            response = self.client.post(
                "/admin/datasets/upload",
                files={"file": ("invalid.csv", content, "text/csv")},
                headers=self.staff_headers,
            )
        self.assertEqual(response.status_code, 200)
        result = response.json()
        report = result["validation_report"]
        self.assertEqual(result["validation_status"], "invalid")
        self.assertEqual(result["approval_status"], "pending")
        self.assertEqual(report["total_rows"], 2)
        self.assertEqual(report["valid_rows"], 0)
        self.assertEqual(report["invalid_rows"], 2)
        self.assertIn("case_type", report["missing_columns"])
        self.assertTrue(any("not a valid date" in error for row in report["row_errors"] for error in row["errors"]))
        self.assertTrue(any("duplicated" in error for row in report["row_errors"] for error in row["errors"]))
        self.assertTrue(any("title is required" in error for row in report["row_errors"] for error in row["errors"]))
        self.assertTrue(any("status value(s) are unverified" in warning for warning in report["warnings"]))
        approval = self.client.patch(
            f"/admin/datasets/{result['id']}/review",
            data={"status": "approved"},
            headers=self.admin_headers,
        )
        self.assertEqual(approval.status_code, 400)

    def test_dataset_validation_reports_duplicate_headers_and_accepts_warning_rows(self):
        duplicate_headers = (
            b"case_number,case_number,title,case_type,court_name,filing_date\n"
            b"D-001,D-002,Title,Civil,North Court,2026-01-01\n"
        )
        with patch("app.admin.dataset_routes.send_admin_email", return_value=False):
            duplicate_response = self.client.post(
                "/admin/datasets/upload",
                files={
                    "file": (
                        "duplicate-headers.csv",
                        duplicate_headers,
                        "text/csv",
                    )
                },
                headers=self.staff_headers,
            )
            warning_response = self.client.post(
                "/admin/datasets/upload",
                files={
                    "file": (
                        "extra-column.csv",
                        b"case_number,title,case_type,court_name,filing_date,source\nW-001,Title,Civil,North Court,2026-01-01,import\n",
                        "text/csv",
                    )
                },
                headers=self.staff_headers,
            )
        self.assertEqual(duplicate_response.status_code, 200)
        duplicate_report = duplicate_response.json()["validation_report"]
        self.assertEqual(duplicate_report["validation_status"], "invalid")
        self.assertTrue(any("Duplicate column names" in error for error in duplicate_report["errors"]))
        self.assertEqual(warning_response.status_code, 200)
        warning_report = warning_response.json()["validation_report"]
        self.assertEqual(warning_report["validation_status"], "valid")
        self.assertEqual(warning_report["outcome"], "accepted_with_warnings")
        self.assertTrue(any("Unexpected columns" in warning for warning in warning_report["warnings"]))

    def test_xlsx_dataset_upload_is_parsed_and_validated(self):
        workbook = Workbook()
        sheet = workbook.active
        sheet.append(["case_number", "title", "case_type", "court_name", "filing_date"])
        sheet.append(["X-001", "XLSX case", "Civil", "North Court", "2026-01-10"])
        content = BytesIO()
        workbook.save(content)
        with patch("app.admin.dataset_routes.send_admin_email", return_value=False):
            response = self.client.post(
                "/admin/datasets/upload",
                files={
                    "file": (
                        "cases.xlsx",
                        content.getvalue(),
                        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    )
                },
                headers=self.staff_headers,
            )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["validation_report"]["total_rows"], 1)
        self.assertEqual(response.json()["validation_status"], "valid")

    def test_dataset_upload_rejects_unsupported_binary_oversize_and_malformed_files(self):
        unsupported = self.client.post(
            "/admin/datasets/upload",
            files={"file": ("cases.exe", b"\x00\xffnot-text", "application/octet-stream")},
            headers=self.staff_headers,
        )
        self.assertEqual(unsupported.status_code, 400)
        self.assertEqual(dataset_routes.MAX_FILE_SIZE, 1024 * 1024 * 1024)
        with patch.object(dataset_routes, "MAX_FILE_SIZE", 32):
            oversized = self.client.post(
                "/admin/datasets/upload",
                files={"file": ("oversized.csv", b"x" * 33, "text/csv")},
                headers=self.staff_headers,
            )
        self.assertEqual(oversized.status_code, 413)
        malformed = self.client.post(
            "/admin/datasets/upload",
            files={"file": ("broken.csv", b'"unterminated', "text/csv")},
            headers=self.staff_headers,
        )
        self.assertEqual(malformed.status_code, 400)
        malformed_xlsx = self.client.post(
            "/admin/datasets/upload",
            files={"file": ("broken.xlsx", b"PKbroken", "application/octet-stream")},
            headers=self.staff_headers,
        )
        self.assertEqual(malformed_xlsx.status_code, 400)

    def test_ingestion_preview_mapping_import_and_report_are_owner_scoped(self):
        content = (
            b"docket,title,case_type,court_name,date_filed\n"
            b"MAP-001,Property matter,Civil,North Court,2026-01-02\n"
        )
        preview = self.client.post(
            "/admin/datasets/ingestion/preview",
            files={"file": ("mapped.csv", content, "text/csv")},
            data={"dataset_type": "court_cases"},
            headers=self.staff_headers,
        )
        self.assertEqual(preview.status_code, 200)
        preview_data = preview.json()
        self.assertEqual(preview_data["detected_format"], "CSV")
        self.assertEqual(preview_data["source_columns"][0], "docket")
        self.assertNotIn("case_number", preview_data["field_mappings"])
        self.assertEqual(preview_data["preview_rows"][0]["docket"], "MAP-001")

        mappings = {
            "case_number": "docket",
            "title": "title",
            "case_type": "case_type",
            "court_name": "court_name",
            "filing_date": "date_filed",
        }
        checked = self.client.post(
            "/admin/datasets/ingestion/preview",
            files={"file": ("mapped.csv", content, "text/csv")},
            data={
                "dataset_type": "court_cases",
                "field_mappings": json.dumps(mappings),
            },
            headers=self.staff_headers,
        )
        self.assertEqual(checked.status_code, 200)
        self.assertEqual(checked.json()["report"]["validation_status"], "valid")
        self.assertEqual(checked.json()["preview_rows"][0]["case_number"], "MAP-001")

        with patch("app.admin.dataset_routes.send_admin_email", return_value=False):
            imported = self.client.post(
                "/admin/datasets/ingestion/import",
                files={"file": ("mapped.csv", content, "text/csv")},
                data={
                    "dataset_type": "court_cases",
                    "field_mappings": json.dumps(mappings),
                },
                headers=self.staff_headers,
            )
        self.assertEqual(imported.status_code, 200)
        dataset = imported.json()
        stored_record = self.session.get(DatasetUpload, dataset["id"])
        self.assertEqual(dataset["approval_status"], "pending")
        self.assertEqual(dataset["validation_report"]["field_mappings"], mappings)
        self.assertEqual(dataset["validation_report"]["detected_format"], "CSV")
        original_path = dataset_routes.UPLOAD_DIR / stored_record.stored_filename
        canonical_path = dataset_routes.UPLOAD_DIR / dataset["validation_report"]["canonical_filename"]
        self.assertEqual(original_path.read_bytes(), content)
        self.assertIn("case_number", canonical_path.read_text(encoding="utf-8").splitlines()[0])

        report_response = self.client.get(
            f"/admin/datasets/{dataset['id']}/report",
            headers=self.staff_headers,
        )
        self.assertEqual(report_response.status_code, 200)
        report = report_response.json()
        self.assertEqual(report["original_format"], "CSV")
        self.assertEqual(report["valid_records"], 1)
        self.assertEqual(report["field_mappings"], mappings)
        denied = self.client.get(
            f"/admin/datasets/{dataset['id']}/report",
            headers=self.other_headers,
        )
        self.assertEqual(denied.status_code, 404)

        approved = self.client.patch(
            f"/admin/datasets/{dataset['id']}/review",
            data={"status": "approved"},
            headers=self.admin_headers,
        )
        self.assertEqual(approved.status_code, 200)
        analytics = self.client.get(
            "/admin/datasets/analytics/mine",
            headers=self.staff_headers,
        )
        self.assertEqual(analytics.status_code, 200)
        self.assertEqual(analytics.json()["dataset_cases"], 1)

    def test_case_submission_requires_approved_staff_and_court_scope(self):
        payload = {
            "case_number": "N-002",
            "title": "North filing",
            "case_type": "Civil",
            "court_name": "North Court",
            "filing_date": "2026-02-01",
        }
        denied = self.client.post("/court/cases", json=payload)
        self.assertEqual(denied.status_code, 401)
        pending = self.client.post(
            "/court/cases", json=payload, headers=self.pending_headers
        )
        self.assertEqual(pending.status_code, 403)
        cross_court = self.client.post(
            "/court/cases",
            json={**payload, "case_number": "X-001", "court_name": "South Court"},
            headers=self.staff_headers,
        )
        self.assertEqual(cross_court.status_code, 403)
        allowed = self.client.post(
            "/court/cases",             json={**payload, "case_number": "N-003"}, headers=self.staff_headers
        )
        self.assertEqual(allowed.status_code, 201)
        outside_court = self.client.get(
            f"/court/cases/{self.south_case.id}", headers=self.staff_headers
        )
        self.assertEqual(outside_court.status_code, 404)

    def test_password_login_normalizes_email_and_enforces_request_status(self):
        admin_login = self.client.post(
            "/auth/login",
            json={"email": " ADMIN@EXAMPLE.COM ", "password": "admin-password-long"},
        )
        self.assertEqual(admin_login.status_code, 200)
        self.assertEqual(admin_login.json()["role"], "admin")

        successful = self.client.post(
            "/auth/login",
            json={"email": " STAFF@EXAMPLE.COM ", "password": "staff-password-long"},
        )
        self.assertEqual(successful.status_code, 200)
        self.assertEqual(successful.json()["role"], "court_staff")

        invalid = self.client.post(
            "/auth/login",
            json={"email": "staff@example.com", "password": "incorrect-password"},
        )
        self.assertEqual(invalid.status_code, 401)
        unknown = self.client.post(
            "/auth/login",
            json={"email": "nobody@example.com", "password": "incorrect-password"},
        )
        self.assertEqual(unknown.status_code, 401)
        self.assertEqual(invalid.json(), unknown.json())

        pending = self.client.post(
            "/auth/login",
            json={"email": "pending@example.com", "password": "pending-password-long"},
        )
        self.assertEqual(pending.status_code, 403)
        self.assertIn("awaiting", pending.json()["detail"])

        rejected = self.client.post(
            "/auth/login",
            json={"email": "rejected@example.com", "password": "rejected-password-long"},
        )
        self.assertEqual(rejected.status_code, 403)
        self.assertIn("not approved", rejected.json()["detail"])

    def test_login_rejects_missing_malformed_and_invalid_credentials(self):
        missing = self.client.post("/auth/login", json={"email": "staff@example.com"})
        self.assertEqual(missing.status_code, 422)
        malformed_email = self.client.post(
            "/auth/login",
            json={"email": "not-an-email", "password": "some-password"},
        )
        self.assertEqual(malformed_email.status_code, 422)
        empty_password = self.client.post(
            "/auth/login",
            json={"email": "staff@example.com", "password": ""},
        )
        self.assertEqual(empty_password.status_code, 422)

    def test_login_reports_missing_token_secret_as_service_unavailable(self):
        with patch.dict(os.environ, {"AUTH_TOKEN_SECRET": ""}):
            response = self.client.post(
                "/auth/login",
                json={
                    "email": "staff@example.com",
                    "password": "staff-password-long",
                },
            )
        self.assertEqual(response.status_code, 503)
        self.assertIn("not configured", response.json()["detail"])

    def test_development_bootstrap_commands_refuse_production(self):
        with patch.dict(os.environ, {"APP_ENV": "production"}):
            with self.assertRaises(SystemExit):
                create_admin.main()
            with self.assertRaises(SystemExit):
                provision_dev_staff.main()

    def test_vite_cors_origins_are_allowed(self):
        for origin in ("http://localhost:5174", "http://localhost:5175"):
            response = self.client.options(
                "/auth/login",
                headers={
                    "Origin": origin,
                    "Access-Control-Request-Method": "POST",
                },
            )
            self.assertEqual(response.status_code, 200)
            self.assertEqual(
                response.headers["access-control-allow-origin"],
                origin,
            )

    def test_registration_creates_pending_account_and_duplicate_is_blocked(self):
        payload = {
            "court_name": "New Court",
            "court_type": "District",
            "designation": "Court clerk",
            "contact_person": "New Staff",
            "email": "  New.Staff@Example.com ",
            "address": "9 Justice Road",
            "password": "new-staff-password",
        }
        with patch("app.court.routes.send_admin_email", return_value=False):
            registered = self.client.post("/court/access-requests", json=payload)
            duplicate = self.client.post("/court/access-requests", json=payload)
        self.assertEqual(registered.status_code, 201)
        self.assertEqual(registered.json()["status"], "pending")
        self.assertEqual(registered.json()["designation"], "Court clerk")
        self.assertTrue(registered.json()["has_account"])
        self.assertEqual(duplicate.status_code, 409)
        self.assertEqual(
            self.session.query(CourtAccessRequest)
            .filter_by(email="new.staff@example.com")
            .count(),
            1,
        )
        user = (
            self.session.query(AuthUser)
            .filter_by(email="new.staff@example.com")
            .one()
        )
        self.assertEqual(user.access_request_id, registered.json()["id"])
        self.assertNotEqual(user.password_hash, payload["password"])
        self.assertEqual(user.role, "court_staff")

        blocked_login = self.client.post(
            "/auth/login",
            json={
                "email": "new.staff@example.com",
                "password": payload["password"],
            },
        )
        self.assertEqual(blocked_login.status_code, 403)
        self.assertIn("awaiting", blocked_login.json()["detail"])

        approved = self.client.patch(
            f"/admin/access-requests/{registered.json()['id']}",
            json={"status": "approved"},
            headers=self.admin_headers,
        )
        self.assertEqual(approved.status_code, 200)
        request_listing = self.client.get(
            "/admin/access-requests", headers=self.admin_headers
        )
        self.assertTrue(
            next(
                item["has_account"]
                for item in request_listing.json()
                if item["id"] == registered.json()["id"]
            )
        )
        login = self.client.post(
            "/auth/login",
            json={
                "email": "new.staff@example.com",
                "password": payload["password"],
            },
        )
        self.assertEqual(login.status_code, 200)

    def test_registration_requires_non_blank_designation(self):
        response = self.client.post(
            "/court/access-requests",
            json={
                "court_name": "New Court",
                "court_type": "District",
                "designation": "   ",
                "contact_person": "New Staff",
                "email": "new.staff@example.com",
                "address": "9 Justice Road",
                "password": "new-staff-password",
            },
        )
        self.assertEqual(response.status_code, 422)
        self.assertEqual(
            self.session.query(CourtAccessRequest)
            .filter_by(email="new.staff@example.com")
            .count(),
            0,
        )

    def test_registration_does_not_claim_legacy_request_without_account(self):
        legacy = CourtAccessRequest(
            court_name="Legacy Court",
            court_type="District",
            email="legacy@example.com",
            contact_person="Legacy Staff",
            address="10 Justice Road",
            status="approved",
        )
        self.session.add(legacy)
        self.session.commit()
        response = self.client.post(
            "/court/access-requests",
            json={
                "court_name": "Legacy Court",
                "court_type": "District",
                "designation": "Court clerk",
                "contact_person": "Legacy Staff",
                "email": "legacy@example.com",
                "address": "10 Justice Road",
                "password": "attempted-password",
            },
        )
        self.assertEqual(response.status_code, 409)
        self.assertIsNone(
            self.session.query(AuthUser)
            .filter_by(email="legacy@example.com")
            .first()
        )

    def test_case_response_includes_decision_date_and_duplicate_is_reported(self):
        payload = {
            "case_number": "N-DISPOSED-001",
            "title": "Disposed north matter",
            "case_type": "Civil",
            "court_name": "North Court",
            "filing_date": "2026-01-01",
            "status": "disposed",
            "decision_date": "2026-03-02",
        }
        created = self.client.post(
            "/court/cases", json=payload, headers=self.staff_headers
        )
        self.assertEqual(created.status_code, 201)
        self.assertEqual(created.json()["decision_date"], "2026-03-02")

        details = self.client.get(
            f"/court/cases/{created.json()['id']}", headers=self.staff_headers
        )
        self.assertEqual(details.status_code, 200)
        self.assertEqual(details.json()["decision_date"], "2026-03-02")
        self.assertEqual(
            self.session.query(AuditLog)
            .filter_by(action="court_case_created", record_id=str(created.json()["id"]))
            .count(),
            1,
        )

        duplicate = self.client.post(
            "/court/cases", json=payload, headers=self.staff_headers
        )
        self.assertEqual(duplicate.status_code, 409)

    def test_registration_review_is_admin_only_and_one_time(self):
        pending_request = (
            self.session.query(CourtAccessRequest)
            .filter_by(email="pending@example.com")
            .one()
        )
        path = f"/admin/access-requests/{pending_request.id}"
        denied = self.client.patch(
            path,
            json={"status": "approved"},
            headers=self.staff_headers,
        )
        self.assertEqual(denied.status_code, 403)
        approved = self.client.patch(
            path,
            json={"status": "approved", "review_notes": "Verified by admin"},
            headers=self.admin_headers,
        )
        self.assertEqual(approved.status_code, 200)
        repeated = self.client.patch(
            path,
            json={"status": "rejected"},
            headers=self.admin_headers,
        )
        self.assertEqual(repeated.status_code, 409)

    def test_admin_invite_creates_single_use_approved_staff_account(self):
        request = CourtAccessRequest(
            court_name="Invite Court",
            court_type="District",
            email="invite@example.com",
            contact_person="Invite Staff",
            address="4 Justice Road",
            status="pending",
        )
        self.session.add(request)
        self.session.commit()
        approved = self.client.patch(
            f"/admin/access-requests/{request.id}",
            json={"status": "approved"},
            headers=self.admin_headers,
        )
        self.assertEqual(approved.status_code, 200)

        with patch.object(auth_routes, "send_email", return_value=False):
            invitation = self.client.post(
                f"/auth/admin/access-requests/{request.id}/invite",
                headers=self.admin_headers,
            )
        self.assertEqual(invitation.status_code, 200)
        invitation_token = invitation.json()["invitation_token"]
        completion = self.client.post(
            "/auth/complete-staff-invite",
            json={
                "token": invitation_token,
                "password": "a-secure-new-password",
            },
        )
        self.assertEqual(completion.status_code, 201)
        login = self.client.post(
            "/auth/login",
            json={
                "email": "invite@example.com",
                "password": "a-secure-new-password",
            },
        )
        self.assertEqual(login.status_code, 200)
        repeated = self.client.post(
            "/auth/complete-staff-invite",
            json={
                "token": invitation_token,
                "password": "another-secure-password",
            },
        )
        self.assertEqual(repeated.status_code, 400)

    def test_case_analytics_uses_live_records_and_filters(self):
        response = self.client.get(
            "/admin/analytics/cases?case_type=Civil&court_name=North+Court",
            headers=self.admin_headers,
        )
        self.assertEqual(response.status_code, 200)
        report = response.json()
        self.assertEqual(report["source"], "live_court_cases")
        self.assertEqual(report["total_cases"], 2)
        self.assertEqual(report["pending_cases"], 1)
        self.assertEqual(report["disposed_cases"], 1)
        self.assertEqual(report["by_case_type"], [{"label": "Civil", "count": 2}])
        self.assertEqual(report["by_court"], [{"label": "North Court", "count": 2}])
        self.assertEqual(report["datasets"]["total"], 1)
        self.assertEqual(report["datasets"]["pending"], 1)
        self.assertEqual(report["monthly"], [
            {"month": "2026-01", "filed": 2, "disposed": 0},
            {"month": "2026-03", "filed": 0, "disposed": 1},
        ])
        self.assertEqual(report["duration_case_count"], 1)
        self.assertEqual(report["duration_distribution"]["31-90 days"], 1)

    def test_case_analytics_includes_deduplicated_lawyer_caseloads(self):
        self.session.execute(text("""
            CREATE TABLE lawyers (
                id INTEGER PRIMARY KEY,
                name VARCHAR(150) NOT NULL,
                specialization VARCHAR(100),
                is_active BOOLEAN NOT NULL DEFAULT 1,
                auth_user_id INTEGER UNIQUE,
                source_lawyer_id VARCHAR(10)
            )
        """))
        lawyer_account = AuthUser(
            email="lawyer@example.com",
            full_name="Lawyer One",
            password_hash=hash_password("lawyer-password-long"),
            role="lawyer",
            is_active=True,
        )
        self.session.add(lawyer_account)
        self.session.flush()
        self.session.execute(
            text("""
                INSERT INTO lawyers (
                    id, name, specialization, is_active, auth_user_id, source_lawyer_id
                )
                VALUES (1, 'Lawyer One', 'Criminal Law', 1, :user_id, 'L001')
            """),
            {"user_id": lawyer_account.id},
        )

        approved_dataset = DatasetUpload(
            filename="lawyer-cases.csv",
            stored_filename="lawyer-cases.csv",
            uploaded_by="staff@example.com",
            uploaded_by_id=self.staff.id,
            validation_status="valid",
            approval_status="approved",
            validation_report="{}",
        )
        duplicate_dataset = DatasetUpload(
            filename="lawyer-cases-copy.csv",
            stored_filename="lawyer-cases-copy.csv",
            uploaded_by="staff@example.com",
            uploaded_by_id=self.staff.id,
            validation_status="valid",
            approval_status="approved",
            validation_report="{}",
        )
        self.session.add_all([approved_dataset, duplicate_dataset])
        self.session.flush()
        self.session.add_all([
            UploadedCaseStatus(
                dataset_id=approved_dataset.id,
                case_number="L-CASE-1",
                case_key="1",
                title="Linked pending case",
                case_type="Civil",
                court_name="North Court",
                filing_date=date(2026, 1, 5),
                status="pending",
                lawyer_user_id=lawyer_account.id,
                updated_by_id=self.staff.id,
            ),
            UploadedCaseStatus(
                dataset_id=duplicate_dataset.id,
                case_number="L-CASE-1",
                case_key="1",
                title="Duplicate linked case",
                case_type="Civil",
                court_name="North Court",
                filing_date=date(2026, 1, 5),
                status="closed",
                decision_date=date(2026, 3, 10),
                lawyer_user_id=lawyer_account.id,
                updated_by_id=self.staff.id,
            ),
            UploadedCaseStatus(
                dataset_id=approved_dataset.id,
                case_number="L-CASE-2",
                case_key="2",
                title="Second pending case",
                case_type="Civil",
                court_name="North Court",
                filing_date=date(2026, 2, 5),
                status="pending",
                lawyer_user_id=lawyer_account.id,
                updated_by_id=self.staff.id,
            ),
        ])
        self.session.execute(text("""
            CREATE TABLE consultation_requests (
                id INTEGER PRIMARY KEY,
                lawyer_id INTEGER,
                status VARCHAR(30),
                requested_date DATETIME
            )
        """))
        self.session.execute(text("""
            INSERT INTO consultation_requests (id, lawyer_id, status, requested_date)
            VALUES (1, 1, 'Accepted', '2026-01-10 10:00:00'),
                   (2, 1, 'Completed', '2026-01-11 10:00:00'),
                   (3, 1, 'Pending', '2026-01-12 10:00:00')
        """))
        self.session.commit()

        sample_cases = {
            "cases": [
                {
                    "case_number": "HIST-1",
                    "title": "Historical criminal sample",
                    "case_type": "Criminal",
                    "stage": "Trial",
                    "status": "Pending",
                    "filing_date": "2025-01-02",
                    "disposal_date": None,
                    "court_level": "District",
                    "court_type": "Criminal",
                },
            ],
            "count": 1,
        }
        with patch(
            "app.admin.analytics.get_historical_case_examples_for_specialization",
            return_value=sample_cases,
        ):
            response = self.client.get(
                "/admin/analytics/cases?case_type=Civil&court_name=North+Court",
                headers=self.admin_headers,
            )

        self.assertEqual(response.status_code, 200, response.text)
        caseloads = response.json()["lawyer_caseloads"]
        self.assertEqual(caseloads["lawyer_count"], 1)
        self.assertEqual(caseloads["lawyers_with_cases"], 1)
        self.assertEqual(caseloads["total_cases"], 2)
        self.assertEqual(caseloads["pending_cases"], 1)
        self.assertEqual(caseloads["closed_cases"], 1)
        self.assertEqual(caseloads["consultation_count"], 2)
        self.assertEqual(caseloads["status_distribution"], {"closed": 1, "pending": 1})
        self.assertEqual(caseloads["by_case_type"], [{"label": "Civil", "count": 2}])
        self.assertEqual(caseloads["by_court"], [{"label": "North Court", "count": 2}])
        self.assertEqual(
            caseloads["monthly"],
            [
                {"month": "2026-01", "filed": 1, "disposed": 0},
                {"month": "2026-02", "filed": 1, "disposed": 0},
                {"month": "2026-03", "filed": 0, "disposed": 1},
            ],
        )
        self.assertEqual(caseloads["duration_case_count"], 1)
        self.assertEqual(caseloads["duration_distribution"]["31-90 days"], 1)
        self.assertEqual(len(caseloads["cases"]), 2)
        self.assertEqual(
            {case["case_number"] for case in caseloads["cases"]},
            {"L-CASE-1", "L-CASE-2"},
        )
        lawyer = caseloads["lawyers"][0]
        self.assertEqual(lawyer["source_lawyer_id"], "L001")
        self.assertEqual(lawyer["specialization"], "Criminal Law")
        self.assertEqual(lawyer["court_linked_cases"], 2)
        self.assertEqual(lawyer["pending_cases"], 1)
        self.assertEqual(lawyer["closed_cases"], 1)
        self.assertEqual(lawyer["accepted_consultations"], 1)
        self.assertEqual(lawyer["completed_consultations"], 1)
        self.assertEqual(lawyer["total_matters"], 4)
        self.assertEqual(lawyer["historical_sample_category"], "Criminal")
        self.assertEqual(lawyer["historical_sample_count"], 1)
        self.assertEqual(lawyer["historical_sample_pending_count"], 1)
        self.assertEqual(caseloads["historical_sample_case_count"], 1)
        self.assertEqual(
            caseloads["historical_sample_cases"][0]["matched_lawyer_ids"],
            [lawyer["lawyer_id"]],
        )
        self.assertEqual(
            caseloads["historical_sample_cases"][0]["case_number"],
            "HIST-1",
        )
        self.assertEqual(caseloads["total_cases"], 2)

    def test_ticket_ownership_admin_updates_and_private_notes(self):
        created = self.client.post(
            "/helpdesk/tickets",
            json={
                "subject": "Need access help",
                "description": "Unable to sign in to the portal.",
                "category": "Login/Access",
                "priority": "High",
            },
            headers=self.staff_headers,
        )
        self.assertEqual(created.status_code, 201)
        ticket = created.json()
        other_details = self.client.get(
            f"/helpdesk/tickets/{ticket['id']}", headers=self.other_headers
        )
        self.assertEqual(other_details.status_code, 404)
        other_list = self.client.get("/helpdesk/tickets", headers=self.other_headers)
        self.assertEqual(other_list.json(), [])

        note_response = self.client.post(
            f"/helpdesk/tickets/{ticket['id']}/internal-notes",
            json={"body": "Internal investigation detail"},
            headers=self.admin_headers,
        )
        self.assertEqual(note_response.status_code, 201)
        staff_details = self.client.get(
            f"/helpdesk/tickets/{ticket['id']}", headers=self.staff_headers
        ).json()
        self.assertNotIn("internal_notes", staff_details)
        admin_details = self.client.get(
            f"/helpdesk/tickets/{ticket['id']}", headers=self.admin_headers
        ).json()
        self.assertEqual(len(admin_details["internal_notes"]), 1)

        unresolved = self.client.patch(
            f"/helpdesk/tickets/{ticket['id']}",
            json={"status": "resolved"},
            headers=self.admin_headers,
        )
        self.assertEqual(unresolved.status_code, 400)
        updated = self.client.patch(
            f"/helpdesk/tickets/{ticket['id']}",
            json={"status": "resolved", "resolution_notes": "Access restored."},
            headers=self.admin_headers,
        )
        self.assertEqual(updated.status_code, 200)
        self.assertEqual(updated.json()["status"], "resolved")

    def test_document_upload_and_download_are_court_scoped(self):
        path = f"/court/cases/{self.north_case.id}/documents"
        uploaded = self.client.post(
            path,
            files={"file": ("order.pdf", b"%PDF-1.7\nexample", "application/pdf")},
            data={"document_type": "court_order"},
            headers=self.staff_headers,
        )
        self.assertEqual(uploaded.status_code, 201)
        document_id = uploaded.json()["id"]
        anonymous = self.client.get(f"/court/documents/{document_id}/download")
        self.assertEqual(anonymous.status_code, 401)
        denied = self.client.get(
            f"/court/documents/{document_id}/download",
            headers=self.other_headers,
        )
        self.assertEqual(denied.status_code, 404)
        allowed = self.client.get(
            f"/court/documents/{document_id}/download",
            headers=self.staff_headers,
        )
        self.assertEqual(allowed.status_code, 200)
        self.assertEqual(allowed.content, b"%PDF-1.7\nexample")
        admin_download = self.client.get(
            f"/court/documents/{document_id}/download",
            headers=self.admin_headers,
        )
        self.assertEqual(admin_download.status_code, 200)

    def test_document_rejects_unsafe_filename_and_non_pdf(self):
        unsafe_name = self.client.post(
            f"/court/cases/{self.north_case.id}/documents",
            files={"file": ("../escape.pdf", b"%PDF-1.7\nx", "application/pdf")},
            data={"document_type": "court_order"},
            headers=self.staff_headers,
        )
        self.assertEqual(unsafe_name.status_code, 400)
        invalid_pdf = self.client.post(
            f"/court/cases/{self.north_case.id}/documents",
            files={"file": ("readme.pdf", b"not a PDF", "application/pdf")},
            data={"document_type": "other"},
            headers=self.staff_headers,
        )
        self.assertEqual(invalid_pdf.status_code, 400)


if __name__ == "__main__":
    unittest.main()
