ServiceNow Static Code Dependency & Delta Blast-Radius Engine



An offline, zero-dependency static code dependency analyzer and Update Set delta blast-radius visualizer for ServiceNow platform metadata. Built strictly with the Python 3 standard library (xml.etree.ElementTree, re, json, base64, pathlib), it maps cross-scope script calls, prototype inheritance, table queries, properties, and event queues into a self-contained interactive HTML report.

Why This Exists

ServiceNow stores executable logic as serialized XML records inside relational metadata tables rather than standard filesystem directories. Once an instance grows past 10,000+ custom scripts across hundreds of Scoped Applications, native Update Set previews catch schema collisions (sys_id or dictionary conflicts) but miss downstream code regressions:
• Cross-Scope Breakage: Refactoring a shared Script Include without seeing which Business Rules or UI Actions in other Scoped Applications (sys_store_app) call it.
• Prototype Inheritance Cascades: Modifying a base Script Include extended via Object.extendsObject(ParentClass, ...) by dozens of child classes.
• Hidden Data & Event Couplings: Changing table schemas (sys_db_object), system properties (sys_properties), or event names (gs.eventQueue) without identifying downstream scripts that read or listen for them.

Architecture

The pipeline transforms raw table XML dumps and pending Update Sets into a single air-gapped HTML file (impact_graph.html) across three stages:
1. Two-Pass Cross-File Extractor (extractor.py)
	• Pass 1: Scans sys_store_app records to map 32-character sys_scope GUIDs to human-readable Scoped Application names.
	• Pass 2: Extracts active records across 10 executable tables (sys_script_include, sys_script, sys_client_script, sys_ui_action disambiguated with [sys_id], sys_ui_page, sys_processor, sys_properties, sysauto_script, sysevent_script_action), and unescapes <payload> XML inside <sys_update_xml> Update Sets (is_delta = True).
2. Symbol-Validated Regex Parser (parser.py)
	• Indexes all real sys_script_include names into a case-insensitive symbol table (filtering out built-in JS and Glide globals like Class, JSON, and GlideDateTime) to eliminate false positives.
	• Extracts belongs_to_app, extends_script, invokes_script (constructor, static, cross-scope, GlideAjax), queries_table (GlideRecord / GlideRecordSecure), reads_property (gs.getProperty / gs.setProperty), queues_event (gs.eventQueue), and triggered_by_event.
3. Base64 + Native SVG Explorer (visualizer.py)
	• Deduplicates vertices into an O(1) nodes_map, encodes the UTF-8 JSON payload as an ASCII Base64 data island (preventing </script> tag collisions and proxy CDN failures), and renders 1-hop neighborhoods on demand in < 50 ms using native browser <svg> in a 3-column layout (Upstream Callers → Focal Node → Downstream Dependencies) with [DELTA] highlighting.

Enterprise Benchmark Metrics

Tested single-threaded on Python 3.14 against a full enterprise instance export:
• Total Indexed Graph Vertices: 14,942 across 215 active Scoped Applications
	• sys_script_include: 4,688 | sys_script: 3,225 | sys_db_object: 2,315 | sys_properties: 1,393 | sys_ui_action: 1,024 | sys_client_script: 751 | sysevent_register: 395 | sysevent_script_action: 373 | sys_ui_page: 264 | sysauto_script: 239 | sys_store_app: 215 | sys_processor: 60
• Total Directed Dependency Edges: 24,814
• End-to-End Execution Time: 10 seconds (< 180 MB peak RAM)
• Interactive 1-Hop Render Time: < 50 ms in browser

Quick Start

1. Clone the repository:bash
git clone https://github.com/005avinash/servicenow-blast-radius.git
cd servicenow-blast-radius
Use code with caution.
2. Place your XML exports:
	• Put baseline platform table XML exports in data/
	• Put pending Update Set XML files (sys_remote_update_set / sys_update_xml) in delta/
3. Run the pipeline (zero pip install required):bash
python3 run.py
Use code with caution.
4. Inspect the blast radius:
	• Open the generated impact_graph.html directly in any browser (works completely offline behind corporate proxies).
	• Toggle Show Delta Artifacts Only to audit every modified record in your Update Set.

Scope & Current Limitations

• Dynamic Variable Indirection: Dynamically constructed identifiers (e.g., var tbl = getTableName(); new GlideRecord(tbl);) are intentionally skipped rather than guessed.
• Declarative Flows: No-code artifacts such as Flow Designer (sys_hub_flow), legacy workflows (wf_workflow), and UI Policies (sys_ui_policy) are not parsed in v1.0.

License

MIT License — Created by Avinash Kumar (Senior ServiceNow Engineer).
