# Inputs & Config

ValiantFlow decouples workflow code from environment-specific lists and settings using typed `InputField` definitions and a layered per-environment `ConfigStore`.

## Layered Environment Configuration (`ConfigStore`)

`ConfigStore` merges three JSON layers in ascending precedence order for the active environment (`dev`, `uat`, `prod`):

1. `config/config.common.json` — shared defaults across all environments (version-controlled).
2. `config/config.{env}.json` — environment-specific overrides (version-controlled).
3. `.valiant/config.{env}.json` — local or runtime overrides (gitignored).

Override the config directory with `VALIANT_CONFIG_DIR` (defaults to `./config`).

### Example Config Files

`config/config.common.json`:

```json
{
  "regions": {
    "value": ["us-east-1", "eu-west-1", "ap-south-1"],
    "description": "Supported deployment regions"
  },
  "clusters_by_region": {
    "value": {
      "us-east-1": ["use1-core", "use1-edge"],
      "eu-west-1": ["euw1-core"],
      "ap-south-1": ["aps1-core"]
    },
    "description": "Kubernetes clusters grouped by region"
  }
}
```

`config/config.prod.json`:

```json
{
  "regions": {
    "value": ["us-east-1", "eu-west-1"],
    "description": "Production-approved regions"
  }
}
```

### Reading and Writing Config in Python

```python
from valiantflow import ConfigStore

regions = ConfigStore.get("regions", default=[], env="prod")
all_entries = ConfigStore.get_all(env="uat")

# Write to a specific layer: scope="common" | "env" | "local"
ConfigStore.set("release_window", "02:00 UTC", description="Nightly window", env="prod", scope="env")
```

You can also view and edit entries from the **Config** modal in the Web UI or via the `/api/config` REST endpoints (see [API Reference](api.md#config)).

## Dynamic Dropdowns & Cascading Inputs

Define rich form controls with `InputField` and `InputType`:

```python
from valiantflow import InputField, InputType, Workflow, step, workflow

@workflow(name="cluster_deploy", description="Deploy a service to a regional cluster")
class ClusterDeploy(Workflow):
    def inputs(self):
        return [
            InputField(
                name="region",
                type=InputType.SELECT,
                options_source="regions",
                searchable=True,
            ),
            InputField(
                name="cluster",
                type=InputType.SELECT,
                options_source="clusters_by_region",
                depends_on="region",
                searchable=True,
            ),
            InputField(
                name="service_tag",
                type=InputType.SELECT,
                options_resolver="resolve_tags",
                depends_on="cluster",
                searchable=True,
            ),
            InputField(
                name="dry_run",
                type=InputType.CHECKBOX,
                default=False,
                advanced=True,
                help_text="Validate manifests without applying changes",
            ),
            InputField(
                name="timeout_seconds",
                type=InputType.NUMBER,
                default=300,
                min_value=30,
                max_value=1800,
                advanced=True,
            ),
        ]

    async def resolve_tags(self, depends_value=None, env="dev", q=""):
        tags = ["v1.4.2", "v1.4.1", "v1.4.0"]
        return [{"value": t, "label": f"{t} ({depends_value or env})"} for t in tags]

    @step("Deploy")
    def deploy(self, region: str, cluster: str, service_tag: str, dry_run: bool):
        return f"Deployed {service_tag} to {cluster} in {region} (dry_run={dry_run})"
```

### Option Resolution Order

When the UI or API requests `/api/workflows/{workflow_id}/inputs/{field_name}/options`, ValiantFlow resolves choices in this order:

1. **`options_resolver`**: Calls the named sync or async method on the workflow instance. Supported parameters (`env`, `q`, `depends_value`, `values`, or any sibling input name) are injected automatically.
2. **`options_source`**: Looks up the key in `ConfigStore` for the active environment. If `depends_on` is set and the stored value is a `dict`, it selects `raw[depends_value]`.
3. **Static `options`**: Falls back to `InputField.options`.

### `InputField` Parameters

| Parameter | Type | Purpose |
| :--- | :--- | :--- |
| `type` | `InputType` | `TEXT`, `PASSWORD`, `NUMBER`, `BOOLEAN`, `SELECT`, `DATE`, `EMAIL`, `CHECKBOX`, `JSON`. |
| `options_source` | `str` | `ConfigStore` key supplying dropdown options (list or `{parent: [...]}` map). |
| `options_resolver` | `str` | Workflow method name returning dynamic options (`list[str]` or `list[{"value", "label"}]`). |
| `depends_on` | `str` | Parent input name; changing it automatically refreshes this field's options. |
| `searchable` | `bool` | Renders a filterable combobox in the UI. |
| `advanced` | `bool` | Places the field inside a collapsible **Advanced** section to keep forms uncluttered. |
| `remember` | `bool` | Persists the operator's last non-sensitive value in browser `localStorage` (default `True`). |
| `sensitive` | `bool` | Masks the value in logs, run history, and API responses (auto-enabled for `InputType.PASSWORD`). |
| `validation_regex` | `str` | Optional regex pattern checked before execution. |
