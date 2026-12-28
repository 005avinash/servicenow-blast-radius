# Copyright (c) 2026 Avinash Kumar | MIT License
import xml.etree.ElementTree as ET
import html
from pathlib import Path


class ServiceNowExtractor:
    """
    Extracts code blocks and scoped application metadata from ServiceNow XML table dumps
    and unwraps <sys_update_xml> payloads for Delta / Update Set impact analysis.
    """

    def __init__(self, input_path):
        self.input_path = Path(input_path)
        self.scope_map = {'global': 'Global Scope'}

    def _get_xml_files(self, folder_or_file):
        path = Path(folder_or_file)
        if not path.exists():
            return []
        if path.is_file():
            return [path]
        elif path.is_dir():
            return list(path.glob("*.xml"))
        return []

    def _extract_from_root(self, root, is_delta=False):
        """Extracts supported script records from a parsed XML ElementTree root."""
        extracted = []
        target_tables = [
            'sys_script_include',
            'sys_script',
            'sys_client_script',
            'sys_script_client',
            'sys_processor',
            'sys_properties',
            'sys_ui_action',
            'sys_ui_page',
            'sysauto_script',
            'sysauto',
            'sysevent_script_action'
        ]

        for table in target_tables:
            for record in root.findall(f'.//{table}'):
                sys_id = (record.findtext('sys_id') or 'unknown_id').strip()
                raw_name = record.findtext('name') or record.findtext('sys_name') or 'Unnamed Artifact'
                name = raw_name.strip()

                # Skip inactive records
                active = record.findtext('active')
                if active and active.strip().lower() == 'false':
                    continue

                # Resolve parent Scoped Application
                raw_scope = record.findtext('sys_scope')
                scope_id = raw_scope.strip() if raw_scope else 'global'
                app_name = self.scope_map.get(scope_id, 'Global Scope')

                # Normalize table name for Client Scripts
                norm_table = 'sys_client_script' if table == 'sys_script_client' else table

                # Append sys_id to UI Action display name to disambiguate duplicates
                display_name = f"{name} [{sys_id}]" if norm_table == 'sys_ui_action' else name

                # Gather script body depending on artifact type
                script_parts = []
                if norm_table == 'sys_ui_page':
                    client_js = record.findtext('client_script')
                    proc_js = record.findtext('processing_script')
                    if client_js:
                        script_parts.append(client_js)
                    if proc_js:
                        script_parts.append(proc_js)
                elif norm_table == 'sys_properties':
                    val = record.findtext('value')
                    if val:
                        script_parts.append(val)
                else:
                    sc = record.findtext('script')
                    if sc:
                        script_parts.append(sc)

                combined_script = "\n".join(script_parts).strip()
                event_name = (record.findtext('event_name') or '').strip()

                if combined_script or norm_table == 'sys_properties' or event_name:
                    extracted.append({
                        'sys_id': sys_id,
                        'name': display_name,
                        'raw_name': name,
                        'table': norm_table,
                        'app_name': app_name,
                        'script': combined_script,
                        'event_name': event_name,
                        'is_delta': is_delta
                    })

        return extracted

    def extract_script_artifacts(self):
        """Extracts baseline artifacts from the main data/ directory."""
        xml_files = self._get_xml_files(self.input_path)
        if not xml_files:
            raise FileNotFoundError(f"No .xml files found at: {self.input_path}")

        parsed_roots = []
        for file_path in xml_files:
            try:
                tree = ET.parse(file_path)
                parsed_roots.append((file_path.name, tree.getroot()))
                print(f"Loaded baseline XML dump: {file_path.name}")
            except ET.ParseError as e:
                print(f"[WARNING] Skipping malformed XML file {file_path.name}: {e}")

        # Pass 1: Build Scoped App lookup map across all baseline files
        for _, root in parsed_roots:
            for app in root.findall('.//sys_store_app'):
                app_id = app.findtext('sys_id')
                app_name = app.findtext('name') or app.findtext('scope')
                if app_id and app_name:
                    self.scope_map[app_id.strip()] = app_name.strip()

        print(f"Mapped {len(self.scope_map) - 1} Scoped Applications from sys_store_app dumps.")

        # Pass 2: Extract all active baseline artifacts
        artifacts = []
        for _, root in parsed_roots:
            artifacts.extend(self._extract_from_root(root, is_delta=False))

        return artifacts

    def extract_delta_update_set(self, delta_path):
        """
        Parses exported ServiceNow Update Sets (<sys_update_xml>), unwraps inner <payload>
        XML strings, and returns Delta artifacts flagged with is_delta=True.
        """
        delta_files = self._get_xml_files(delta_path)
        if not delta_files:
            return []

        delta_artifacts = []
        for file_path in delta_files:
            try:
                tree = ET.parse(file_path)
                root = tree.getroot()
                print(f"Loaded Delta Update Set XML: {file_path.name}")

                # Check if XML contains <sys_update_xml> with serialized <payload> blocks
                update_entries = root.findall('.//sys_update_xml')
                if update_entries:
                    for entry in update_entries:
                        action = (entry.findtext('action') or 'INSERT_OR_UPDATE').strip()
                        if action == 'DELETE':
                            continue
                        payload_text = entry.findtext('payload')
                        if payload_text and payload_text.strip():
                            try:
                                unescaped_xml = html.unescape(payload_text.strip())
                                payload_root = ET.fromstring(unescaped_xml)
                                delta_artifacts.extend(self._extract_from_root(payload_root, is_delta=True))
                            except ET.ParseError:
                                continue
                else:
                    # Also support direct table XML exports dropped into delta/
                    delta_artifacts.extend(self._extract_from_root(root, is_delta=True))

            except ET.ParseError as e:
                print(f"[WARNING] Skipping malformed Delta XML {file_path.name}: {e}")

        return delta_artifacts
