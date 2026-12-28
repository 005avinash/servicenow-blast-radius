# Copyright (c) 2026 Avinash Kumar | MIT License
from collections import Counter
import os
import json
import base64


class ServiceNowGraphVisualizer:
    """
    Zero-dependency native SVG Blast-Radius Explorer with Delta Update Set highlighting.
    Uses Base64 JSON encoding + native browser SVG (no pyvis, no vis-network, no external CDNs).
    """

    def __init__(self, output_filename="impact_graph.html"):
        self.output_filename = output_filename

    def generate_html(self, edges, delta_node_names=None):
        if not edges:
            print("[WARNING] No edges provided to visualizer.")
            return

        delta_set = set(delta_node_names or [])
        nodes_map = {}
        clean_edges = []

        color_map = {
            'sys_store_app': '#9013FE',
            'sys_script_include': '#4A90E2',
            'sys_script': '#F5A623',
            'sys_client_script': '#50E3C2',
            'sys_db_object': '#D0021B',
            'sys_processor': '#EC4899',
            'sys_properties': '#8B5CF6',
            'sys_ui_action': '#14B8A6',
            'sys_ui_page': '#6366F1',
            'sysauto_script': '#F97316',
            'sysauto': '#F97316',
            'sysevent_script_action': '#EAB308',
            'sysevent_register': '#A855F7'
        }

        for e in edges:
            src, src_type = str(e['source_name']), str(e['source_type'])
            tgt, tgt_type = str(e['target_name']), str(e['target_type'])
            rel = str(e['relationship'])

            if src not in nodes_map:
                nodes_map[src] = {
                    'id': src,
                    'type': src_type,
                    'color': color_map.get(src_type, '#71717a'),
                    'is_delta': src in delta_set
                }
            if tgt not in nodes_map:
                nodes_map[tgt] = {
                    'id': tgt,
                    'type': tgt_type,
                    'color': color_map.get(tgt_type, '#71717a'),
                    'is_delta': tgt in delta_set
                }

            clean_edges.append({'from': src, 'to': tgt, 'label': rel})

        sorted_names = sorted(nodes_map.keys(), key=lambda x: x.lower())

        node_counts = Counter(meta['type'] for meta in nodes_map.values())
        edge_counts = Counter(e['label'] for e in clean_edges)

        print("\n=== INDEXED GRAPH BREAKDOWN BY CLASS ===")
        for table_name, count in node_counts.most_common():
            print(f"{table_name:<25} : {count}")
        print(f"{'TOTAL INDEXED NODES':<25} : {len(nodes_map)}")

        print("\n=== EXTRACTED DEPENDENCY BREAKDOWN ===")
        for rel_type, count in edge_counts.most_common():
            print(f"{rel_type:<25} : {count}")
        print(f"{'TOTAL EDGES':<25} : {len(clean_edges)}")

        payload = {
            'nodes': nodes_map,
            'edges': clean_edges,
            'sorted': sorted_names
        }
        b64_payload = base64.b64encode(json.dumps(payload).encode('utf-8')).decode('ascii')

        html_page = """<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <title>ServiceNow Code Impact & Delta Blast-Radius Explorer</title>
    <style>
        body { margin: 0; font-family: Arial, sans-serif; background: #121214; color: #f4f4f5; display: flex; flex-direction: column; height: 100vh; }
        #topbar { background: #1f1f23; padding: 12px 20px; border-bottom: 1px solid #333; display: flex; gap: 12px; align-items: center; flex-wrap: wrap; }
        select, input[type="text"] { padding: 8px; border-radius: 5px; border: 1px solid #3f3f46; background: #27272a; color: #fff; font-size: 14px; }
        select { min-width: 340px; }
        .delta-toggle { display: flex; align-items: center; gap: 6px; background: #27272a; padding: 7px 12px; border-radius: 5px; border: 1px solid #facc15; font-size: 13px; color: #fef08a; cursor: pointer; }
        #main { display: flex; flex: 1; overflow: hidden; }
        #canvas-wrap { flex: 2; overflow: auto; background: #141417; border-right: 1px solid #333; }
        #sidebar { flex: 1; max-width: 440px; background: #18181b; padding: 16px; overflow-y: auto; }
        table { width: 100%; border-collapse: collapse; margin-top: 12px; font-size: 13px; }
        th, td { text-align: left; padding: 8px; border-bottom: 1px solid #27272a; }
        .badge { padding: 2px 6px; border-radius: 4px; font-size: 11px; font-weight: bold; }
        .delta-badge { background: #facc15; color: #111; padding: 2px 6px; border-radius: 4px; font-size: 11px; font-weight: bold; margin-left: 6px; }
        .node-group { cursor: pointer; }
    </style>
</head>
<body>
    <div id="topbar">
        <strong>ServiceNow Impact Explorer</strong>
        <input type="text" id="searchBox" placeholder="Starts with (e.g. ESignature)...">
        <select id="nodeSelector"></select>
        <label class="delta-toggle">
            <input type="checkbox" id="deltaOnlyCheckbox"> Show Delta Artifacts Only (__DELTA_COUNT__)
        </label>
        <span style="font-size:12px; color:#a1a1aa; margin-left:auto;">
            Indexed: __NODE_COUNT__ artifacts | __EDGE_COUNT__ dependencies
        </span>
    </div>
    <div id="main">
        <div id="canvas-wrap"><svg id="svgGraph" width="1200" height="800"></svg></div>
        <div id="sidebar">
            <h3 style="margin-top:0;" id="sidebarTitle">Impact Details</h3>
            <p style="font-size:13px; color:#a1a1aa;" id="sidebarSummary"></p>
            <table>
                <thead><tr><th>Direction</th><th>Artifact</th><th>Relationship</th></tr></thead>
                <tbody id="impactTableBody"></tbody>
            </table>
        </div>
    </div>
    <script>
        const rawBytes = Uint8Array.from(atob("__B64_PAYLOAD__"), c => c.charCodeAt(0));
        const DATA = JSON.parse(new TextDecoder("utf-8").decode(rawBytes));
        const ALL_NODES = DATA.nodes;
        const ALL_EDGES = DATA.edges;
        const SORTED = DATA.sorted;

        const selectEl = document.getElementById("nodeSelector");
        const searchEl = document.getElementById("searchBox");
        const deltaChk = document.getElementById("deltaOnlyCheckbox");

        function populateDropdown(filterText) {
            const q = (filterText || "").toLowerCase();
            const onlyDelta = deltaChk.checked;
            selectEl.innerHTML = "";
            let count = 0;

            for (let i = 0; i < SORTED.length; i++) {
                const name = SORTED[i];
                const meta = ALL_NODES[name];
                if (onlyDelta && !meta.is_delta) continue;

                if (!q || name.toLowerCase().startsWith(q)) {
                    const opt = document.createElement("option");
                    opt.value = name;
                    opt.textContent = (meta.is_delta ? "[DELTA] " : "") + name + " (" + meta.type + ")";
                    selectEl.appendChild(opt);
                    count++;
                    if (count >= 500) break;
                }
            }
        }

        function drawNode(svg, x, y, w, h, title, subtitle, color, isCenter, isDelta) {
            const g = document.createElementNS("http://www.w3.org/2000/svg", "g");
            g.setAttribute("class", "node-group");
            g.onclick = () => {
                deltaChk.checked = false;
                populateDropdown("");
                selectEl.value = title;
                renderGraph();
            };

            const rect = document.createElementNS("http://www.w3.org/2000/svg", "rect");
            rect.setAttribute("x", x); rect.setAttribute("y", y);
            rect.setAttribute("width", w); rect.setAttribute("height", h);
            rect.setAttribute("rx", 8);
            rect.setAttribute("fill", isCenter ? "#10B981" : color);

            if (isDelta) {
                rect.setAttribute("stroke", "#facc15");
                rect.setAttribute("stroke-width", "3");
            } else if (isCenter) {
                rect.setAttribute("stroke", "#ffffff");
                rect.setAttribute("stroke-width", "2.5");
            }
            g.appendChild(rect);

            const displayTitle = (isDelta ? "[DELTA] " : "") + title;
            const t1 = document.createElementNS("http://www.w3.org/2000/svg", "text");
            t1.setAttribute("x", x + w / 2); t1.setAttribute("y", y + 21);
            t1.setAttribute("fill", "#ffffff"); t1.setAttribute("font-size", "12");
            t1.setAttribute("font-weight", "bold"); t1.setAttribute("text-anchor", "middle");
            t1.textContent = displayTitle.length > 36 ? displayTitle.slice(0, 34) + "..." : displayTitle;
            g.appendChild(t1);

            const t2 = document.createElementNS("http://www.w3.org/2000/svg", "text");
            t2.setAttribute("x", x + w / 2); t2.setAttribute("y", y + 38);
            t2.setAttribute("fill", "rgba(255,255,255,0.85)"); t2.setAttribute("font-size", "11");
            t2.setAttribute("text-anchor", "middle");
            t2.textContent = subtitle;
            g.appendChild(t2);

            svg.appendChild(g);
        }

        function drawLine(svg, x1, y1, x2, y2, label) {
            const line = document.createElementNS("http://www.w3.org/2000/svg", "line");
            line.setAttribute("x1", x1); line.setAttribute("y1", y1);
            line.setAttribute("x2", x2); line.setAttribute("y2", y2);
            line.setAttribute("stroke", "#71717a"); line.setAttribute("stroke-width", "1.8");
            svg.appendChild(line);

            const txt = document.createElementNS("http://www.w3.org/2000/svg", "text");
            txt.setAttribute("x", (x1 + x2) / 2); txt.setAttribute("y", (y1 + y2) / 2 - 5);
            txt.setAttribute("fill", "#d4d4d8"); txt.setAttribute("font-size", "11");
            txt.setAttribute("text-anchor", "middle");
            txt.textContent = label;
            svg.appendChild(txt);
        }

        function renderGraph() {
            const focusId = selectEl.value;
            if (!focusId || !ALL_NODES[focusId]) return;

            const upstream = [];
            const downstream = [];
            ALL_EDGES.forEach(e => {
                if (e.to === focusId) upstream.push(e);
                if (e.from === focusId) downstream.push(e);
            });

            const svg = document.getElementById("svgGraph");
            svg.innerHTML = "";
            const rowCount = Math.max(upstream.length, downstream.length, 1);
            const svgHeight = Math.max(550, rowCount * 75 + 100);
            svg.setAttribute("height", svgHeight);

            const boxW = 250, boxH = 50;
            const centerX = 460, centerY = svgHeight / 2 - boxH / 2;

            upstream.forEach((e, i) => {
                const uy = 40 + i * 75;
                drawLine(svg, 50 + boxW, uy + boxH / 2, centerX, centerY + boxH / 2, e.label);
                const meta = ALL_NODES[e.from] || { type: "unknown", color: "#666", is_delta: false };
                drawNode(svg, 50, uy, boxW, boxH, e.from, meta.type, meta.color, false, meta.is_delta);
            });

            downstream.forEach((e, i) => {
                const dy = 40 + i * 75;
                drawLine(svg, centerX + boxW, centerY + boxH / 2, 870, dy + boxH / 2, e.label);
                const meta = ALL_NODES[e.to] || { type: "unknown", color: "#666", is_delta: false };
                drawNode(svg, 870, dy, boxW, boxH, e.to, meta.type, meta.color, false, meta.is_delta);
            });

            const cMeta = ALL_NODES[focusId];
            drawNode(svg, centerX, centerY, boxW, boxH, focusId, cMeta.type, cMeta.color, true, cMeta.is_delta);

            document.getElementById("sidebarTitle").innerHTML =
                focusId + (cMeta.is_delta ? '<span class="delta-badge">DELTA</span>' : '');
            document.getElementById("sidebarSummary").textContent =
                upstream.length + " upstream callers | " + downstream.length + " downstream dependencies.";

            const tbody = document.getElementById("impactTableBody");
            tbody.innerHTML = "";
            upstream.forEach(e => {
                const uMeta = ALL_NODES[e.from] || {};
                const dTag = uMeta.is_delta ? '<span class="delta-badge">DELTA</span>' : '';
                tbody.innerHTML += "<tr><td><span class='badge' style='background:#d97706;'>&larr; UPSTREAM</span></td><td><strong>" + e.from + "</strong>" + dTag + "</td><td>" + e.label + "</td></tr>";
            });
            downstream.forEach(e => {
                const dMeta = ALL_NODES[e.to] || {};
                const dTag = dMeta.is_delta ? '<span class="delta-badge">DELTA</span>' : '';
                tbody.innerHTML += "<tr><td><span class='badge' style='background:#2563eb;'>DOWNSTREAM &rarr;</span></td><td><strong>" + e.to + "</strong>" + dTag + "</td><td>" + e.label + "</td></tr>";
            });
        }

        searchEl.addEventListener("input", () => { populateDropdown(searchEl.value); renderGraph(); });
        selectEl.addEventListener("change", renderGraph);
        deltaChk.addEventListener("change", () => { populateDropdown(searchEl.value); renderGraph(); });

        if (__DELTA_COUNT__ > 0) {
            deltaChk.checked = true;
        }
        populateDropdown("");
        renderGraph();
    </script>
</body>
</html>"""

        html_page = html_page.replace("__B64_PAYLOAD__", b64_payload)
        html_page = html_page.replace("__NODE_COUNT__", str(len(nodes_map)))
        html_page = html_page.replace("__EDGE_COUNT__", str(len(clean_edges)))
        html_page = html_page.replace("__DELTA_COUNT__", str(len(delta_set)))

        with open(self.output_filename, "w", encoding="utf-8") as f:
            f.write(html_page)

        print(f"\n[SUCCESS] Delta Blast-Radius Explorer generated at: {os.path.abspath(self.output_filename)}")
