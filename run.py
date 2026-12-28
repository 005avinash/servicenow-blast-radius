# Copyright (c) 2026 Avinash Kumar | MIT License
import webbrowser
import os
from pathlib import Path
from src.extractor import ServiceNowExtractor
from src.parser import ServiceNowScriptParser
from src.visualizer_16 import ServiceNowGraphVisualizer


# Set to None to map ALL GlideRecord tables, or provide a list like ["incident", "cmdb_ci"]
TARGET_TABLES = None


def run_pipeline():
    base_dir = Path(__file__).resolve().parent
    data_folder = base_dir / "data"
    delta_folder = base_dir / "delta"
    delta_folder.mkdir(exist_ok=True)

    # 1. Extract baseline artifacts from data/
    extractor = ServiceNowExtractor(data_folder)
    baseline_artifacts = extractor.extract_script_artifacts()

    # 2. Extract Delta Update Set artifacts from delta/ (if any Update Set XMLs are present)
    delta_artifacts = extractor.extract_delta_update_set(delta_folder)

    # Merge baseline + delta (Delta records override matching sys_id records in baseline)
    merged_by_id = {}
    for item in baseline_artifacts:
        merged_by_id[item['sys_id']] = item

    delta_node_names = set()
    for d_item in delta_artifacts:
        merged_by_id[d_item['sys_id']] = d_item
        delta_node_names.add(d_item['name'])

    all_artifacts = list(merged_by_id.values())
    print(f"\nTotal active artifacts indexed: {len(all_artifacts)} (Delta Update Set artifacts: {len(delta_node_names)})")

    # 3. Index all Script Includes for inheritance & call resolution
    known_script_includes = [
        item['raw_name'] for item in all_artifacts if item['table'] == 'sys_script_include'
    ]

    # 4. Parse all dependencies
    parser = ServiceNowScriptParser(
        known_script_includes=known_script_includes,
        target_tables=TARGET_TABLES
    )
    all_edges = []
    for item in all_artifacts:
        edges = parser.parse_dependencies(item)
        all_edges.extend(edges)

    print(f"Total dependency edges discovered: {len(all_edges)}")

    # 5. Generate interactive SVG Explorer with Delta highlighting
    output_html = str(base_dir / "impact_graph.html")
    visualizer = ServiceNowGraphVisualizer(output_html)
    visualizer.generate_html(all_edges, delta_node_names=delta_node_names)
    webbrowser.open('file://' + os.path.realpath(output_html))


if __name__ == "__main__":
    run_pipeline()
