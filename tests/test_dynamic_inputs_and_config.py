"""
Tests for ConfigStore (shared cross-workflow metadata) and dynamic/cascading
workflow input options resolution (/api/config and /api/workflows/{id}/inputs/{field}/options).
"""
import json
from typing import List

from fastapi.testclient import TestClient

from backend.valiant import ConfigStore, InputField, InputType, Workflow, step
from backend.valiant.api.app import app
from backend.valiant.core.registry import registry


def test_config_store_crud_and_cascading_options(tmp_path, monkeypatch):
    cfg_file = tmp_path / "config.json"
    monkeypatch.setenv("VALIANT_CONFIG_FILE", str(cfg_file))

    ConfigStore.set("regions", ["us-east-1", "eu-west-1"], description="AWS regions")
    ConfigStore.set(
        "clusters_by_region",
        {
            "us-east-1": [{"value": "eks-us-1", "label": "US Prod Cluster 1"}, "eks-us-2"],
            "eu-west-1": ["eks-eu-1"],
        },
        description="Clusters mapped by region",
    )

    assert ConfigStore.get("regions") == ["us-east-1", "eu-west-1"]
    assert ConfigStore.resolve_options("regions") == [
        {"value": "us-east-1", "label": "us-east-1"},
        {"value": "eu-west-1", "label": "eu-west-1"},
    ]
    assert ConfigStore.resolve_options("clusters_by_region", depends_value="us-east-1") == [
        {"value": "eks-us-1", "label": "US Prod Cluster 1"},
        {"value": "eks-us-2", "label": "eks-us-2"},
    ]
    assert ConfigStore.resolve_options("clusters_by_region", depends_value="eu-west-1") == [
        {"value": "eks-eu-1", "label": "eks-eu-1"},
    ]

    with TestClient(app) as client:
        res_all = client.get("/api/config")
        assert res_all.status_code == 200
        assert "regions" in res_all.json()["data"]

        res_put = client.put(
            "/api/config/teams",
            json={"value": ["platform", "data-eng"], "description": "Owner teams"},
        )
        assert res_put.status_code == 200
        assert ConfigStore.get("teams") == ["platform", "data-eng"]

        res_del = client.delete("/api/config/teams")
        assert res_del.status_code == 200
        assert ConfigStore.get("teams") is None


def test_layered_per_env_config_precedence(tmp_path, monkeypatch):
    """Verify common < env < local precedence in ConfigStore and /api/config?env=..."""
    cfg_dir = tmp_path / "config"
    local_dir = tmp_path / ".valiant"
    monkeypatch.delenv("VALIANT_CONFIG_FILE", raising=False)
    monkeypatch.setenv("VALIANT_CONFIG_DIR", str(cfg_dir))
    monkeypatch.setenv("VALIANT_LOCAL_CONFIG_DIR", str(local_dir))

    ConfigStore.set("regions", ["us-east-1", "eu-west-1"], scope="common")
    ConfigStore.set("log_level", "INFO", scope="common")
    ConfigStore.set("log_level", "DEBUG", env="dev", scope="env")
    ConfigStore.set("log_level", "WARNING", env="prod", scope="env")
    ConfigStore.set("local_flag", True, env="dev", scope="local")

    assert ConfigStore.get("regions", env="prod") == ["us-east-1", "eu-west-1"]
    assert ConfigStore.get("log_level", env="dev") == "DEBUG"
    assert ConfigStore.get("log_level", env="prod") == "WARNING"
    assert ConfigStore.get("local_flag", env="dev") is True
    assert ConfigStore.get("local_flag", env="prod") is None

    with TestClient(app) as client:
        dev_res = client.get("/api/config?env=dev").json()["data"]
        assert dev_res["regions"]["source"] == "common"
        assert dev_res["log_level"]["source"] == "dev"
        assert dev_res["local_flag"]["source"] == "local"

        prod_res = client.get("/api/config?env=prod").json()["data"]
        assert prod_res["log_level"]["value"] == "WARNING"
        assert prod_res["log_level"]["source"] == "prod"


def test_dynamic_workflow_input_options_resolver_and_config_source(tmp_path, monkeypatch):
    cfg_file = tmp_path / "config.json"
    monkeypatch.setenv("VALIANT_CONFIG_FILE", str(cfg_file))

    ConfigStore.set("shared_regions", ["us-east-1", "eu-west-1"])
    ConfigStore.set(
        "shared_clusters",
        {
            "us-east-1": ["us-alpha", "us-beta"],
            "eu-west-1": ["eu-gamma"],
        },
    )

    class _DynamicTestWorkflow(Workflow):
        name = "Dynamic Input Test"

        def inputs(self) -> List[InputField]:
            return [
                InputField(
                    name="region",
                    type=InputType.SELECT,
                    options_source="shared_regions",
                    searchable=True,
                ),
                InputField(
                    name="cluster",
                    type=InputType.SELECT,
                    options_source="shared_clusters",
                    depends_on="region",
                    searchable=True,
                ),
                InputField(
                    name="service",
                    type=InputType.SELECT,
                    options_resolver="resolve_services",
                    depends_on="cluster",
                    searchable=True,
                ),
            ]

        async def resolve_services(self, depends_value=None, env="dev", q=""):
            if depends_value == "us-alpha":
                return [
                    {"value": "svc-auth", "label": f"Auth Service ({env})"},
                    {"value": "svc-billing", "label": f"Billing Service ({env})"},
                ]
            return [{"value": "svc-core", "label": "Core Service"}]

        @step("Run")
        def run_step(self):
            return self.success("ok")

    registry.register("_dynamic_test_wf", _DynamicTestWorkflow, is_default=True)
    try:
        with TestClient(app) as client:
            # 1. Shared config source (regions)
            r1 = client.get("/api/workflows/_dynamic_test_wf/inputs/region/options")
            assert r1.status_code == 200
            assert [i["value"] for i in r1.json()["data"]] == ["us-east-1", "eu-west-1"]

            # 2. Cascading config source (cluster depends on region)
            r2 = client.get(
                "/api/workflows/_dynamic_test_wf/inputs/cluster/options?depends_value=us-east-1"
            )
            assert r2.status_code == 200
            assert [i["value"] for i in r2.json()["data"]] == ["us-alpha", "us-beta"]

            # 3. Async Python resolver + search query q + env
            r3 = client.get(
                "/api/workflows/_dynamic_test_wf/inputs/service/options",
                params={"depends_value": "us-alpha", "q": "auth", "env": "uat"},
            )
            assert r3.status_code == 200
            assert r3.json()["data"] == [{"value": "svc-auth", "label": "Auth Service (uat)"}]

            # 4. context_json parent resolution
            r4 = client.get(
                "/api/workflows/_dynamic_test_wf/inputs/cluster/options",
                params={"context_json": json.dumps({"region": "eu-west-1"})},
            )
            assert r4.status_code == 200
            assert [i["value"] for i in r4.json()["data"]] == ["eu-gamma"]
    finally:
        registry._workflows.pop("_dynamic_test_wf", None)
        registry._default_workflow_ids.discard("_dynamic_test_wf")
