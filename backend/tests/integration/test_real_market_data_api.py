import math


def _observations(n: int = 120) -> list[dict]:
    obs = []
    dt_start = __import__("datetime").datetime(
        2024, 1, 1, tzinfo=__import__("datetime").timezone.utc
    )
    for i in range(n):
        close = 1.0 + 0.001 * i + math.sin(i / 5) * 0.01
        obs.append(
            {
                "timestamp": (dt_start + __import__("datetime").timedelta(days=i)).isoformat(),
                "open": close,
                "high": close + 0.005,
                "low": close - 0.005,
                "close": close,
                "volume": 1000,
            }
        )
    return obs


def _problem() -> dict:
    return {
        "problem_id": "demo",
        "version": "1.0.0",
        "instrument_scope": ["EURUSD"],
        "input_timeframe": "D1",
        "price_basis": "close",
        "feature_availability_policy": "point_in_time",
        "prediction_reference": "observation_close",
        "prediction_horizon": 1,
        "target_type": "future_return",
        "target_units": "fraction",
        "eligibility_rules": [],
        "label_generation_method": "exact_future_observation",
        "missing_observation_policy": "drop_row",
        "required_historical_coverage": 20,
        "evaluation_protocol": "chronological_holdout",
        "known_limitations": [],
        "max_features": 64,
    }


def test_data_source_unconfigured(client) -> None:
    response = client.get("/api/v1/data-source")
    assert response.status_code == 200
    data = response.json()["data"]
    assert data["configuration"]["base_url_configured"] is False
    assert data["configuration"]["credential_configured"] is False
    assert data["connectivity"]["state"] in {"unconfigured", "unavailable"}


def test_research_readiness_with_observations(client) -> None:
    body = {
        "observations": _observations(120),
        "problem": _problem(),
        "lookback": 20,
        "n_folds": 3,
        "min_train_samples": 30,
        "model_families": ["ridge_regression"],
        "random_seed": 1,
    }
    response = client.post("/api/v1/research/readiness", json=body)
    assert response.status_code == 200
    data = response.json()["data"]
    assert "ready" in data
    assert isinstance(data["findings"], list)
    assert data["experiment_validation"]["valid"] is True


def test_retrieve_historical_requires_instrument(client) -> None:
    response = client.post("/api/v1/historical-data/retrieve", json={})
    assert response.status_code == 422


def test_retrieve_historical_unconfigured(client) -> None:
    body = {
        "instrument": "EURUSD",
        "timeframe": "D1",
        "start": "2024-01-01T00:00:00Z",
        "end": "2024-02-01T00:00:00Z",
        "provider_id": "real-provider",
    }
    response = client.post("/api/v1/historical-data/retrieve", json=body)
    assert response.status_code == 400
    assert "not configured" in response.json()["error"]["message"].lower()


def test_historical_provider_inventory_matches_declared_response_contract(client) -> None:
    from types import SimpleNamespace

    class FakeUpstream:
        is_configured = True

        async def list_providers(self, *, request_id: str):
            return SimpleNamespace(
                errors=[],
                data=[
                    SimpleNamespace(
                        provider_id="twelve-data",
                        provider_type=SimpleNamespace(value="real"),
                        configured=True,
                        connection_status=SimpleNamespace(value="available"),
                        capabilities=[
                            SimpleNamespace(value="historical_candles"),
                            SimpleNamespace(value="latest_quote"),
                        ],
                        last_connection_test_success=True,
                    )
                ],
            )

    client.app.state.analysis_service._upstream = FakeUpstream()
    response = client.get("/api/v1/historical-data/providers")

    assert response.status_code == 200
    data = response.json()["data"]
    assert data["status"] == "available"
    assert data["providers"] == [
        {
            "provider_id": "twelve-data",
            "provider_type": "real",
            "configured": True,
            "connection_status": "available",
            "historical_candles_supported": True,
            "connection_test_succeeded": True,
        }
    ]


def test_enabled_lifecycle_inbox_status_uses_same_envelope_as_disabled(client) -> None:
    class FakeLifecycleConsumer:
        def status(self):
            return {
                "signature_verified_events": 12,
                "source_attested_events": 9,
                "pending_source_attestation_events": 3,
                "conflicts": 1,
                "quarantined_deliveries": 2,
                "unique_lifecycle_aggregates": 4,
                "highest_transition_sequence": 7,
                "persisted_signatures_reverified_on_replay": True,
                "replay_fails_closed_on_integrity_error": True,
            }

        async def stop(self):
            return None

    client.app.state.lifecycle_evidence_consumer = FakeLifecycleConsumer()
    response = client.get("/api/v1/forecasting/lifecycle-evidence/status")

    assert response.status_code == 200
    data = response.json()["data"]
    assert data["enabled"] is True
    assert data["inbox"]["signature_verified_events"] == 12
    assert data["inbox"]["source_attested_events"] == 9
    assert data["inbox"]["pending_source_attestation_events"] == 3
    assert data["forecast_eligible"] is False


def test_disabled_lifecycle_consumer_does_not_claim_empty_persisted_inbox(client) -> None:
    response = client.get("/api/v1/forecasting/lifecycle-evidence/status")

    assert response.status_code == 200
    data = response.json()["data"]
    assert data["enabled"] is False
    assert data["inbox"] is None
    assert data["forecast_eligible"] is False
    assert "counts are unavailable" in data["reason"]
