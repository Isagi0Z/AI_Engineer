import type { RuntimeConfig } from '../types'

export const mockRuntimeConfig: RuntimeConfig = {
  ui_schema: {
    app_name: 'crm App',
    theme: { primaryColor: '#2563eb', layout: 'sidebar' },
    global_layout: {
      type: 'sidebar',
      header: true,
      bindings: {
        CustomerList: 'Customer',
        CustomerForm: 'Customer',
      },
    },
    navigation: [
      { label: 'Customers', route: '/customers', component: 'CustomerList', entity: 'Customer' },
      { label: 'Contacts', route: '/contacts', component: 'ContactList', entity: 'Contact' },
    ],
    components: [
      {
        component_name: 'CustomerList',
        component_type: 'list_view',
        entity_context: 'Customer',
        title: 'Customers',
        fields: [
          { field_name: 'id', label: 'ID', ui_type: 'text', read_only: true },
          { field_name: 'name', label: 'Name', ui_type: 'text', required: true },
          { field_name: 'email', label: 'Email', ui_type: 'text' },
        ],
        actions: ['create', 'view', 'edit'],
      },
      {
        component_name: 'ContactList',
        component_type: 'list_view',
        entity_context: 'Contact',
        title: 'Contacts',
        fields: [
          { field_name: 'id', label: 'ID', ui_type: 'text', read_only: true },
          { field_name: 'name', label: 'Name', ui_type: 'text', required: true },
          { field_name: 'email', label: 'Email', ui_type: 'text' },
        ],
        actions: ['create', 'view', 'edit'],
      },
      {
        component_name: 'CustomerForm',
        component_type: 'form',
        entity_context: 'Customer',
        title: 'Edit Customer',
        fields: [
          { field_name: 'name', label: 'Name', ui_type: 'text', required: true },
          { field_name: 'email', label: 'Email', ui_type: 'text' },
        ],
        actions: ['save', 'cancel'],
      },
      {
        component_name: 'RuntimeDashboard',
        component_type: 'dashboard',
        title: 'Orchestration',
      },
    ],
  },
  api_contract: {
    base_path: '/api/v1',
    endpoints: [
      {
        endpoint_id: 'list_customers',
        path: '/customers',
        method: 'GET',
        entity_context: 'Customer',
        auth_required: false,
      },
      {
        endpoint_id: 'create_customer',
        path: '/customers',
        method: 'POST',
        entity_context: 'Customer',
        auth_required: false,
      },
      {
        endpoint_id: 'list_contacts',
        path: '/contacts',
        method: 'GET',
        entity_context: 'Contact',
        auth_required: false,
      },
      {
        endpoint_id: 'create_contact',
        path: '/contacts',
        method: 'POST',
        entity_context: 'Contact',
        auth_required: false,
      },
    ],
  },
  live_routes: [
    { method: 'GET', path: '/customers', endpoint_id: 'list_customers' },
    { method: 'POST', path: '/contacts', endpoint_id: 'create_contact' },
  ],
  live_tables: ['customers', 'contacts'],
  rbac_contract: {
    policy_rules: [{ rule_id: 'p1', role_name: 'admin', effect: 'allow' }],
    default_role: 'admin',
  },
  event_contract: {
    events: [{ name: 'customer.created' }],
    routing_table: {},
  },
  runtime_graph: {
    app_name: 'crm App',
    overall_status: 'running',
    nodes: [
      { name: 'db_runtime', type: 'db', status: 'running' },
      { name: 'api_runtime', type: 'api', status: 'running' },
      { name: 'ui_runtime', type: 'ui', status: 'running' },
    ],
    edges: 0,
    snapshots: 0,
    heal_attempts: 0,
    total_heals: 0,
    total_failures: 0,
    execution_events: [],
  },
}
