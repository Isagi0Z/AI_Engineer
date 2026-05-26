export interface UIFieldSpec {
  field_name: string
  label: string
  ui_type: string
  placeholder?: string | null
  help_text?: string | null
  required?: boolean
  read_only?: boolean
  display_order?: number
  validation_rules?: Record<string, unknown>
  options?: { value: unknown; label: string }[]
}

export interface UIComponentSpec {
  component_name: string
  component_type: string
  entity_context?: string | null
  title?: string
  description?: string | null
  fields?: UIFieldSpec[]
  actions?: string[]
  required_roles?: string[]
}

export interface UINavigationItem {
  label?: string
  route?: string
  component?: string
  entity?: string
}

export interface UISchemaContract {
  app_name?: string
  theme?: Record<string, unknown>
  components: UIComponentSpec[]
  navigation?: UINavigationItem[]
  global_layout?: Record<string, unknown> | null
}

export interface CompiledEndpoint {
  endpoint_id: string
  path: string
  method: string
  entity_context?: string | null
  auth_required?: boolean
  required_permission_ids?: string[]
  request_schema_ref?: string | null
  response_schema_ref?: string | null
}

export interface APIContract {
  base_path?: string
  endpoints: CompiledEndpoint[]
  schema_components?: Record<string, unknown>
}

export interface RBACContract {
  policy_rules?: { rule_id: string; role_name: string; effect?: string }[]
  role_hierarchy?: Record<string, string[]>
  default_role?: string | null
}

export interface EventContract {
  events?: { name: string }[]
  routing_table?: Record<string, string[]>
}

export interface RuntimeConfig {
  ui_schema: UISchemaContract
  api_contract: APIContract
  rbac_contract?: RBACContract
  event_contract?: EventContract
  runtime_graph?: {
    app_name?: string
    overall_status?: string
    nodes?: { name: string; type: string; status: string }[]
  } | null
}

export interface EntityBinding {
  entity: string
  componentName: string
  list?: CompiledEndpoint
  get?: CompiledEndpoint
  create?: CompiledEndpoint
  update?: CompiledEndpoint
  delete?: CompiledEndpoint
}

export interface BindingMap {
  entities: Record<string, EntityBinding>
  componentToEntity: Record<string, string>
  basePath: string
}

export interface SchemaValidationIssue {
  code: string
  message: string
  component?: string
  blocking?: boolean
}

export interface RuntimeTreeNode {
  type: string
  id: string
  props?: Record<string, unknown>
  children?: RuntimeTreeNode[]
  component?: UIComponentSpec
}
