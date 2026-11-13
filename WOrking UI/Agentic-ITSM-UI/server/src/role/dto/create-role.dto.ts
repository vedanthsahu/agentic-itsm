export class CreateRoleDto {
  readonly role_name: string;
  readonly tenant_id: string;
  readonly description?: string;
  readonly permissions?: string[];
  // readonly doc_categories?: string[];
  readonly is_system_role?: boolean;
}
