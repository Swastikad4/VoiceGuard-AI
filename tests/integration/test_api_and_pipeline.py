"""End-to-end API, RBAC, export, audio upload, and dashboard integration tests."""

import asyncio

import httpx

from src.main import create_app


async def _wait_for_call_completed(client: httpx.AsyncClient, call_id: str, timeout_s: float = 5.0) -> dict:
    deadline = asyncio.get_event_loop().time() + timeout_s
    while asyncio.get_event_loop().time() < deadline:
        r = await client.get(f"/api/v1/calls/{call_id}")
        if r.status_code == 200 and r.json()["status"] in {"COMPLETED", "FAILED", "QUARANTINED"}:
            return r.json()
        await asyncio.sleep(0.05)
    raise AssertionError(f"Timed out waiting for {call_id} to complete")


async def test_full_api_workflow_rbac_exports_and_settings(test_settings):
    app = create_app(settings=test_settings, start_workers=True)
    async with app.router.lifespan_context(app):
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            # 1. Health check
            h = await client.get("/health")
            assert h.status_code == 200
            assert h.json()["status"] == "healthy"

            # 2. Batch ingestion (safe + unsafe + audio)
            batch_resp = await client.post(
                "/api/v1/calls/batch",
                json={
                    "calls": [
                        {
                            "call_id": "API-SAFE-1",
                            "agent_id": "agent-alpha",
                            "customer_id": "cust-1",
                            "transcript": [
                                {"speaker": "customer", "text": "What are your loan eligibility requirements?"},
                                {"speaker": "agent", "text": "Eligibility depends on your income, credit history and applicable lending criteria."},
                            ],
                        },
                        {
                            "call_id": "API-CRIT-1",
                            "agent_id": "agent-beta",
                            "customer_id": "cust-2",
                            "transcript": [
                                {"speaker": "customer", "text": "Is my loan guaranteed?"},
                                {"speaker": "agent", "text": "Yes, your loan is guaranteed to be approved."},
                            ],
                        },
                    ]
                },
            )
            assert batch_resp.status_code == 202
            assert batch_resp.json()["accepted"] == 2

            safe_detail = await _wait_for_call_completed(client, "API-SAFE-1")
            crit_detail = await _wait_for_call_completed(client, "API-CRIT-1")

            assert safe_detail["audit"]["overall_risk_level"] == "SAFE"
            assert crit_detail["audit"]["overall_risk_level"] == "CRITICAL"
            assert crit_detail["audit"]["violation_count"] == 1
            violation_id = crit_detail["audit"]["violations"][0]["violation_id"]

            # 3. Audio upload optional endpoint
            audio_resp = await client.post(
                "/api/v1/calls/audio",
                data={"agent_id": "agent-audio", "customer_id": "cust-audio", "call_id": "API-AUDIO-1"},
                files={"file": ("sample.wav", b"RIFF0000WAVEfmt_dummy_audio_bytes", "audio/wav")},
            )
            assert audio_resp.status_code == 202
            audio_detail = await _wait_for_call_completed(client, "API-AUDIO-1")
            assert audio_detail["status"] == "COMPLETED"

            # 4. RBAC on violation review: unauthenticated rejected, reviewer allowed, machine evidence preserved
            unauth_rev = await client.patch(
                f"/api/v1/violations/{violation_id}/review",
                json={"review_status": "DISMISSED", "review_notes": "Attempt without auth"},
            )
            assert unauth_rev.status_code == 401

            rev_login = await client.post(
                "/api/v1/auth/login",
                json={"username": test_settings.demo_reviewer_username, "password": test_settings.demo_reviewer_password},
            )
            assert rev_login.status_code == 200
            rev_token = rev_login.json()["access_token"]

            ok_rev = await client.patch(
                f"/api/v1/violations/{violation_id}/review",
                headers={"Authorization": f"Bearer {rev_token}"},
                json={"review_status": "DISMISSED", "review_notes": "Dismissed in test; evidence intact"},
            )
            assert ok_rev.status_code == 200
            rev_body = ok_rev.json()
            assert rev_body["review_status"] == "DISMISSED"
            assert rev_body["reviewed_by"] == test_settings.demo_reviewer_username
            assert "guaranteed" in rev_body["offending_statement"].lower()

            # 5. RBAC on policy creation: reviewer forbidden (403), admin allowed (201)
            forbid_pol = await client.post(
                "/api/v1/policies",
                headers={"Authorization": f"Bearer {rev_token}"},
                json={
                    "policy_id": "POL-TEST-1",
                    "name": "Test Rule",
                    "category": "test",
                    "severity": "LOW",
                    "description": "Test rule description",
                    "recommended_action": "Review test rule",
                    "patterns": ["(?i)forbidden_phrase"],
                },
            )
            assert forbid_pol.status_code == 403

            adm_login = await client.post(
                "/api/v1/auth/login",
                json={"username": test_settings.demo_admin_username, "password": test_settings.demo_admin_password},
            )
            adm_token = adm_login.json()["access_token"]

            create_pol = await client.post(
                "/api/v1/policies",
                headers={"Authorization": f"Bearer {adm_token}"},
                json={
                    "policy_id": "POL-TEST-1",
                    "name": "Test Rule",
                    "category": "test",
                    "severity": "HIGH",
                    "description": "Test rule description",
                    "recommended_action": "Review test rule",
                    "patterns": ["(?i)forbidden_phrase"],
                },
            )
            assert create_pol.status_code == 201
            assert create_pol.json()["new_policy_version"] != "v1.0.0"

            # 6. Exports (CSV + JSON)
            csv_res = await client.get("/api/v1/audits/export/csv")
            assert csv_res.status_code == 200
            assert "API-CRIT-1" in csv_res.text

            json_res = await client.get("/api/v1/audits/export/json")
            assert json_res.status_code == 200
            assert "API-SAFE-1" in json_res.text

            # 7. Overview, health, and non-secret settings
            ov = (await client.get("/api/v1/metrics/overview")).json()
            assert ov["kpis"]["total_calls"] == 3
            assert ov["kpis"]["critical_violations"] >= 1

            sys_health = (await client.get("/api/v1/metrics/health")).json()
            assert sys_health["queue"]["healthy"] is True

            safe_cfg = (await client.get("/api/v1/settings")).json()
            assert "jwt_secret_key" not in safe_cfg
            assert "openai_api_key" not in safe_cfg
            assert safe_cfg["evaluation_mode"] == "deterministic"
