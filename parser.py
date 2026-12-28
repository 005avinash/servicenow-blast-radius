# Copyright (c) 2026 Avinash Kumar | MIT License
import re


class ServiceNowScriptParser:
    """
    Parses raw ServiceNow JavaScript strings and metadata to extract hidden dependencies:
    - Scoped App containment (sys_store_app)
    - Class Inheritance (Object.extendsObject)
    - Client-side GlideAjax invocations (new GlideAjax('ScriptInclude'))
    - Server-side Script Include calls (cross-scope, new Class(), static Class.method(), case-insensitive)
    - GlideRecord / GlideRecordSecure table queries
    - System Property lookups (gs.getProperty / gs.setProperty)
    - Event registrations & triggers (gs.eventQueue / sysevent_script_action)
    """

    # Built-in ECMAScript & core ServiceNow API globals that should never be treated as custom Script Includes
    BUILTIN_EXCLUSIONS = {
        'class', 'object', 'array', 'string', 'number', 'boolean', 'date',
        'regexp', 'error', 'math', 'json', 'gliderecord', 'gliderecordsecure',
        'glideaggregate', 'glidedatetime', 'glidedate', 'glidetime',
        'glideduration', 'glideelement', 'glideajax', 'glidesystem', 'gs'
    }

    def __init__(self, target_tables=None, known_script_includes=None):
        self.target_tables = set(t.lower() for t in target_tables) if target_tables else None
        # Build case-insensitive lookup map: lowercase_name -> canonical_name
        self.script_include_lookup = {}
        if known_script_includes:
            for name in known_script_includes:
                if name and name.lower() not in self.BUILTIN_EXCLUSIONS:
                    self.script_include_lookup[name.lower()] = name

        # Pattern 1: GlideRecord / GlideRecordSecure table queries
        self.gliderecord_pattern = re.compile(
            r"new\s+GlideRecord(?:Secure)?\s*\(\s*['\"]([^'\"]+)['\"]\s*\)",
            re.IGNORECASE
        )

        # Pattern 2: Client-side GlideAjax calls (used heavily in UI Actions & Client Scripts)
        self.glideajax_pattern = re.compile(
            r"new\s+GlideAjax\s*\(\s*['\"]([^'\"]+)['\"]\s*\)",
            re.IGNORECASE
        )

        # Pattern 3: Class Inheritance via Object.extendsObject(ParentClass, ...)
        self.extends_pattern = re.compile(
            r"Object\.extendsObject\s*\(\s*(?:(?:global|x_[a-z0-9_]+)\.)?([A-Za-z0-9_]+)",
            re.MULTILINE
        )

        # Pattern 4: Explicit cross-scope Script Include calls (e.g., global.MyUtils or x_app.MyUtils)
        self.cross_scope_script_pattern = re.compile(
            r"(?:global|x_[a-z0-9_]+)\.([A-Za-z0-9_]+)",
            re.MULTILINE
        )

        # Pattern 5: Same-scope instantiation (new MyScriptInclude())
        self.new_instance_pattern = re.compile(
            r"new\s+([A-Za-z0-9_]+)\s*\(",
            re.MULTILINE
        )

        # Pattern 6: Same-scope static calls (MyScriptInclude.myMethod())
        self.static_call_pattern = re.compile(
            r"\b([A-Za-z0-9_]+)\.[A-Za-z0-9_]+\s*\(",
            re.MULTILINE
        )

        # Pattern 7: System Properties (gs.getProperty / gs.setProperty)
        self.property_pattern = re.compile(
            r"gs\.(?:get|set)Property\s*\(\s*['\"]([^'\"]+)['\"]",
            re.IGNORECASE
        )

        # Pattern 8: Event Queue triggers (gs.eventQueue)
        self.event_queue_pattern = re.compile(
            r"gs\.eventQueue\s*\(\s*['\"]([^'\"]+)['\"]",
            re.IGNORECASE
        )

    def _resolve_script_name(self, raw_name):
        """Resolves a matched identifier to its canonical Script Include name (case-insensitive)."""
        if not raw_name:
            return None
        return self.script_include_lookup.get(raw_name.lower())

    def parse_dependencies(self, artifact):
        """
        Scans an artifact's code string and metadata for structural relationships.
        Returns a list of deduplicated edge dictionaries.
        """
        script_text = artifact.get('script', '')
        source_id = artifact.get('sys_id')
        source_name = artifact.get('name')
        raw_name = artifact.get('raw_name', source_name)
        source_table = artifact.get('table')
        app_name = artifact.get('app_name')
        event_name = artifact.get('event_name')

        edges = []
        seen_edges = set()

        def add_edge(target_name, target_type, relationship):
            if not target_name:
                return
            # Prevent self-reference loops against either display name or raw script name
            if target_name.lower() in (source_name.lower(), raw_name.lower()):
                return
            # Key on (source, target, target_type) so inheritance (extends_script) isn't duplicated as invokes_script
            key = (source_name, target_name.lower(), target_type)
            if key not in seen_edges:
                seen_edges.add(key)
                edges.append({
                    'source_id': source_id,
                    'source_name': source_name,
                    'source_type': source_table,
                    'target_name': target_name,
                    'target_type': target_type,
                    'relationship': relationship
                })

        # 0. Link Artifact to its Parent Scoped Application (sys_store_app)
        if app_name and app_name != 'Global Scope':
            add_edge(app_name, 'sys_store_app', 'belongs_to_app')

        # 1. Script Action Event Trigger (sysevent_script_action)
        if event_name:
            add_edge(event_name, 'sysevent_register', 'triggered_by_event')

        # 2. Script Include Inheritance (Object.extendsObject) - ALWAYS captured regardless of table filter
        for parent_cls in self.extends_pattern.findall(script_text):
            canonical_parent = self._resolve_script_name(parent_cls) or parent_cls
            add_edge(canonical_parent, 'sys_script_include', 'extends_script')

        # 3. Client-Side GlideAjax Invocations (UI Actions & Client Scripts)
        for ajax_target in self.glideajax_pattern.findall(script_text):
            canonical_ajax = self._resolve_script_name(ajax_target) or ajax_target
            add_edge(canonical_ajax, 'sys_script_include', 'invokes_script')

        # 4. Cross-Scope Script Include Calls (Symbol-Validated to prevent dotted property false positives)
        if self.script_include_lookup:
            for cls in self.cross_scope_script_pattern.findall(script_text):
                canonical_cls = self._resolve_script_name(cls)
                if canonical_cls:
                    add_edge(canonical_cls, 'sys_script_include', 'invokes_script')

        # 5. Same-Scope Script Include Instantiations & Static Calls (case-insensitive)
        if self.script_include_lookup:
            for cls in self.new_instance_pattern.findall(script_text):
                canonical_cls = self._resolve_script_name(cls)
                if canonical_cls:
                    add_edge(canonical_cls, 'sys_script_include', 'invokes_script')

            for cls in self.static_call_pattern.findall(script_text):
                canonical_cls = self._resolve_script_name(cls)
                if canonical_cls:
                    add_edge(canonical_cls, 'sys_script_include', 'invokes_script')

        # 6. Database Table Queries (GlideRecord / GlideRecordSecure)
        for table in self.gliderecord_pattern.findall(script_text):
            if self.target_tables is None or table.lower() in self.target_tables:
                add_edge(table, 'sys_db_object', 'queries_table')

        # 7. System Properties (gs.getProperty / gs.setProperty)
        for prop in self.property_pattern.findall(script_text):
            add_edge(prop, 'sys_properties', 'reads_property')

        # 8. Event Queue Triggers (gs.eventQueue)
        for evt in self.event_queue_pattern.findall(script_text):
            add_edge(evt, 'sysevent_register', 'queues_event')

        return edges
