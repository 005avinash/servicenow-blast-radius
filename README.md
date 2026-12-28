# ServiceNow Code Impact & Delta Blast-Radius Engine

A **zero-dependency static code analysis and interactive dependency visualization engine** for ServiceNow platform artifacts and Delta Update Sets. Built purely with the Python Standard Library, this engine parses multi-file ServiceNow XML exports across 10 core metadata classes, resolves cross-scope dependencies, unwraps `<sys_update_xml>` delta payloads, and generates a self-contained, offline-ready **3-Column SVG Blast-Radius Explorer**.

---

## Key Capabilities

* **Zero External Dependencies:** Runs anywhere Python 3.8+ is installed—no `pip install`, no third-party graph libraries, and no external CDN scripts in the generated HTML explorer (ideal for air-gapped or enterprise-restricted environments).
* **Two-Pass Multi-File XML Extraction (`src/extractor.py`):**
  * Parses 10 ServiceNow artifact classes: `sys_store_app`, `sys_script_include`, `sys_script` (Business Rules), `sys_script_client`, `sys_ui_action` (disambiguated with `[sys_id]` labels), `sys_ui_page`, `sys_processor`, `sys_properties`, `sysauto` (Scheduled Jobs), and `sysevent_script_action`.
  * **Pass 1:** Maps `sys_scope` GUIDs to human-readable application scopes (`global`, `sn_hr_core`, `x_*`) and catalogs all active artifacts.
  * **Pass 2:** Unwraps retrieved or local **Delta Update Sets** (`<sys_update_xml>` `<payload>` XML strings) to flag modified records without requiring live instance API access.
* **Static Regex Dependency & Inheritance Parser (`src/parser.py`):**
  * Extracts `Object.extendsObject(...)` class inheritance chains.
  * Detects same-scope and cross-scope `Script Include` instantiations and static method calls.
  * Captures `GlideAjax` client-to-server calls, `GlideRecord` / `GlideRecordSecure` / `GlideAggregate` table queries, `gs.getProperty()` reads, and `gs.eventQueue()` triggers.
* **Interactive 3-Column SVG Blast-Radius Explorer (`src/visualizer.py`):**
  * Embeds Base64-encoded JSON graph payloads directly inside a native HTML/SVG application.
  * Features instant **"Starts With" artifact search**, **gold `[DELTA]` node highlighting** for Update Set impact triage, upstream/downstream traversal, and a collapsible **Impact Details sidebar**.

---
![ServiceNow Code Impact & Delta Blast-Radius Explorer](docs/Blast radius.jpg)
 

## Empirical Scalability Benchmarks

Evaluated against a full enterprise ServiceNow XML export, the engine constructs the complete directed dependency graph $G = (V, E)$ in seconds using pure Python:

| Metric | Measured Scale |
| :--- | :--- |
| **Active Artifacts ($|V|$)** | **18,198** |
| **Directed Dependency Edges ($|E|$)** | **28,508** |
| **Inheritance Chains (`extendsObject`)** | **1,434** |
| **Scoped Applications Resolved** | **766** |
| **Runtime Dependencies** | **0 (100% Python Standard Library)** |

---

## Repository Structure

```text
servicenow-blast-radius-engine/
├── src/
│   ├── extractor.py        # Two-pass XML parser, scope GUID resolver & Delta payload unwrapper
│   ├── parser.py           # Static regex analyzer for JS/Jelly dependencies & inheritance
│   └── visualizer.py       # Zero-CDN 3-column SVG Blast-Radius Explorer generator
├── sample_data/            # Curated, sanitized OOB ServiceNow XML fixtures & sample Delta Update Set
├── docs/                   # Architecture diagrams, regex reference & technical paper figures
├── tests/                  # Unit tests validating regex edge cases & XML unwrapping
├── .gitignore
├── CONTRIBUTING.md
├── LICENSE
└── README.md
```

---

## Quick Start (Run on Included Sample Data)

1. **Clone the repository:**
   ```bash
   git clone https://github.com/<your-username>/servicenow-blast-radius-engine.git
   cd servicenow-blast-radius-engine
   ```

2. **Run the engine against the curated OOB sample dataset:**
   ```bash
   python -m src.visualizer --input sample_data/ --output blast_radius_demo.html
   ```
   *(Adjust the CLI entry point/flags if your runner script uses positional arguments or a `main.py` wrapper.)*

3. **Explore the Blast Radius:**
   Open `blast_radius_demo.html` in any modern web browser. Search for an artifact in the top search bar, inspect upstream callers (Column 1), the focal node (Column 2), and downstream dependencies (Column 3), or toggle `[DELTA]` nodes highlighted in gold.

---

## Running on Your Own ServiceNow Instance Data

To analyze your own ServiceNow environment without granting external API credentials:

1. **Export Baseline Metadata XMLs:**
   In your ServiceNow instance navigation filter, open any of the supported tables (e.g., `sys_script_include.list`, `sys_script.list`, `sys_script_client.list`, `sys_ui_action.list`, `sys_store_app.list`), filter to `active=true`, right-click the list header, and select **Export > XML**.
2. **Export Target Delta Update Set(s):**
   Navigate to **System Update Sets > Local Update Sets** (or **Retrieved Update Sets**), open the Update Set you want to audit before deployment, and click **Export to XML**.
3. **Place Files in a Local `data/` Folder** *(ignored by `.gitignore` so proprietary instance XMLs are never committed)* and run the analyzer:
   ```bash
   python -m src.visualizer --input data/ --output instance_blast_radius.html
   ```

---

## Architectural Assumptions & Known Limitations

To maintain deterministic speed without executing untrusted JavaScript, the static analyzer operates under explicit engineering boundaries:

* **Static Lexical Analysis Only:** Dynamically constructed class names (`new global[dynamicName]()`) or runtime-evaluated `GlideRecord(tableVar)` strings where `tableVar` cannot be resolved statically are excluded rather than guessed, prioritizing **high precision** over speculative edges.
* **Active Record Focus:** By default, inactive records (`active=false`) in baseline exports are filtered out unless explicitly referenced inside a `<sys_update_xml>` Delta Update Set payload.
* **Client-to-Server Boundary:** `GlideAjax` calls resolve to the target `Script Include` node; individual `sysparm_name` method routing is summarized in the Impact Details sidebar.

---

## Citation & Technical Paper

If you use this engine in architectural reviews, pre-deployment governance, or academic/industry research, please cite the accompanying technical paper:

> **Static Dependency Graph Construction and Delta Blast-Radius Analysis for Multi-Scope Enterprise ServiceNow Platforms** (2026).

---

## License & Disclaimer

* **License:** Released under the [MIT License](LICENSE).
* **Sample Data Notice:** Files in `sample_data/` contain curated, standard Out-of-the-Box (OOB) platform metadata exported from a clean developer instance solely for testing and demonstration purposes. *ServiceNow* is a registered trademark of ServiceNow, Inc. This project is an independent open-source tool and is not affiliated with or endorsed by ServiceNow, Inc.
